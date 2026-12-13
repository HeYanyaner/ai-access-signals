"""规则基线分类：不调用 Claude 也能给出五类之一。用于 (a) 没有 API 时的离线结果；(b) 与 Claude 结果对照。

每条理由同时给出中文（reason）与英文（reason_en），供网页双语显示。
"""
from __future__ import annotations

from .page_signals import PageSignals, tos_has_ai_clause
from .robots_parser import RobotsAnalysis, parse_kv_signal
from .taxonomy import CLARITY_SCORE, SignalCategory as S

UNAVAILABLE = "unavailable"  # 抓取失败 / 无快照：不属于五类，统计时剔除

NEG = {"n", "no", "false", "0", "disallow", "deny"}


def _training_pref_no(a: RobotsAnalysis, ps: PageSignals | None) -> list[str]:
    hits = []
    kv = parse_kv_signal(a.content_usage + a.content_signal + ([ps.http_content_usage] if ps and ps.http_content_usage else []))
    for k, v in kv.items():
        if any(t in k for t in ("train", "ai-train", "train-ai", "train-genai")) and v in NEG:
            hits.append(f"{k}={v}")
    return hits


def _j(xs, n=6) -> str:
    return ", ".join(map(str, list(xs)[:n]))


def _r(category, clarity, zh: str, en: str) -> dict:
    return {"category": category, "clarity": clarity, "reason": zh, "reason_en": en}


def classify_rule(a: RobotsAnalysis, ps: PageSignals | None = None, fetch_status: int | None = 200) -> dict:
    """返回 {category, clarity, reason, reason_en}。"""
    # 抓取失败：403/412/5xx/超时/反爬页 —— 不能等同于"没有规则"
    if not a.has_robots and a.status_note.startswith("返回的是 HTML"):
        return _r(UNAVAILABLE, None,
                  "robots.txt 地址返回 HTML（疑似反爬验证页或软404），无法判断，不计入统计",
                  "The robots.txt URL returned an HTML page (likely an anti-bot challenge or soft 404); "
                  "excluded from statistics")
    if not a.has_robots and (fetch_status is None or fetch_status in (401, 403, 412, 429) or fetch_status >= 500):
        return _r(UNAVAILABLE, None,
                  f"robots.txt 无法读取（{a.status_note or fetch_status}），不计入统计",
                  f"robots.txt could not be read (HTTP {fetch_status or 'unreachable'}); excluded from statistics")

    pref_no = _training_pref_no(a, ps)
    paid = bool(a.rsl_license) or bool(ps and ps.paid_signal)
    named_blocked = a.ai_named_blocked
    named_training_blocked = [t for t in named_blocked if a.named_ai[t]["purpose"] == "training"]
    named_search_blocked = [t for t in named_blocked if a.named_ai[t]["purpose"] in ("search", "user_fetch")]
    ai_meta = bool(ps and ps.any_ai_meta)
    tdm = bool(ps and (ps.tdmrep or any("tdm-reservation: 1" in m for m in ps.ai_meta)))
    tos_ai = bool(ps and tos_has_ai_clause(ps))
    llms = bool(ps and ps.has_llms_txt)

    if paid:
        src = a.rsl_license or (ps.rsl_links + ps.pay_per_crawl + ps.tos_paid_clauses if ps else [])
        return _r(S.PAID.value, CLARITY_SCORE["paid_license"],
                  f"发现许可/付费信号：{_j(src, 2)}", f"Licensing / paid-access signal found: {_j(src, 2)}")

    if a.wildcard_blocks_all:
        zh = "User-agent: * 整站禁止" + ("（白名单写法：只放行部分传统搜索引擎）" if a.whitelist_style else "")
        en = "User-agent: * is blocked site-wide" + (
            " (whitelist style: only some traditional search engines are allowed)" if a.whitelist_style else "")
        clarity = CLARITY_SCORE["named_ai_block"] if named_blocked else CLARITY_SCORE["generic_block_all"]
        if named_blocked:
            zh += f"；并点名禁止 {_j(named_blocked)}"
            en += f"; also names and blocks {_j(named_blocked)}"
        return _r(S.BLOCK_ALL.value, clarity, zh, en)

    if named_training_blocked and named_search_blocked:
        return _r(S.BLOCK_ALL.value, CLARITY_SCORE["named_ai_block"],
                  f"点名禁止训练爬虫 {_j(named_training_blocked, 5)}，且禁止 AI 搜索/实时抓取爬虫 {_j(named_search_blocked, 5)}",
                  f"Names and blocks training crawlers ({_j(named_training_blocked, 5)}) and AI search / "
                  f"user-fetch crawlers ({_j(named_search_blocked, 5)})")

    if named_training_blocked or pref_no:
        zh, en = [], []
        if named_training_blocked:
            zh.append(f"点名整站禁止训练爬虫 {_j(named_training_blocked)}")
            en.append(f"names and blocks training crawlers site-wide ({_j(named_training_blocked)})")
        if pref_no:
            zh.append(f"AI 偏好字符串 {_j(pref_no)}")
            en.append(f"AI-preference string {_j(pref_no)}")
        zh.append("AI 搜索爬虫与传统搜索引擎未被禁止")
        en.append("AI search crawlers and traditional search engines are not blocked")
        return _r(S.BLOCK_TRAINING.value, CLARITY_SCORE["named_training_block"], "；".join(zh),
                  "; ".join(en).capitalize())

    if named_search_blocked:
        # 只禁 AI 搜索、不禁训练：少见；仍属于对 AI 的拒绝，保守归入 ①
        return _r(S.BLOCK_ALL.value, CLARITY_SCORE["named_ai_block"],
                  f"点名禁止 AI 搜索/实时抓取爬虫 {_j(named_search_blocked, 5)}（未单独区分训练）",
                  f"Names and blocks AI search / user-fetch crawlers ({_j(named_search_blocked, 5)}); "
                  f"training is not addressed separately")

    if ai_meta or tdm:
        ev = _j((ps.ai_meta if ps else []), 3) or "tdmrep.json"
        return _r(S.BLOCK_TRAINING.value, CLARITY_SCORE["meta_or_tos_only"],
                  f"robots 未限制 AI，但页面有 AI 相关 meta/TDMRep 保留：{ev}",
                  f"robots.txt does not restrict AI, but the page reserves rights via AI meta tags / TDMRep: {ev}")

    if a.has_robots and a.n_groups > 0:
        partial = bool(a.wildcard_disallowed_paths) or any(v["partial"] for v in a.named_ai.values())
        paths = _j(a.wildcard_disallowed_paths, 5)
        zh = f"存在 robots.txt，仅有路径级限制（{paths}）" if partial else "存在 robots.txt，但未对任何爬虫整站禁止"
        en = (f"robots.txt exists with path-level restrictions only ({paths})" if partial
              else "robots.txt exists but blocks no crawler site-wide")
        if tos_ai:
            zh += "；用户协议含禁止 AI/数据挖掘条款（仅条款，robots 未体现）"
            en += "; the terms of service prohibit AI use / data mining (terms only, not reflected in robots.txt)"
        clarity = (CLARITY_SCORE["meta_or_tos_only"] if tos_ai else
                   (CLARITY_SCORE["partial_paths"] if partial else CLARITY_SCORE["none"]))
        return _r(S.ALLOW_ALL.value, clarity, zh, en)

    if llms or tos_ai:
        return _r(S.ALLOW_ALL.value, CLARITY_SCORE["meta_or_tos_only"] if tos_ai else 0,
                  "没有有效 robots.txt，但有 " + "、".join(x for x, ok in (("llms.txt", llms), ("用户协议禁 AI 条款", tos_ai)) if ok),
                  "No valid robots.txt, but found " + " and ".join(
                      x for x, ok in (("llms.txt", llms), ("a no-AI clause in the terms of service", tos_ai)) if ok))

    return _r(S.NO_RULES.value, CLARITY_SCORE["none"],
              f"没有可用的 robots.txt（{a.status_note or '无'}），也没有其他 AI 信号",
              "No usable robots.txt and no other AI signals")
