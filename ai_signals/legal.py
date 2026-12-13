"""步骤 4.3 法律映射：给每种信号一个"意愿明确度"评分，并论证它与《反不正当竞争法》第十三条
"技术管理措施"认定的关系。步骤 5.2 的 Claude"法律视角"也使用这里的评分表和论证框架。

设计原则
- 评分只回答一个事实问题："网站有没有、以多明确的方式表达了拒绝 AI 爬取"。它不是法律结论。
- 每种信号按四个要素评价：AI 特定性、用途区分、机器可读、公认标准。
  "机器可读 + 公认标准"决定它像不像一种"技术"措施；"特定性 + 用途区分"决定"管理意愿"有多明确。
- 一个网站在某个时间点的明确度 = 它出现的所有信号中的最高分；其余信号作为相互印证的证据列出。
"""
from __future__ import annotations

from dataclasses import dataclass

from .page_signals import PageSignals
from .robots_parser import RobotsAnalysis, parse_kv_signal

Y, P, N = "yes", "partial", "no"
NEG = {"n", "no", "false", "0", "disallow", "deny"}


@dataclass(frozen=True)
class SignalType:
    key: str
    score: int
    zh: str
    en: str
    ai_specific: str        # 是否专门针对 AI 爬虫
    use_specific: str       # 是否区分用途（训练 vs 搜索）/写明使用条件
    machine_readable: str   # 爬虫能否在访问时自动读取并执行
    standardized: str       # 是否为公认标准或被主要爬虫普遍遵守
    why_zh: str
    why_en: str


RUBRIC: list[SignalType] = [
    SignalType("named_training_block", 5, "点名整站禁止 AI 训练爬虫", "Names and blocks AI training crawlers site-wide",
               Y, Y, Y, Y,
               "在 RFC 9309 标准文件里点名 GPTBot、ClaudeBot、Google-Extended 等训练爬虫并整站禁止：对象、用途、范围都写明，"
               "爬虫运营者在访问前必然读取，几乎没有误解空间。",
               "Naming training crawlers such as GPTBot, ClaudeBot or Google-Extended in the RFC 9309 file and blocking "
               "them site-wide states the target, the use and the scope. The operator reads it before access, so there "
               "is little room for misunderstanding."),
    SignalType("server_ai_block", 5, "服务器实际拦截 AI 爬虫（实测：浏览器与搜索引擎正常，AI 爬虫被拒或被换成其他页面）",
               "Server actually refuses AI crawlers (tested: browser and search engines get the page, AI crawlers are "
               "refused or served a different page)",
               Y, N, Y, N,
               "不是声明，而是真正执行的技术措施：服务器按爬虫身份区别对待，只对 AI 爬虫拒绝。它最接近第十三条中"
               "\"技术管理措施\"的本义，绕过它需要伪装身份。局限：只测了首页一次，且测试请求并非来自 AI 公司的 IP。",
               "Not a statement but a measure that is actually enforced: the server treats crawlers differently and "
               "refuses only AI crawlers. It is closest to the plain meaning of a technical management measure, and "
               "getting past it requires disguising one's identity. Limits: only the homepage was tested once, and "
               "the test requests did not come from the AI companies' IP addresses."),
    SignalType("pref_train_no", 5, "AI 偏好字符串拒绝训练（Content-Usage: train-ai=n / Content-Signal: ai-train=no）",
               "AI-preference string refusing training (Content-Usage: train-ai=n / Content-Signal: ai-train=no)",
               Y, Y, Y, P,
               "直接用机器可读词汇写出\"不得用于 AI 训练\"，把 robots 协议无法表达的\"用途\"写进了信号；"
               "词汇表仍在 IETF 标准化过程中，遵守程度尚不普遍。",
               "Says \"no AI training\" directly in a machine-readable vocabulary, adding the use that robots.txt cannot "
               "express. The vocabulary is still being standardized at the IETF, so compliance is not yet universal."),
    SignalType("license_terms", 5, "机器可读的许可/付费条款（RSL License、HTTP 402 付费抓取）",
               "Machine-readable licensing / payment terms (RSL License, HTTP 402 pay-per-crawl)",
               Y, Y, Y, P,
               "写明了使用条件（授权或付费才可使用），未满足条件即构成拒绝；条件越具体，越难主张\"以为可以免费使用\"。",
               "States the conditions of use (licence or payment); without them, the answer is no. The more specific the "
               "terms, the harder it is to claim one thought free use was allowed."),
    SignalType("named_ai_block", 4, "点名整站禁止 AI 搜索 / 实时抓取 / 混合用途爬虫",
               "Names and blocks AI search / user-fetch / mixed-use crawlers site-wide",
               Y, N, Y, Y,
               "明确针对 AI 爬虫且使用标准写法，但没有单独说明训练用途；对训练场景的拒绝需要从\"整体拒绝该爬虫\"推出。",
               "Targets AI crawlers in standard syntax but does not address training separately; a refusal of training "
               "has to be inferred from refusing the crawler as a whole."),
    SignalType("generic_block_all", 3, "笼统整站禁止（User-agent: * Disallow: / 或白名单写法）",
               "Generic site-wide block (User-agent: * Disallow: /, or a whitelist)",
               N, N, Y, Y,
               "标准、机器可读、覆盖所有未点名爬虫（包括 AI 爬虫），拒绝本身是清楚的；但它不区分搜索与 AI 训练，"
               "也可能是 AI 爬虫出现前写下的旧规则，需要结合时间线判断网站对 AI 的意愿。",
               "Standard, machine-readable and covering every unnamed crawler, AI crawlers included, so the refusal is "
               "clear. But it does not tell search apart from AI training, and it may predate AI crawlers, so the "
               "timeline is needed to judge the site's intent toward AI."),
    SignalType("server_bot_block", 3, "服务器拦截所有爬虫（实测：冒充的搜索引擎也被拦，属于通用反爬或爬虫身份验证）",
               "Server refuses all crawlers (tested: spoofed search engines are refused too; generic anti-bot or "
               "crawler verification)",
               N, N, Y, N,
               "确实存在执行中的技术措施，AI 爬虫也被挡住；但它不针对 AI，可能只是验证爬虫身份（真正的搜索引擎 IP 能通过），"
               "所以对 AI 的拒绝意愿要结合 robots 等声明判断。",
               "A technical measure is really enforced and AI crawlers are stopped too, but it does not target AI. It "
               "may simply verify crawler identity (real search-engine IPs pass), so the intent toward AI has to be "
               "judged together with robots.txt and other statements."),
    SignalType("ai_meta_tdm", 3, "网页 noai meta / X-Robots-Tag / TDMRep 权利保留",
               "noai meta tags / X-Robots-Tag / TDMRep rights reservation",
               Y, Y, Y, N,
               "专门针对 AI/文本数据挖掘、机器可读，但属于非标准或区域性做法，主要 AI 爬虫是否遵守不确定，且多在页面层面。",
               "AI- and text-and-data-mining-specific and machine-readable, but non-standard or regional. Whether major AI "
               "crawlers honour it is uncertain, and it usually sits at page level."),
    SignalType("tos_clause", 2, "用户协议中的禁 AI / 数据挖掘 / 付费授权条款",
               "No-AI / data-mining / paid-licence clause in the terms of service",
               Y, Y, N, N,
               "意愿可能非常明确，但写在给人看的协议里，爬虫访问时不会读取，也不能自动执行；"
               "它更像合同层面的约定，而不是\"技术\"措施。",
               "The intent can be very clear, but it is written for humans. Crawlers do not read or execute it at access "
               "time, so it is closer to a contractual term than a technical measure."),
    SignalType("partial_paths", 1, "仅路径级限制（如 /admin、/search）", "Path-level restrictions only (e.g. /admin, /search)",
               N, N, Y, Y,
               "表明网站在管理爬虫，但只管理个别路径；对未被限制的内容不能证明存在拒绝意愿。",
               "Shows the site manages crawlers, but only for some paths. It does not prove a refusal for the content "
               "left open."),
    SignalType("none", 0, "没有任何拒绝信号", "No refusal signal", N, N, N, N,
               "不存在可被\"避开\"的措施，行业惯例下视为默认开放。",
               "There is no measure to circumvent; under industry practice the site is treated as open by default."),
]
BY_KEY = {s.key: s for s in RUBRIC}

FACTORS = [
    ("ai_specific", "AI 特定性", "AI-specific"),
    ("use_specific", "用途区分 / 使用条件", "Use-specific / conditions"),
    ("machine_readable", "机器可读", "Machine-readable"),
    ("standardized", "公认标准", "Recognized standard"),
]


def _j(xs, n=6) -> str:
    xs = list(xs)
    return ", ".join(map(str, xs[:n])) + (f" (+{len(xs) - n})" if len(xs) > n else "")


def training_pref_no(a: RobotsAnalysis, ps: PageSignals | None) -> list[str]:
    hits = []
    kv = parse_kv_signal(a.content_usage + a.content_signal + ([ps.http_content_usage] if ps and ps.http_content_usage else []))
    for k, v in kv.items():
        if any(t in k for t in ("train", "ai-train", "train-ai", "train-genai")) and v in NEG:
            hits.append(f"{k}={v}")
    return hits


def inventory(a: RobotsAnalysis, ps: PageSignals | None = None, probe: dict | None = None) -> list[dict]:
    """列出某个时间点出现的全部拒绝类信号，每条带评分与原文证据，按分数从高到低排序。

    probe：实际访问测试的结论（只有"当前"时间点有）。
    """
    found: list[tuple[str, str]] = []
    if probe and probe.get("conclusion") == "ai_specific":
        found.append(("server_ai_block", "refused: " + _j(probe["ai_refused"]) + "; Googlebot / Baiduspider OK"))
    elif probe and probe.get("conclusion") == "all_bots":
        found.append(("server_bot_block", "refused: " + _j(probe["ai_refused"] + probe["controls_refused"], 8)))
    named_blocked = a.ai_named_blocked
    training = [t for t in named_blocked if a.named_ai[t]["purpose"] == "training"]
    other_ai = [t for t in named_blocked if a.named_ai[t]["purpose"] != "training"]
    if training:
        found.append(("named_training_block", "Disallow: / → " + _j(training)))
    pref = training_pref_no(a, ps)
    if pref:
        found.append(("pref_train_no", _j(pref)))
    lic = list(a.rsl_license) + (list(ps.rsl_links) + list(ps.pay_per_crawl) if ps else [])
    if lic:
        found.append(("license_terms", _j(lic, 3)))
    if other_ai:
        found.append(("named_ai_block", "Disallow: / → " + _j(other_ai)))
    if a.wildcard_blocks_all:
        ev = "User-agent: * / Disallow: /"
        if a.whitelist_style:
            allowed = [t for t in a.named_search_engines if t not in a.search_engines_blocked]
            ev += " (whitelist: " + (_j(allowed) or "—") + ")"
        found.append(("generic_block_all", ev))
    if ps and (ps.any_ai_meta or ps.tdmrep):
        ev = list(ps.ai_meta) + ([f"X-Robots-Tag: {ps.x_robots_tag}"] if ps.x_robots_tag and ps.any_ai_meta else [])
        if ps.tdmrep:
            ev.append("tdmrep.json")
        found.append(("ai_meta_tdm", _j(ev, 3)))
    if ps:
        clauses = [c[5:] for c in ps.tos_ai_clauses if c.startswith("[AI]")] + list(ps.tos_paid_clauses)
        if clauses:
            found.append(("tos_clause", " | ".join(clauses[:2])[:300]))
    if not a.wildcard_blocks_all and (a.wildcard_disallowed_paths or any(v["partial"] for v in a.named_ai.values())):
        found.append(("partial_paths", _j(a.wildcard_disallowed_paths, 5) or "named-crawler paths"))
    out = [{"key": k, "score": BY_KEY[k].score, "evidence": ev} for k, ev in found]
    return sorted(out, key=lambda x: -x["score"])


def clarity(a: RobotsAnalysis, ps: PageSignals | None = None, probe: dict | None = None) -> int:
    inv = inventory(a, ps, probe)
    return inv[0]["score"] if inv else 0


def label(key: str, lang: str = "zh") -> str:
    s = BY_KEY[key]
    return s.en if lang == "en" else s.zh


# ------------------------------------------------------------------ 论证（网页"方法"页与 Claude 提示词共用）

ARTICLE_13_ZH = ("修订后的《反不正当竞争法》第十三条禁止经营者以\"避开或者破坏技术管理措施\"等不正当方式获取、"
                 "使用其他经营者合法持有的数据。条文没有说明 robots 协议及新型 AI 偏好信号是否属于\"技术管理措施\"。")
ARTICLE_13_EN = ("Article 13 of China's revised Anti-Unfair Competition Law prohibits obtaining or using data lawfully held "
                 "by another business by improper means such as \"circumventing or damaging technical management "
                 "measures.\" It does not say whether robots.txt or the new AI-preference signals count as such measures.")

ARGUMENT: list[dict] = [
    {"zh_t": "1. 争点在哪里",
     "en_t": "1. Where the dispute lies",
     "zh": "robots.txt 等信号不是加密或登录墙，爬虫在技术上可以无视它们。所以真正的问题是：一个\"声明式\"、机器可读的访问规则，"
           "能否算作\"技术管理措施\"；无视它，能否算作\"避开\"。法院此前只在搜索引擎场景下讨论过 robots 协议"
           "（百度诉 360 案），把它作为行业惯例和商业道德的依据；AI 训练场景还没有判决。",
     "en": "robots.txt and similar signals are not encryption or a login wall; a crawler can technically ignore them. "
           "The real question is whether a declarative, machine-readable access rule can count as a technical "
           "management measure, and whether ignoring it counts as circumvention. Courts have discussed robots.txt "
           "only for search engines (Baidu v. Qihoo 360), treating it as evidence of industry practice and business "
           "ethics. There is no ruling yet on AI training."},
    {"zh_t": "2. 核心主张：以意愿明确度作为认定标准",
     "en_t": "2. Main claim: use clarity of intent as the test",
     "zh": "技术管理措施的功能，是让数据持有者对\"谁可以、为了什么、以何种方式\"访问数据进行管理，并让获取者能够识别这种管理。"
           "因此，一个信号越能同时满足三点，越应当被认定为技术管理措施：(a) 管理意愿——持有者确实想限制，而不是默认开放；"
           "(b) 针对性——针对的正是被诉的这类爬虫与用途（AI 训练）；(c) 可识别性——以爬虫访问时必然读取、可以自动执行的"
           "机器可读方式，放在公认的位置。本工具的 0–5 分评分就是这三点的量化：四个要素中，\"机器可读\"与\"公认标准\""
           "对应措施的\"技术性\"和可识别性，\"AI 特定性\"与\"用途区分\"对应管理意愿的明确程度。",
     "en": "A technical management measure lets the data holder manage who may access data, for what purpose and how, "
           "and lets the accessing party recognize that management. So the more a signal satisfies three conditions, "
           "the stronger the case that it is a technical management measure: (a) intent to manage, meaning the holder "
           "really wants to restrict rather than stay open by default; (b) targeting, meaning it addresses the kind of "
           "crawler and use in dispute (AI training); (c) recognizability, meaning it is machine-readable, placed "
           "where crawlers must read it at access time, and can be executed automatically. The 0–5 score quantifies "
           "these. Of its four factors, machine-readable and recognized standard capture how technical and "
           "recognizable the measure is; AI-specific and use-specific capture how clear the intent is."},
    {"zh_t": "3. 为什么明确度越高，越应当认定",
     "en_t": "3. Why higher clarity should mean recognition",
     "zh": "第一，\"避开\"以明知为前提。点名 GPTBot 或写明 train-ai=n，本身就是对该爬虫运营者的具体通知，"
           "使其无法主张不知情或误以为只针对搜索。第二，它弥补了 robots 协议的结构缺陷：robots 只能说\"允许/禁止\"，"
           "分不清搜索与训练；点名训练爬虫或使用 AI 偏好字符串，把\"用途\"写进了信号，使\"拒绝 AI 训练\"成为可证明的事实，"
           "同时不妨碍网站对搜索开放。第三，标准化程度越高，行业遵守越普遍，无视它就越偏离公认的商业道德，越能说明获取方式"
           "\"不正当\"。第四，时间维度可以举证：认定以被爬取当时为准，本工具用 Wayback 快照和 SHA-256 哈希保存每年的规则，"
           "可以证明\"在被爬时网站已经明确拒绝\"。",
     "en": "First, circumvention presupposes knowledge. Naming GPTBot or writing train-ai=n is a specific notice to that "
           "crawler's operator, who then cannot claim ignorance or believe the rule only targets search. Second, it "
           "fixes a structural flaw of robots.txt: robots.txt only says allow or block and cannot tell search from "
           "training. Naming training crawlers or using AI-preference strings puts the use into the signal, making "
           "\"refused AI training\" a provable fact while the site stays open to search. Third, the more standard "
           "the signal, the more widely it is honoured, so ignoring it departs further from accepted business ethics "
           "and better shows that the means were improper. Fourth, timing can be proven. What matters is the rule at "
           "the time of crawling, and this tool stores each year's rules with Wayback snapshots and SHA-256 hashes to "
           "show that the site had clearly refused when it was crawled."},
    {"zh_t": "3a. 声明之外：服务器是否真的拦截",
     "en_t": "3a. Beyond statements: does the server actually block?",
     "zh": "robots.txt 等都是\"声明\"。本工具还做了实际访问测试：分别以浏览器、AI 爬虫、传统搜索引擎和本工具自己的身份请求首页。"
           "如果浏览器和搜索引擎都能正常打开，只有 AI 爬虫被拒绝或被换成其他页面，就说明网站在服务器层面真正执行了针对 AI 的"
           "技术措施——这最接近第十三条\"技术管理措施\"的本义，也能回应\"robots 协议没有技术强制力\"的抗辩。"
           "如果冒充的搜索引擎也被拦，则只能说明存在通用反爬或爬虫身份验证。把\"声明\"和\"实测\"对照，可以区分说到做到、"
           "只是声明、以及没有写出来的拦截三种情况。",
     "en": "robots.txt and the rest are statements. The tool also runs a live access test, requesting the homepage as a "
           "browser, as AI crawlers, as traditional search engines and as itself. If the browser and search engines get "
           "the page and only AI crawlers are refused or served a different page, the site really enforces an "
           "AI-specific technical measure at the server. That is closest to the plain meaning of a technical management "
           "measure, and it answers the defence that robots.txt has no technical force. If spoofed search engines are "
           "refused too, it only shows generic anti-bot protection or crawler verification. Comparing statements with "
           "the test separates three cases: rules that are enforced, rules that are only declared, and blocking that "
           "is never written down."},
    {"zh_t": "4. 各分数段的建议处理",
     "en_t": "4. Suggested treatment by score",
     "zh": "5 分（点名训练爬虫、train-ai=n、机器可读许可条款）：最有力，可推定构成技术管理措施。4 分（点名 AI 爬虫但未区分训练）："
           "较有力，拒绝针对 AI 且标准化，训练意愿需从整体拒绝推出。3 分（笼统整站禁止，或非标准的 noai/TDMRep）：个案判断，"
           "结合时间线——AI 爬虫出现后新增或维持的整站禁止，比多年未变的旧规则更能说明对 AI 的拒绝。2 分（仅用户协议条款）："
           "意愿可能清楚，但不是技术措施，更适合通过合同或其他条款主张。1 分及以下：一般不构成。",
     "en": "Score 5 (named training crawlers, train-ai=n, machine-readable licence terms): strongest; presume a "
           "technical management measure. Score 4 (AI crawlers named but training not singled out): strong; the "
           "refusal targets AI and is standard, and the training intent follows from the overall refusal. Score 3 "
           "(generic site-wide block, or non-standard noai/TDMRep): decide case by case using the timeline. A "
           "site-wide block added or kept after AI crawlers appeared says more about AI than an old rule left "
           "unchanged for years. Score 2 (terms of service only): the intent may be clear, but it is not a technical "
           "measure; contract or other provisions are a better fit. Score 1 or 0: generally not a measure."},
    {"zh_t": "5. 局限与反方观点",
     "en_t": "5. Limits and counterarguments",
     "zh": "有观点认为技术管理措施应限于具有实际阻断效果的访问控制（登录、验证码、频率限制、反爬防火墙）。本工具中\"无数据\"的部分网站"
           "（如 robots.txt 地址返回反爬验证页）正属于这种强措施，可以作为对照。评分高也不等于违法：第十三条还要求获取方式不正当、"
           "损害其他经营者合法权益、扰乱竞争秩序等，评分只回答\"网站是否明确表达了拒绝\"这一事实问题。最后，测量结果显示中文网站很少使用"
           "新型信号，多数案件会落在 3 分区间——这恰恰说明需要司法解释明确标准。本分析是研究性论证，不构成法律意见。",
     "en": "One view is that technical management measures should be limited to access controls that actually block "
           "(logins, CAPTCHAs, rate limits, anti-bot firewalls). Some sites marked \"No data\" here, whose robots.txt "
           "URL returns an anti-bot challenge, are such stronger measures and serve as a comparison. A high score "
           "also does not mean a violation: Article 13 also requires improper means, harm to another business's "
           "lawful interests and disruption of competition. The score only answers the factual question of whether "
           "the site clearly expressed refusal. Finally, the data show that Chinese sites rarely use the new signals, "
           "so most disputes would fall in the score-3 band, which is exactly why a judicial interpretation is "
           "needed. This is a research argument, not legal advice."},
]


def rubric_text(lang: str = "zh") -> str:
    """评分表的纯文本版本，写入 Claude 提示词。"""
    rows = []
    for s in RUBRIC:
        f = ", ".join(f"{(zh if lang == 'zh' else en)}={getattr(s, k)}" for k, zh, en in FACTORS)
        rows.append(f"- {s.score} 分 | {s.key} | {s.zh} | {f} | {s.why_zh}")
    return "\n".join(rows)


def argument_text() -> str:
    return "\n\n".join(f"{p['zh_t']}\n{p['zh']}" for p in ARGUMENT)
