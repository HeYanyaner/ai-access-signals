"""流水线编排：采集 → 从原始文件解析（可离线复现）→ 规则分类 → Claude 分类。"""
from __future__ import annotations

import csv
import json
import logging
import sqlite3

from . import collect, llm, storage
from .classify_rules import UNAVAILABLE, classify_rule
from .config import CRAWLERS_CSV, SITES_CSV, YEARS
from .page_signals import (PageSignals, is_valid_text_file, parse_homepage, parse_tdmrep, scan_tos,
                           tos_has_ai_clause)
from .robots_parser import analyze_robots

log = logging.getLogger("aisig")


def init_db(con: sqlite3.Connection):
    with open(SITES_CSV, encoding="utf-8") as f:
        con.executemany("INSERT OR REPLACE INTO sites VALUES (:domain,:name,:category,:core)", list(csv.DictReader(f)))
    with open(CRAWLERS_CSV, encoding="utf-8") as f:
        con.executemany("INSERT OR REPLACE INTO crawlers VALUES (:token,:company,:country,:kind,:purpose,:notes)",
                        list(csv.DictReader(f)))


def load_sites(con, core_only=True, category: str | None = None, limit: int | None = None) -> list[sqlite3.Row]:
    q, args = "SELECT * FROM sites WHERE 1=1", []
    if core_only:
        q += " AND core=1"
    if category:
        q += " AND category=?"
        args.append(category)
    q += " ORDER BY rowid"
    rows = con.execute(q, args).fetchall()
    return rows[:limit] if limit else rows


# ------------------------------------------------------------------ 从原始文件重建（可复现）

def _raw(con, domain, source, kind, ts=None):
    q = "SELECT * FROM raw_files WHERE domain=? AND source=? AND kind=?"
    args = [domain, source, kind]
    if ts:
        q += " AND snapshot_ts=?"
        args.append(ts)
    return con.execute(q + " ORDER BY snapshot_ts DESC LIMIT 1", args).fetchone()


def _content(row) -> bytes | None:
    return storage.read_raw(row["path"]) if row and row["path"] else None


def _text(b: bytes | None) -> str | None:
    if b is None:
        return None
    for enc in ("utf-8", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", errors="replace")


def build_live(con, domain: str):
    """用已保存的原始文件重建当前时间点的 robots 分析与页面信号。"""
    rb = _raw(con, domain, "live", "robots")
    if rb is None:
        return None
    ts = rb["snapshot_ts"]
    text = _text(_content(rb))
    analysis = analyze_robots(text, rb["http_status"])
    ps = PageSignals()
    for kind in ("llms", "llms_full", "tdmrep"):
        r = _raw(con, domain, "live", kind, ts)
        ok = r is not None and (parse_tdmrep(_content(r) or b"") is not None if kind == "tdmrep"
                                else is_valid_text_file(r["http_status"], _content(r), r["content_type"] or ""))
        if ok:
            if kind == "llms":
                ps.has_llms_txt, ps.llms_txt_preview = True, (_text(_content(r)) or "")[:500]
            elif kind == "llms_full":
                ps.has_llms_full = True
            else:
                ps.tdmrep = parse_tdmrep(_content(r))
    hp = _raw(con, domain, "live", "homepage", ts)
    if hp is not None:
        if hp["error"] == "skipped_by_robots":
            ps.homepage_skipped = "robots.txt 对未点名爬虫整站禁止，本工具遵守规则未抓取首页"
        else:
            ps.homepage_status = hp["http_status"]
            headers = json.loads(hp["headers"] or "{}")
            ps.x_robots_tag = headers.get("x-robots-tag", "")
            ps.http_content_usage = headers.get("content-usage", "") or headers.get("content-signal", "")
            if hp["http_status"] == 402 or any(h.startswith("crawler-") for h in headers):
                ps.pay_per_crawl.append(f"HTTP {hp['http_status']}")
            body = _content(hp)
            if body and hp["http_status"] and hp["http_status"] < 400:
                parse_homepage(body, hp["url"], ps)
    tos = _raw(con, domain, "live", "tos", ts)
    if tos is not None:
        ps.tos_url, ps.tos_status = tos["url"], tos["http_status"]
        body = _content(tos)
        if body and tos["http_status"] and tos["http_status"] < 400:
            scan_tos(body, ps)
    return {"ts": ts, "text": text, "status": rb["http_status"], "sha256": rb["sha256"],
            "analysis": analysis, "page_signals": ps}


def build_wayback(con, domain: str) -> dict[int, dict]:
    out = {}
    cdx = _raw(con, domain, "wayback", "cdx")
    for y in YEARS:
        r = con.execute("SELECT * FROM raw_files WHERE domain=? AND source='wayback' AND kind='robots' "
                        "AND snapshot_ts LIKE ? ORDER BY snapshot_ts DESC LIMIT 1", (domain, f"{y}%")).fetchone()
        if r is None:
            out[y] = {"missing": True, "cdx_done": cdx is not None}
            continue
        text = _text(_content(r))
        out[y] = {"ts": r["snapshot_ts"], "text": text, "status": r["http_status"], "sha256": r["sha256"],
                  "analysis": analyze_robots(text, r["http_status"])}
    return out


# ------------------------------------------------------------------ 写库

def _store_period(con, domain, period, ts, sha, analysis, ps: PageSignals | None, status):
    d = analysis.to_dict()
    con.execute(
        "INSERT OR REPLACE INTO robots_analysis VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (domain, period, ts, sha, int(analysis.has_robots), int(analysis.wildcard_blocks_all),
         int(analysis.whitelist_style), int(analysis.ai_named_any), len(analysis.ai_named_blocked),
         int(analysis.blocks_training_allows_search), int(bool(analysis.content_usage)),
         int(bool(analysis.content_signal)), int(bool(analysis.rsl_license)), int(analysis.needs_llm),
         json.dumps(d, ensure_ascii=False)))
    rule = classify_rule(analysis, ps, status)
    storage.upsert_classification(con, domain=domain, period=period, method="rule", category=rule["category"],
                                  clarity=rule["clarity"], reason=rule["reason"], reason_en=rule["reason_en"],
                                  input_sha256=sha)
    return rule


def analyze_site(con, domain: str) -> dict:
    """从原始文件重建并写入 robots_analysis / page_signals / 规则分类。"""
    res = {}
    live = build_live(con, domain)
    if live:
        ps = live["page_signals"]
        con.execute("INSERT OR REPLACE INTO page_signals VALUES (?,?,?,?,?,?,?,?)",
                    (domain, int(ps.has_llms_txt), int(ps.has_llms_full), int(ps.any_ai_meta),
                     int(bool(ps.tdmrep)), int(tos_has_ai_clause(ps)), int(ps.paid_signal),
                     json.dumps(ps.to_dict(), ensure_ascii=False)))
        res["current"] = _store_period(con, domain, "current", live["ts"], live["sha256"], live["analysis"], ps,
                                       live["status"])
    for y, snap in build_wayback(con, domain).items():
        if snap.get("missing"):
            if snap.get("cdx_done"):
                storage.upsert_classification(con, domain=domain, period=str(y), method="rule",
                                              category=UNAVAILABLE, clarity=None, reason="Wayback 无该年有效快照",
                                              reason_en="No valid Wayback snapshot for this year")
            continue
        res[str(y)] = _store_period(con, domain, str(y), snap["ts"], snap["sha256"], snap["analysis"], None,
                                    snap["status"])
    return res


# ------------------------------------------------------------------ 采集入口

def collect_site(con, domain: str, *, live=True, wayback=True, respect_robots=True):
    if live:
        try:
            collect.collect_live(con, domain, respect_robots=respect_robots)
        except Exception as e:  # 单站失败不影响整体
            log.warning("live %s 失败: %s", domain, e)
    if wayback:
        try:
            collect.collect_wayback(con, domain)
        except Exception as e:
            log.warning("wayback %s 失败: %s", domain, e)
    con.commit()


# ------------------------------------------------------------------ Claude 分类

def claude_classify_site(con, domain: str, periods: list[str] | None = None, force_interpret=False,
                         progress=None) -> dict:
    """progress: 可选回调 progress(period, i, n)，供网页显示进度。"""
    out = {}
    live = build_live(con, domain)
    way = build_wayback(con, domain)
    items = []
    if live:
        items.append(("current", live["text"], live["status"], live["analysis"], live["page_signals"], live["sha256"]))
    for y, s in way.items():
        if not s.get("missing"):
            items.append((str(y), s["text"], s["status"], s["analysis"], None, s["sha256"]))
    items = [it for it in items if not periods or it[0] in periods]
    for i, (period, text, status, analysis, ps, sha) in enumerate(items, 1):
        if progress:
            progress(period, i, len(items))
        rule = classify_rule(analysis, ps, status)
        if rule["category"] == UNAVAILABLE:
            continue  # 抓取失败的不送 Claude
        ad = analysis.to_dict()
        interp = None
        if text and (analysis.needs_llm or force_interpret):
            interp = llm.interpret_nonstandard(con, text, ad).model_dump()
        result, key = llm.classify_site(con, domain=domain, period=period, robots_text=text, analysis=ad,
                                        page_signals=ps.to_dict() if ps else None, interpretation=interp,
                                        rule_result=rule)
        ev = " | ".join(result.key_evidence)
        storage.upsert_classification(
            con, domain=domain, period=period, method="claude", category=result.category,
            clarity=result.clarity_score, reason=result.reason + (f"\n证据：{ev}" if ev else ""),
            reason_en=result.reason_en + (f"\nEvidence: {ev}" if ev else ""), confidence=result.confidence,
            model=llm.CLAUDE_MODEL, input_sha256=key, interpretation=interp)
        con.commit()
        out[period] = {"category": result.category, "interpretation": interp, **result.model_dump()}
    return out
