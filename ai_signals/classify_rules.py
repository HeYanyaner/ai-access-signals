"""规则基线分类：不调用 Claude 也能给出五类之一。用于 (a) 没有 API 时的离线结果；(b) 与 Claude 结果对照。"""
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


def classify_rule(a: RobotsAnalysis, ps: PageSignals | None = None, fetch_status: int | None = 200) -> dict:
    """返回 {category, clarity, reason}。"""
    # 抓取失败：403/412/5xx/超时 —— 不能等同于"没有规则"
    if not a.has_robots and a.status_note.startswith("返回的是 HTML"):
        return {"category": UNAVAILABLE, "clarity": None,
                "reason": "robots.txt 地址返回 HTML（疑似反爬验证页或软404），无法判断，不计入统计"}
    if not a.has_robots and (fetch_status is None or fetch_status in (401, 403, 412, 429) or fetch_status >= 500):
        return {"category": UNAVAILABLE, "clarity": None,
                "reason": f"robots.txt 无法读取（{a.status_note or fetch_status}），不计入统计"}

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
        return {"category": S.PAID.value, "clarity": CLARITY_SCORE["paid_license"],
                "reason": f"发现许可/付费信号：{src[:2]}"}

    if a.wildcard_blocks_all:
        why = "User-agent: * 整站禁止" + ("（白名单写法：只放行部分传统搜索引擎）" if a.whitelist_style else "")
        clarity = CLARITY_SCORE["named_ai_block"] if named_blocked else CLARITY_SCORE["generic_block_all"]
        if named_blocked:
            why += f"；并点名禁止 {', '.join(named_blocked[:6])}"
        return {"category": S.BLOCK_ALL.value, "clarity": clarity, "reason": why}

    if named_training_blocked and named_search_blocked:
        return {"category": S.BLOCK_ALL.value, "clarity": CLARITY_SCORE["named_ai_block"],
                "reason": f"点名禁止训练爬虫 {named_training_blocked[:5]} 且禁止 AI 搜索/实时抓取爬虫 {named_search_blocked[:5]}"}

    if named_training_blocked or pref_no:
        bits = []
        if named_training_blocked:
            bits.append(f"点名整站禁止训练爬虫 {named_training_blocked[:6]}")
        if pref_no:
            bits.append(f"AI 偏好字符串 {pref_no}")
        bits.append("AI 搜索爬虫与传统搜索引擎未被禁止")
        return {"category": S.BLOCK_TRAINING.value, "clarity": CLARITY_SCORE["named_training_block"],
                "reason": "；".join(bits)}

    if named_search_blocked:
        # 只禁 AI 搜索、不禁训练：少见，归入"全部禁止"不合适，仍属于对 AI 的拒绝；保守归入 ①
        return {"category": S.BLOCK_ALL.value, "clarity": CLARITY_SCORE["named_ai_block"],
                "reason": f"点名禁止 AI 搜索/实时抓取爬虫 {named_search_blocked[:5]}（未单独区分训练）"}

    if ai_meta or tdm:
        return {"category": S.BLOCK_TRAINING.value, "clarity": CLARITY_SCORE["meta_or_tos_only"],
                "reason": f"robots 未限制 AI，但页面有 AI 相关 meta/TDMRep 保留：{(ps.ai_meta if ps else [])[:3]}"}

    if a.has_robots and a.n_groups > 0:
        partial = bool(a.wildcard_disallowed_paths) or any(v["partial"] for v in a.named_ai.values())
        extra = "；用户协议含禁止 AI/数据挖掘条款（仅条款，robots 未体现）" if tos_ai else ""
        return {"category": S.ALLOW_ALL.value,
                "clarity": CLARITY_SCORE["meta_or_tos_only"] if tos_ai else
                (CLARITY_SCORE["partial_paths"] if partial else CLARITY_SCORE["none"]),
                "reason": ("存在 robots.txt，仅有路径级限制 " + str(a.wildcard_disallowed_paths[:5]) if partial
                           else "存在 robots.txt，但未对任何爬虫整站禁止") + extra}

    if llms or tos_ai:
        return {"category": S.ALLOW_ALL.value, "clarity": CLARITY_SCORE["meta_or_tos_only"] if tos_ai else 0,
                "reason": "没有有效 robots.txt，但有 " + ("llms.txt " if llms else "") + ("用户协议禁 AI 条款" if tos_ai else "")}

    return {"category": S.NO_RULES.value, "clarity": CLARITY_SCORE["none"],
            "reason": f"没有可用的 robots.txt（{a.status_note or '无'}），也没有其他 AI 信号"}
