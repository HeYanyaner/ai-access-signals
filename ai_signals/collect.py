"""步骤 2.1 / 2.2：采集当前 robots.txt、llms.txt、首页 meta、用户协议，以及 Wayback 历史快照。"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from urllib.parse import urlparse

from . import storage
from .config import PER_SITE_DELAY, WAYBACK_DELAY, YEARS
from .http import PoliteSession, Resp
from .page_signals import (PageSignals, is_valid_text_file, parse_homepage, parse_tdmrep, scan_tos)
from .robots_parser import analyze_robots

MULTI_LABEL_SUFFIXES = ("com.cn", "net.cn", "org.cn", "gov.cn", "edu.cn", "com.tw", "com.hk")

_site_session: PoliteSession | None = None
_wb_session: PoliteSession | None = None


def site_session() -> PoliteSession:
    global _site_session
    if _site_session is None:
        _site_session = PoliteSession(PER_SITE_DELAY)
    return _site_session


def wb_session() -> PoliteSession:
    global _wb_session
    if _wb_session is None:
        _wb_session = PoliteSession(WAYBACK_DELAY)
    return _wb_session


def normalize_domain(url_or_domain: str) -> str:
    s = url_or_domain.strip()
    if "://" not in s:
        s = "http://" + s
    host = (urlparse(s).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def candidate_hosts(domain: str) -> list[str]:
    labels = domain.split(".")
    registrable = 3 if domain.endswith(MULTI_LABEL_SUFFIXES) else 2
    if len(labels) <= registrable:
        return [f"https://www.{domain}", f"https://{domain}", f"http://www.{domain}", f"http://{domain}"]
    return [f"https://{domain}", f"http://{domain}"]


def _save(con, domain, source, kind, resp: Resp, ts: str):
    return storage.save_raw(con, domain=domain, source=source, kind=kind, url=resp.final_url or resp.url,
                            snapshot_ts=ts, http_status=resp.status, content=resp.content,
                            content_type=resp.content_type, headers=resp.headers, error=resp.error)


# ------------------------------------------------------------------ 2.1 当前状态

def collect_live(con: sqlite3.Connection, domain: str, *, respect_robots: bool = True,
                 fetch_tos: bool = True) -> dict:
    """抓取一个网站的当前信号。返回 {robots_text, robots_status, base, page_signals, ts}。"""
    sess = site_session()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    robots_resp, base = None, None
    for host in candidate_hosts(domain):
        r = sess.get(f"{host}/robots.txt", key=domain)
        if r.status is not None:
            robots_resp = r
            fu = urlparse(r.final_url)
            base = f"{fu.scheme}://{fu.netloc}"
            if r.status < 400:
                break
    if robots_resp is None:
        robots_resp = Resp(f"{candidate_hosts(domain)[0]}/robots.txt", "", None, None, error="unreachable")
        base = candidate_hosts(domain)[0]
    _save(con, domain, "live", "robots", robots_resp, ts)
    robots_text = robots_resp.text() if robots_resp.content is not None else None
    analysis = analyze_robots(robots_text, robots_resp.status)

    ps = PageSignals()
    # llms.txt / llms-full.txt / TDMRep：这些文件本身就是写给机器读的
    for kind, path in (("llms", "/llms.txt"), ("llms_full", "/llms-full.txt"), ("tdmrep", "/.well-known/tdmrep.json")):
        r = sess.get(base + path, key=domain, retries=1)
        valid = (parse_tdmrep(r.content) is not None) if (kind == "tdmrep" and r.status == 200 and r.content) \
            else is_valid_text_file(r.status, r.content, r.content_type)
        if valid:
            _save(con, domain, "live", kind, r, ts)
        if kind == "llms" and valid:
            ps.has_llms_txt, ps.llms_txt_preview = True, r.text()[:500]
        elif kind == "llms_full" and valid:
            ps.has_llms_full = True
        elif kind == "tdmrep" and valid:
            ps.tdmrep = parse_tdmrep(r.content)

    # 首页（如 robots 禁止本项目 UA 访问首页，则跳过，体现"礼貌"）
    own_blocked = analysis.has_robots and analysis.wildcard_blocks_all
    if respect_robots and own_blocked:
        ps.homepage_skipped = "robots.txt 对未点名爬虫整站禁止，本工具遵守规则未抓取首页"
        storage.save_raw(con, domain=domain, source="live", kind="homepage", url=base + "/", snapshot_ts=ts,
                         http_status=None, content=None, error="skipped_by_robots")
    else:
        r = sess.get(base + "/", key=domain)
        ps.homepage_status = r.status
        _save(con, domain, "live", "homepage", r, ts)
        ps.x_robots_tag = r.headers.get("x-robots-tag", "")
        ps.http_content_usage = r.headers.get("content-usage", "") or r.headers.get("content-signal", "")
        if r.status == 402 or any(h.startswith("crawler-") for h in r.headers):
            ps.pay_per_crawl.append(f"HTTP {r.status}; " + json.dumps(
                {k: v for k, v in r.headers.items() if k.startswith("crawler-")}))
        if r.ok:
            tos_url = parse_homepage(r.content, r.final_url, ps)
            if fetch_tos and tos_url:
                ps.tos_url = tos_url
                tr = sess.get(tos_url, key=domain, retries=1)
                ps.tos_status = tr.status
                _save(con, domain, "live", "tos", tr, ts)
                if tr.ok:
                    scan_tos(tr.content, ps)
    return {"ts": ts, "base": base, "robots_text": robots_text, "robots_status": robots_resp.status,
            "analysis": analysis, "page_signals": ps}


# ------------------------------------------------------------------ 2.2 Wayback 历史快照

CDX_URL = "https://web.archive.org/cdx/search/cdx"


def cdx_query(con: sqlite3.Connection, domain: str) -> list[dict]:
    """一次 CDX 查询拿到 2022-2026 全部 robots.txt 记录（每天至多一条）。"""
    sess = wb_session()
    url = (f"{CDX_URL}?url={domain}/robots.txt&from={YEARS[0]}&to={YEARS[-1]}"
           f"&output=json&fl=timestamp,original,statuscode,mimetype,digest&collapse=timestamp:8")
    r = sess.get(url, key="web.archive.org", retries=3, timeout=60)
    storage.save_raw(con, domain=domain, source="wayback", kind="cdx", url=url,
                     snapshot_ts=datetime.now(timezone.utc).strftime("%Y%m%d"), http_status=r.status,
                     content=r.content, content_type=r.content_type, error=r.error)
    if not r.ok:
        raise RuntimeError(f"CDX 查询失败: {r.status} {r.error}")
    try:
        rows = json.loads(r.text() or "[]")
    except ValueError:
        return []
    if not rows:
        return []
    head = rows[0]
    return [dict(zip(head, row)) for row in rows[1:]]


def rank_yearly(rows: list[dict], years=YEARS, today: date | None = None) -> dict[int, list[dict]]:
    """为每年给出候选快照（按优先级排序），目标日期为当年 7 月 1 日（当年未过半则为今天）。

    优先级：真实 HTTP 200 > 与某个 200 记录摘要相同的 revisit > 其他 revisit > 404/410（"当时没有 robots"的证据）
    > 3xx 跳转 > 其他。同一优先级内按与目标日期的距离排序。注意 revisit 可能是对 403 反爬页面的重复，
    所以下载后还要验证内容（见 collect_wayback）。
    """
    today = today or date.today()
    good_digests = {r["digest"] for r in rows if r["statuscode"] == "200"}
    out: dict[int, list[dict]] = {}
    for y in years:
        tnum = int(min(date(y, 7, 1), today).strftime("%Y%m%d"))
        yr = [r for r in rows if r["timestamp"].startswith(str(y))]

        def prio(r):
            c = r["statuscode"]
            if c == "200":
                p = 0
            elif c == "-" and r["digest"] in good_digests:
                p = 1
            elif c == "-":
                p = 2
            elif c in ("404", "410"):
                p = 3
            elif c.startswith("3"):
                p = 4
            else:
                p = 5
            return (p, abs(int(r["timestamp"][:8]) - tnum))
        out[y] = sorted(yr, key=prio)
    return out


def pick_yearly(rows: list[dict], years=YEARS, today: date | None = None) -> dict[int, dict | None]:
    return {y: (c[0] if c else None) for y, c in rank_yearly(rows, years, today).items()}


def looks_like_robots(text: str | None) -> bool:
    if text is None:
        return False
    t = text.strip()
    if not t:
        return True  # 空文件也是合法 robots（等于不限制）
    low = t[:5000].lower()
    if low.startswith(("{", "<")):
        return False
    return any(k in low for k in ("user-agent", "disallow", "allow:", "sitemap", "content-usage", "content-signal"))


def fetch_snapshot(con: sqlite3.Connection, domain: str, rec: dict) -> tuple[str | None, int | None, dict]:
    """下载快照原文（id_ 模式返回原始字节，不带 Wayback 工具栏）。"""
    ts, original, code = rec["timestamp"], rec["original"], rec["statuscode"]
    if code in ("404", "410"):
        storage.save_raw(con, domain=domain, source="wayback", kind="robots",
                         url=f"https://web.archive.org/web/{ts}/{original}", snapshot_ts=ts,
                         http_status=int(code), content=None)
        return None, int(code), {"sha256": ""}
    r = wb_session().get(f"https://web.archive.org/web/{ts}id_/{original}", key="web.archive.org", retries=3, timeout=60)
    meta = _save(con, domain, "wayback", "robots", r, ts)
    status = r.status
    return (r.text() if r.content is not None else None), status, meta


def collect_wayback(con: sqlite3.Connection, domain: str, max_tries: int = 6) -> dict[int, dict]:
    """返回 {year: {"ts", "text", "status", "sha256"} 或 {"missing": True}}。

    逐个尝试候选快照，直到拿到一份看起来是真正 robots.txt 的内容（或 404 证据）为止。
    无效的尝试也会保存（带 http_status），但最终采用的那份会以 kind='robots' 存在且最新。
    """
    rows = cdx_query(con, domain)
    out: dict[int, dict] = {}
    for y, cands in rank_yearly(rows).items():
        if not cands:
            out[y] = {"missing": True}
            continue
        chosen, failed, tries = None, set(), 0
        for rec in cands:
            if tries >= max_tries:
                break
            if rec["digest"] in failed:
                continue  # 与已失败快照内容相同，无需再下载
            tries += 1
            if rec["statuscode"] in ("404", "410"):
                chosen = (rec, *fetch_snapshot(con, domain, rec))
                break
            text, status, meta = fetch_snapshot(con, domain, rec)
            if status == 200 and looks_like_robots(text):
                chosen = (rec, text, status, meta)
                break
            failed.add(rec["digest"])
            # 无效快照：改记为 kind='robots_invalid'，避免被当成该年的结果
            con.execute("UPDATE OR REPLACE raw_files SET kind='robots_invalid' WHERE domain=? AND source='wayback' "
                        "AND kind='robots' AND snapshot_ts=?", (domain, rec["timestamp"]))
        if chosen is None:
            out[y] = {"missing": True, "note": "候选快照均为反爬/错误页"}
            continue
        rec, text, status, meta = chosen
        out[y] = {"ts": rec["timestamp"], "text": text, "status": status, "sha256": meta.get("sha256", ""),
                  "cdx_status": rec["statuscode"]}
    return out
