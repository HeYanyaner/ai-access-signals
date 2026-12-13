"""流水线编排：采集 → 从原始文件解析（可离线复现）→ 规则分类 → Claude 分类。"""
from __future__ import annotations

import csv
import json
import logging
import sqlite3

from . import collect, legal, llm, probe, storage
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

def _store_period(con, domain, period, ts, sha, analysis, ps: PageSignals | None, status, probe_res=None):
    d = analysis.to_dict()
    con.execute(
        "INSERT OR REPLACE INTO robots_analysis VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (domain, period, ts, sha, int(analysis.has_robots), int(analysis.wildcard_blocks_all),
         int(analysis.whitelist_style), int(analysis.ai_named_any), len(analysis.ai_named_blocked),
         int(analysis.blocks_training_allows_search), int(bool(analysis.content_usage)),
         int(bool(analysis.content_signal)), int(bool(analysis.rsl_license)), int(analysis.needs_llm),
         json.dumps(d, ensure_ascii=False)))
    rule = classify_rule(analysis, ps, status, probe_res)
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
        pr = probe.analyze(con, domain, live["analysis"])
        probe.store_summary(con, domain, pr)
        res["current"] = _store_period(con, domain, "current", live["ts"], live["sha256"], live["analysis"], ps,
                                       live["status"], pr)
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

def probe_site(con, domain: str) -> dict | None:
    """跑一轮实际访问测试并重新分析该网站（结论写入 probe_summary 与当前时间点的明确度）。"""
    probe.run_probe(con, domain)
    analyze_site(con, domain)
    con.commit()
    live = build_live(con, domain)
    return probe.analyze(con, domain, live["analysis"] if live else None)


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


# ------------------------------------------------------------------ 4.3 / 5.2 法律视角

def period_snapshot(con, domain: str, period: str) -> dict | None:
    """取某网站某时间点的快照：current 来自现时抓取（含页面信号），年份来自 Wayback（只有 robots.txt）。"""
    if period == "current":
        live = build_live(con, domain)
        if not live:
            return None
        return {**live, "source": "live", "page_signals": live["page_signals"]}
    if not period.isdigit():
        return None
    snap = build_wayback(con, domain).get(int(period))
    if not snap or snap.get("missing"):
        return None
    return {**snap, "source": "wayback", "page_signals": None}


def available_periods(con, domain: str) -> list[str]:
    out = [str(y) for y, s in build_wayback(con, domain).items() if not s.get("missing")]
    if _raw(con, domain, "live", "robots") is not None:
        out.append("current")
    return out


def _legal_robots_excerpt(text: str | None, limit=8000) -> str:
    """给法律分析用的 robots 节选：只保留与拒绝意愿相关的行，控制长度。"""
    if not text:
        return "（无 robots.txt 正文）"
    if len(text) <= limit:
        return text
    keep = []
    for line in text.splitlines():
        low = line.strip().lower()
        if low.startswith(("user-agent", "content-usage", "content-signal", "license", "#")) or low in ("disallow: /", "allow: /"):
            keep.append(line)
    out = "\n".join(keep)
    return f"【原文 {len(text)} 字符，以下只保留 User-agent、整站 Allow/Disallow、AI 偏好与注释行】\n" + out[:limit]


def legal_evidence(con, domain: str, period: str) -> dict | None:
    """把某网站在某时间点的证据整理成给 Claude 的结构化输入（也用于网页展示）。"""
    from .analysis import site_timeline  # 避免循环导入
    snap = period_snapshot(con, domain, period)
    if snap is None:
        return None
    a, ps = snap["analysis"], snap["page_signals"]
    pr = probe.analyze(con, domain, a) if period == "current" else None
    rule = classify_rule(a, ps, snap["status"], pr)
    if rule["category"] == UNAVAILABLE:
        return None
    inv = legal.inventory(a, ps, pr)
    row = con.execute("SELECT name, category FROM sites WHERE domain=?", (domain,)).fetchone()
    tl = site_timeline(con, domain)
    timeline = [{"period": r["period"], "category": r["category"], "clarity": r["clarity"]}
                for r in tl.to_dict("records")]
    ev = {
        "domain": domain, "site_name": row["name"] if row else domain, "industry": row["category"] if row else None,
        "period": period,
        "snapshot": {"source": snap["source"], "timestamp": snap["ts"], "http_status": snap["status"],
                     "sha256": snap["sha256"]},
        "category_rule_baseline": rule["category"], "reason": rule["reason"],
        "clarity_score": legal.clarity(a, ps, pr),
        "signals": [{**x, "type": legal.BY_KEY[x["key"]].zh} for x in inv],
        "named_ai_crawlers": a.named_ai,
        "wildcard_blocks_all": a.wildcard_blocks_all, "whitelist_style": a.whitelist_style,
        "robots_excerpt": _legal_robots_excerpt(snap["text"]),
        "timeline": timeline,
        "live_access_test": ({k: pr[k] for k in ("ts", "conclusion", "ai_refused", "controls_refused", "undeclared")}
                             | {"per_crawler": [{k: x[k] for k in ("token", "group", "status", "state", "match")}
                                                for x in pr["results"]]}) if pr else
                            ("（未做实际访问测试）" if period == "current" else "（历史时间点无法做实际访问测试）"),
    }
    if ps is not None:
        ev["page_signals"] = {
            "ai_meta": ps.ai_meta, "x_robots_tag": ps.x_robots_tag, "tdmrep": ps.tdmrep,
            "llms_txt": ps.has_llms_txt, "tos_url": ps.tos_url,
            "tos_ai_clauses": ps.tos_ai_clauses[:6], "tos_paid_clauses": ps.tos_paid_clauses[:3],
            "homepage_skipped_by_robots": bool(ps.homepage_skipped),
        }
    else:
        ev["page_signals"] = "（历史快照只有 robots.txt；当时的网页 meta 与用户协议未存档）"
    return ev


def legal_view_site(con, domain: str, period: str = "current", lang: str = "zh") -> dict:
    ev = legal_evidence(con, domain, period)
    if ev is None:
        raise ValueError(f"{domain} {period}: 没有可分析的有效快照")
    out, key = llm.legal_view(con, ev, lang)
    con.execute("INSERT OR REPLACE INTO legal_views VALUES (?,?,?,?,?,?,?)",
                (domain, period, lang, llm.CLAUDE_MODEL, key, storage.now_iso(), out.model_dump_json()))
    con.commit()
    return out.model_dump()


def get_legal_view(con, domain: str, period: str, lang: str) -> dict | None:
    r = con.execute("SELECT * FROM legal_views WHERE domain=? AND period=? AND lang=?", (domain, period, lang)).fetchone()
    if not r:
        return None
    return {**json.loads(r["output"]), "model": r["model"], "created_at": r["created_at"], "lang": r["lang"]}
