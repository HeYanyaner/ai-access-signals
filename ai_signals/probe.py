"""实际访问测试：网站"说了什么"之外，再测它"做了什么"。

做法：用几种不同的 User-Agent（浏览器、AI 爬虫、传统搜索引擎、本工具自己）各请求一次首页，
比较服务器的反应。如果浏览器和搜索引擎都能正常打开，而自称 GPTBot / ClaudeBot 的请求被拒绝，
说明网站在服务器/CDN 层面专门拦截 AI 爬虫——这种拦截在 robots.txt 里可能一个字都没写。

重要限制（页面上也会说明）
- 我们的请求不是从 OpenAI、Anthropic 的 IP 发出的。有些网站会"验证爬虫身份"：自称 Googlebot 但 IP 不是 Google 的，
  一律拦截。所以必须同时测试 Googlebot / Baiduspider 作为对照：对照组也被拦，说明是"假爬虫检测"或通用反爬，
  不能认定为专门针对 AI。
- 只测首页一次，不代表全站；动态页面每次内容略有不同，只按状态码、验证页特征、大小和标题比较。

礼貌与透明
- 每个身份只请求一次首页，同一网站请求间隔沿用 PER_SITE_DELAY，不重试（429/503 本身就是结果）。
- 每个 User-Agent 末尾都附上本研究的说明与联系方式，网站管理员能从日志里看出这是研究测试。
  主流防火墙按子串匹配爬虫名，附加说明不影响测试结果。
- 原始响应全部按"网站 + 时间"保存并记录 SHA-256，结论可以从原始文件重新算出。
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from . import storage
from .config import CONTACT, PER_SITE_DELAY, USER_AGENT
from .http import PoliteSession
from .robots_parser import RobotsAnalysis

NOTE = f" aisig-research-probe ({CONTACT})"


@dataclass(frozen=True)
class Profile:
    key: str
    group: str        # browser | ai_training | ai_search | search_control | self
    ua: str
    token: str = ""   # 对应 robots.txt 里的爬虫名
    mobile: bool = False  # 手机型 UA（如 Bytespider）：网站常把它跳转到手机版，必须和手机浏览器比较


PROFILES: list[Profile] = [
    Profile("browser", "browser",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"),
    Profile("browser_mobile", "browser",
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Mobile Safari/537.36", mobile=True),
    Profile("gptbot", "ai_training",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot",
            "GPTBot"),
    Profile("claudebot", "ai_training",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
            "ClaudeBot"),
    Profile("ccbot", "ai_training", "CCBot/2.0 (https://commoncrawl.org/faq/)", "CCBot"),
    Profile("bytespider", "ai_training",
            "Mozilla/5.0 (Linux; Android 5.0) AppleWebKit/537.36 (KHTML, like Gecko) Mobile Safari/537.36 "
            "(compatible; Bytespider; spider-feedback@bytedance.com)", "Bytespider", mobile=True),
    Profile("perplexitybot", "ai_search",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; "
            "+https://perplexity.ai/perplexitybot)", "PerplexityBot"),
    Profile("googlebot", "search_control",
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "Googlebot"),
    Profile("baiduspider", "search_control",
            "Mozilla/5.0 (compatible; Baiduspider/2.0; +http://www.baidu.com/search/spider.html)", "Baiduspider"),
    Profile("self", "self", ""),  # 本工具诚实的研究 UA（未被任何 robots 点名的"普通爬虫"）
]
BY_KEY = {p.key: p for p in PROFILES}
AI_GROUPS = ("ai_training", "ai_search")

BLOCK_STATUS = {401, 403, 405, 406, 429, 451, 503}
CHALLENGE_RE = re.compile(
    r"just a moment|cf-chl|challenge-platform|attention required|captcha|access denied|request blocked|"
    r"bot detected|are you a robot|visitor system|滑动验证|安全验证|访问验证|人机验证|请求被拒绝|访问被拒绝|禁止访问",
    re.I)
TITLE_RE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)


def _title(body: bytes | None) -> str:
    if not body:
        return ""
    m = TITLE_RE.search(body[:200_000])
    if not m:
        return ""
    raw = m.group(1)
    for enc in ("utf-8", "gb18030"):
        try:
            return re.sub(r"\s+", " ", raw.decode(enc)).strip()[:120]
        except UnicodeDecodeError:
            pass
    return ""


# ------------------------------------------------------------------ 采集

def run_probe(con: sqlite3.Connection, domain: str, url: str | None = None) -> str:
    """对一个网站跑一轮测试，原始响应存入 raw_files（source='probe'），返回本轮时间戳。"""
    from .collect import candidate_hosts  # 避免循环导入
    if url is None:
        hp = con.execute("SELECT url FROM raw_files WHERE domain=? AND source='live' AND kind='homepage' "
                         "AND url != '' ORDER BY snapshot_ts DESC LIMIT 1", (domain,)).fetchone()
        url = hp["url"] if hp else candidate_hosts(domain)[0] + "/"
    ts = storage.now_iso().replace("-", "").replace(":", "").replace("T", "").replace("Z", "")
    sess = PoliteSession(PER_SITE_DELAY)   # 一个会话：同一网站的所有请求共用间隔计时
    for p in PROFILES:
        sess.s.cookies.clear()             # 每个身份都从"新访客"开始，避免上一个请求的 cookie 影响结果
        ua = (p.ua or USER_AGENT) + (NOTE if p.ua else "")
        headers = {"User-Agent": ua}
        if p.group == "browser":
            headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        r = sess.get(url, retries=0, headers=headers)
        storage.save_raw(con, domain=domain, source="probe", kind=f"probe_{p.key}", url=url, snapshot_ts=ts,
                         http_status=r.status, content=r.content, content_type=r.content_type,
                         headers={**r.headers, "final_url": r.final_url, "user_agent": ua}, error=r.error)
    con.commit()
    return ts




# ------------------------------------------------------------------ 判定（只读原始文件，可复现）

def _response_state(status, body: bytes | None, headers: dict, error: str) -> str:
    if status is None:
        return "error"
    if headers.get("cf-mitigated", "").lower() == "challenge":
        return "challenge"
    if status in BLOCK_STATUS or status >= 400:
        return "blocked"
    body = body or b""
    # 验证页特征：标题命中，或者页面很小且正文命中（避免把首页登录框里的"验证"误判为验证页）
    if CHALLENGE_RE.search(_title(body)) or (len(body) < 20_000 and CHALLENGE_RE.search(
            body[:20_000].decode("utf-8", errors="ignore"))):
        return "challenge"
    return "ok"


def robots_blocks(a: RobotsAnalysis | None, p: Profile) -> bool | None:
    if a is None or not a.has_robots:
        return None if a is None else False
    if p.group == "self":
        return a.wildcard_blocks_all
    if p.group == "browser":
        return None
    return p.token in (a.training_bots_blocked + a.ai_search_bots_blocked + a.search_engines_blocked)


def analyze(con: sqlite3.Connection, domain: str, robots: RobotsAnalysis | None = None) -> dict | None:
    """读取最近一轮测试的原始响应，给出逐个身份的结果和整体结论。"""
    import json
    row = con.execute("SELECT MAX(snapshot_ts) ts FROM raw_files WHERE domain=? AND source='probe'",
                      (domain,)).fetchone()
    if not row or not row["ts"]:
        return None
    ts = row["ts"]
    rows = {r["kind"][6:]: r for r in con.execute(
        "SELECT * FROM raw_files WHERE domain=? AND source='probe' AND snapshot_ts=?", (domain, ts))}
    results = []
    base = None
    for p in PROFILES:
        r = rows.get(p.key)
        if r is None:
            continue
        body = storage.read_raw(r["path"]) if r["path"] else None
        headers = json.loads(r["headers"] or "{}")
        res = {"key": p.key, "group": p.group, "token": p.token, "status": r["http_status"],
               "bytes": r["bytes"] or 0, "title": _title(body), "sha256": r["sha256"],
               "final_url": headers.get("final_url", ""), "user_agent": headers.get("user_agent", ""),
               "state": _response_state(r["http_status"], body, headers, r["error"] or ""),
               "error": r["error"] or ""}
        if p.key == "browser":
            base = res
        results.append(res)
    if base is None:
        return None
    by = {x["key"]: x for x in results}
    # 参照响应：同类设备（电脑/手机）的浏览器和搜索引擎对照中最完整的正常页面。
    # 有的网站给浏览器的是访客验证页、给搜索引擎的才是完整页面；手机型 UA 会被跳转到更小的手机版页面。
    def refs_for(mobile: bool):
        return [x for x in results if x["state"] == "ok" and (
            (x["group"] == "browser" and BY_KEY[x["key"]].mobile == mobile) or
            (x["group"] == "search_control" and not mobile))]
    base_ok = any(x["state"] == "ok" for x in results if x["group"] in ("browser", "search_control"))
    for res in results:
        p = BY_KEY[res["key"]]
        res["same_as_browser"] = False
        if p.group in AI_GROUPS + ("self", "search_control"):
            # 搜索引擎对照只和浏览器比（有的网站给所有"爬虫"都返回精简页，这样才能看出不是针对 AI）
            refs = refs_for(p.mobile) if p.group != "search_control" else \
                [x for x in results if x["key"] == "browser" and x["state"] == "ok"]
            ref_bytes = max((x["bytes"] for x in refs), default=0)
            if res["state"] == "ok" and ref_bytes > 5000 and res["bytes"] < ref_bytes * 0.2:
                res["state"] = "different"   # 返回了明显不同（小得多）的页面，例如"请用浏览器打开"
        refused = res["state"] in ("blocked", "challenge", "different")
        peer = by.get("browser_mobile" if p.mobile else "browser") or base
        if refused and p.group in AI_GROUPS + ("self",) and peer["state"] != "ok":
            # 同类设备的普通浏览器也被验证/拦截：AI 爬虫只是和普通访客待遇相同，不算专门拦截
            refused, res["same_as_browser"] = False, True
        res["refused"] = refused
        rb = robots_blocks(robots, p)
        res["robots_blocks"] = rb
        if p.group == "browser" or rb is None or not base_ok:
            res["match"] = ""
        elif res["same_as_browser"]:
            res["match"] = "same_as_visitor"  # 和普通访客一样需要验证
        elif rb and res["refused"]:
            res["match"] = "enforced"      # robots 禁止，服务器也拦截：说到做到
        elif rb:
            res["match"] = "declared_only"  # robots 禁止，但服务器照常返回：只是声明
        elif res["refused"] and p.group == "search_control":
            res["match"] = "unverified_bot"  # 冒充的搜索引擎被拦：网站在验证爬虫身份（真爬虫的 IP 能通过）
        elif res["refused"]:
            res["match"] = "undeclared"    # robots 没禁止，服务器却拦截：没写出来的拦截
        else:
            res["match"] = "open"
    ai = [x for x in results if x["group"] in AI_GROUPS]
    controls = [x for x in results if x["group"] == "search_control"]
    ai_refused = [x["token"] for x in ai if x["refused"]]
    ctrl_refused = [x["token"] for x in controls if x["refused"]]
    if not base_ok:
        conclusion = "baseline_blocked"   # 浏览器和搜索引擎都打不开：通用反爬或网站故障，无法判断
    elif not ai_refused and base["state"] != "ok":
        conclusion = "visitor_check"      # 普通访客要先验证，搜索引擎放行；AI 爬虫与普通访客待遇相同
    elif not ai_refused:
        conclusion = "no_block"
    elif ctrl_refused:
        conclusion = "all_bots"           # 搜索引擎对照也被拦：通用反爬/假爬虫检测，不能认定专门针对 AI
    else:
        conclusion = "ai_specific"        # 浏览器、搜索引擎都正常，只有 AI 爬虫被拦
    undeclared = [x["token"] for x in ai if x.get("match") == "undeclared"]
    return {"ts": ts, "url": base.get("final_url") or "", "results": results, "conclusion": conclusion,
            "ai_refused": ai_refused, "controls_refused": ctrl_refused, "undeclared": undeclared,
            "n_ai": len(ai), "ref_bytes": ref_bytes}


def store_summary(con: sqlite3.Connection, domain: str, res: dict | None):
    import json
    if res is None:
        con.execute("DELETE FROM probe_summary WHERE domain=?", (domain,))
        return
    con.execute("INSERT OR REPLACE INTO probe_summary VALUES (?,?,?,?,?,?,?)",
                (domain, res["ts"], res["conclusion"], ",".join(res["ai_refused"]),
                 ",".join(res["controls_refused"]), ",".join(res["undeclared"]),
                 json.dumps(res, ensure_ascii=False)))
