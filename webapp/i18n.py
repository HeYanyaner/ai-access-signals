"""中英文界面文字。

- UI[key] = (中文, English)：界面固定文字，模板里用 t("key")。
- ZH2EN：数据里出现的中文标签（类别、行业、统计表列名等）的英文对照，模板里用 tr(text)。
"""
from __future__ import annotations

LANGS = ("zh", "en")
DEFAULT_LANG = "zh"

UI: dict[str, tuple[str, str]] = {
    # 导航
    "brand": ("AI 爬虫信号观察", "AI Crawler Signals"),
    "brand_sub": ("中文网站向 AI 表达的允许与拒绝", "How Chinese websites say yes or no to AI"),
    "nav_lookup": ("查询", "Lookup"),
    "nav_sites": ("网站", "Sites"),
    "nav_stats": ("统计", "Statistics"),
    "nav_method": ("方法", "Method"),
    "lang_switch": ("English", "中文"),
    # 首页
    "hero_title": ("这个网站允许 AI 爬取吗？", "Does this website allow AI crawlers?"),
    "hero_text": ("输入任意网址，检查它的 robots.txt、AI 爬虫点名、IETF AI 偏好、RSL、llms.txt、网页 meta 标签和用户协议，"
                  "并通过 Wayback Machine 查看 2022–2026 年的变化。",
                  "Enter any URL to check its robots.txt, named AI crawlers, IETF AI preferences, RSL, llms.txt, "
                  "page meta tags and terms of service, and see how they changed from 2022 to 2026 via the Wayback Machine."),
    "input_placeholder": ("例如 zhihu.com 或 https://www.people.com.cn/", "e.g. zhihu.com or https://www.people.com.cn/"),
    "analyze": ("分析", "Analyze"),
    "opt_wayback": ("同时获取 2022–2026 历史快照（约 15–40 秒）", "Include 2022–2026 history snapshots (about 15–40 s)"),
    "opt_refresh": ("忽略缓存，重新抓取", "Ignore cache and fetch again"),
    "recent": ("最近分析的网站", "Recently analyzed"),
    "dataset_summary": ("数据集概览", "Dataset at a glance"),
    "sites_collected": ("已采集网站", "Sites collected"),
    "sample_size": ("研究样本", "Research sample"),
    "ai_named_now": ("当前点名禁止 AI 爬虫", "Currently name & block AI crawlers"),
    "new_signal_sites": ("出现新型信号", "Use new-style signals"),
    "err_invalid_domain": ("请输入有效的公网域名或网址。", "Please enter a valid public domain or URL."),
    "err_private_host": ("出于安全考虑，不能分析内网或本机地址。", "For safety, private or local addresses cannot be analyzed."),
    # 任务
    "job_title": ("正在分析", "Analyzing"),
    "job_wait": ("请稍候，页面会自动跳转。", "Please wait; this page will redirect automatically."),
    "job_failed": ("任务失败", "Job failed"),
    "job_back": ("返回", "Back"),
    "step_live": ("抓取当前 robots.txt、llms.txt、首页 meta 与用户协议", "Fetching current robots.txt, llms.txt, homepage meta and terms"),
    "step_wayback": ("查询 Wayback Machine 历史快照", "Querying Wayback Machine snapshots"),
    "step_analyze": ("解析与分类", "Parsing and classifying"),
    "step_claude": ("Claude 解读与分类", "Claude interpretation and classification"),
    "step_done": ("完成", "Done"),
    # 网站详情
    "current_category": ("信号类别（当前）", "Signal category (current)"),
    "clarity": ("意愿明确度", "Clarity of intent"),
    "method": ("判定方法", "Method"),
    "method_rule": ("规则基线", "Rule baseline"),
    "method_claude": ("Claude", "Claude"),
    "confidence": ("置信度", "Confidence"),
    "reason": ("理由", "Reason"),
    "refresh": ("重新抓取", "Refresh"),
    "claude_run": ("让 Claude 解读并分类", "Ask Claude to interpret & classify"),
    "claude_unavailable": ("未检测到 Claude 凭证，当前显示规则基线结果。运行 ant auth login 或设置 ANTHROPIC_API_KEY 后可启用。",
                           "No Claude credentials found; showing the rule baseline. Run `ant auth login` or set "
                           "ANTHROPIC_API_KEY to enable Claude."),
    "claude_interp": ("Claude 对不规范写法的解读", "Claude's reading of non-standard syntax"),
    "corrections": ("拼写错误 / 非标准指令", "Typos / non-standard directives"),
    "comment_meanings": ("注释与中文说明", "Comments and Chinese-language notes"),
    "q1": ("（1）是否有 robots.txt？禁止了哪些路径？", "(1) Is there a robots.txt? Which paths are blocked?"),
    "q2": ("（2）是否点名禁止 AI 爬虫？是否只禁训练、放行搜索？", "(2) Are AI crawlers named and blocked? Training blocked but search allowed?"),
    "q3": ("（3）是否使用了新型信号？", "(3) Are new-style signals used?"),
    "robots_yes": ("有 robots.txt：{lines} 行、{groups} 个 User-agent 组。", "robots.txt found: {lines} lines, {groups} User-agent groups."),
    "robots_no": ("没有可用的 robots.txt（HTTP {status}）。", "No usable robots.txt (HTTP {status})."),
    "wildcard_block": ("User-agent: * 整站禁止", "User-agent: * is blocked site-wide"),
    "wildcard_ok": ("User-agent: * 未整站禁止", "User-agent: * is not blocked site-wide"),
    "whitelist": ("白名单写法：只放行部分传统搜索引擎", "Whitelist style: only some traditional search engines allowed"),
    "blocked_paths": ("对所有爬虫禁止的路径", "Paths blocked for all crawlers"),
    "no_named_ai": ("没有点名任何已知 AI 爬虫。", "No known AI crawler is named."),
    "col_crawler": ("爬虫", "Crawler"),
    "col_written": ("原文写法", "As written"),
    "col_company": ("公司", "Company"),
    "col_purpose": ("用途", "Purpose"),
    "col_effect": ("效果", "Effect"),
    "col_fuzzy": ("拼写近似", "Misspelled"),
    "eff_blocked": ("整站禁止", "Blocked site-wide"),
    "eff_partial": ("部分路径禁止", "Some paths blocked"),
    "eff_allowed": ("允许", "Allowed"),
    "yes": ("是", "Yes"),
    "no": ("否", "No"),
    "training_blocked": ("被禁止的训练爬虫", "Training crawlers blocked"),
    "search_blocked": ("被禁止的 AI 搜索 / 实时抓取爬虫", "AI search / user-fetch crawlers blocked"),
    "train_not_search": ("只禁训练、放行搜索", "Blocks training, allows search"),
    "inherit_note": ("计数包含经由 User-agent: * 继承的效果。", "Counts include rules inherited from User-agent: *."),
    "col_signal": ("信号", "Signal"),
    "col_present": ("是否出现", "Present"),
    "col_evidence": ("证据", "Evidence"),
    "sig_ietf": ("IETF AI 偏好字符串（Content-Usage）", "IETF AI preference (Content-Usage)"),
    "sig_cf": ("Cloudflare Content-Signal", "Cloudflare Content-Signal"),
    "sig_rsl": ("RSL 许可条款", "RSL licensing terms"),
    "sig_llms": ("llms.txt", "llms.txt"),
    "sig_meta": ("网页 AI 相关 meta / X-Robots-Tag", "AI meta tags / X-Robots-Tag"),
    "sig_tdm": ("TDMRep", "TDMRep"),
    "sig_paid": ("付费抓取（HTTP 402 / crawler-price）", "Pay-per-crawl (HTTP 402 / crawler-price)"),
    "sig_tos": ("用户协议禁 AI 训练条款", "No-AI-training clause in terms of service"),
    "homepage_skipped": ("robots.txt 对未点名爬虫整站禁止，本工具遵守规则，未抓取首页与用户协议。",
                         "robots.txt blocks unnamed crawlers site-wide; this tool respects it and did not fetch the "
                         "homepage or terms."),
    "tos_link": ("用户协议", "Terms of service"),
    "nonstandard_warn": ("检测到不规范写法（拼写错误 / 注释 / 中文说明 / 非标准指令），建议用 Claude 解读：",
                         "Non-standard syntax detected (typos / comments / Chinese notes / non-standard directives); "
                         "Claude interpretation recommended:"),
    "timeline": ("2022–2026 变化时间线", "2022–2026 timeline"),
    "period": ("时间点", "Period"),
    "category": ("类别", "Category"),
    "diffs": ("逐年 robots.txt 变化", "Year-by-year robots.txt changes"),
    "no_change": ("无变化", "No change"),
    "lines_changed": ("{n} 行差异", "{n} lines differ"),
    "raw_robots": ("当前 robots.txt 原文", "Current robots.txt (raw)"),
    "fetched_at": ("抓取时间", "Fetched at"),
    "none": ("（无）", "(none)"),
    "no_data_site": ("还没有该网站的数据。", "No data for this site yet."),
    "current": ("当前", "Current"),
    # 网站列表
    "sites_title": ("已采集的网站", "Collected sites"),
    "filter_industry": ("行业", "Industry"),
    "all": ("全部", "All"),
    "col_site": ("网站", "Site"),
    "col_industry": ("行业", "Industry"),
    "no_sites": ("数据库里还没有已采集的网站。先运行 python cli.py collect。",
                 "No collected sites yet. Run `python cli.py collect` first."),
    # 统计
    "stats_title": ("整体统计", "Overall statistics"),
    "core_only": ("只看 300 个核心样本", "Core sample of 300 only"),
    "show_all": ("包含备选网站", "Include reserve sites"),
    "stats_note": ("已采集 {n} 个网站。类别优先采用 Claude 的判断，没有时采用规则基线。'无数据'（抓取失败或无存档）不计入占比。",
                   "{n} sites collected. Claude's label is used where available, otherwise the rule baseline. "
                   "'No data' (fetch failed or not archived) is excluded from shares."),
    "share_by_period": ("各时间点五类信号占比", "Share of the five signal categories by period"),
    "coverage": ("数据覆盖（每个时间点的有效样本）", "Data coverage (valid sample per period)"),
    "by_industry": ("不同行业的差异（当前）", "Differences by industry (current)"),
    "three_questions": ("三个核心问题", "Three research questions"),
    "rq1": ("问题一：中文网站针对 AI 爬虫的规则是什么时候开始增加的？", "Q1: When did AI-specific rules start rising on Chinese sites?"),
    "rq1_note": ("有 robots.txt 的网站中的占比（%）", "Share of sites with a robots.txt (%)"),
    "first_year": ("首次点名 AI 爬虫的年份", "Year AI crawlers were first named"),
    "top_bots": ("被点名禁止最多的 AI 爬虫", "Most frequently blocked AI crawlers"),
    "rq2": ("问题二：哪些行业最积极？（点名禁止 AI 爬虫的网站占比 %）", "Q2: Which industries are most active? (% naming and blocking AI crawlers)"),
    "rq3": ("问题三：新型信号在中文网站里出现了吗？", "Q3: Have new-style signals appeared on Chinese sites?"),
    "agreement": ("规则基线 vs Claude 的一致性", "Rule baseline vs Claude agreement"),
    "download_csv": ("下载全部分类结果 CSV", "Download all classifications (CSV)"),
    "no_stats": ("还没有数据。先运行 python cli.py collect。", "No data yet. Run `python cli.py collect` first."),
    # 方法
    "method_title": ("方法与口径", "Method and definitions"),
    "categories": ("五个信号类别", "The five signal categories"),
    "crawler_list": ("已知 AI 爬虫名单", "Known AI crawler list"),
    "col_kind": ("类型", "Type"),
    "kind_ai": ("AI", "AI"),
    "kind_search": ("传统搜索", "Traditional search"),
    "col_notes": ("说明", "Notes"),
    "footer": ("研究工具 · 仅读取 robots.txt、llms.txt、首页与用户协议 · 礼貌抓取",
               "Research tool · reads only robots.txt, llms.txt, homepage and terms · polite crawling"),
}

PURPOSE = {
    "training": ("训练", "Training"),
    "search": ("AI 搜索", "AI search"),
    "user_fetch": ("用户实时抓取", "User-triggered fetch"),
    "mixed": ("混合", "Mixed"),
}

CATEGORY_DESC = {
    "block_all": ("AI 爬虫无论训练还是搜索都被拒绝：User-agent: * 整站禁止（含只放行传统搜索引擎的白名单写法），"
                  "或同时点名禁止训练爬虫和 AI 搜索爬虫。",
                  "AI crawlers are refused for both training and search: User-agent: * is blocked site-wide "
                  "(including whitelists that only allow traditional search engines), or both training and AI "
                  "search crawlers are named and blocked."),
    "block_training": ("禁止训练用途、允许搜索：点名禁止 GPTBot、ClaudeBot、Google-Extended、CCBot 等，或使用 "
                       "Content-Usage: train-ai=n、Content-Signal: ai-train=no、noai meta、TDMRep。",
                       "Training is refused but search is allowed: GPTBot, ClaudeBot, Google-Extended, CCBot etc. "
                       "are named and blocked, or Content-Usage: train-ai=n, Content-Signal: ai-train=no, noai "
                       "meta tags or TDMRep are used."),
    "paid": ("授权或付费后可用：RSL License 指令、付费抓取（HTTP 402）或明确的商业授权说明。优先级最高。",
             "Available with a licence or payment: an RSL License directive, pay-per-crawl (HTTP 402) or an "
             "explicit commercial-licensing statement. Highest priority."),
    "allow_all": ("有 robots.txt 等规则，但没有对 AI 爬虫整站禁止（可能只限制了个别路径）。",
                  "Rules exist, but no AI crawler is blocked site-wide (some paths may be restricted)."),
    "no_rules": ("没有可用的 robots.txt，也没有任何其他 AI 信号。",
                 "No usable robots.txt and no other AI signal."),
}

ZH2EN: dict[str, str] = {
    # 类别
    "① 全部禁止": "① Block all",
    "② 只禁止AI训练": "② Block AI training only",
    "③ 付费可用": "③ Paid / licensed",
    "④ 全部允许": "④ Allow all",
    "⑤ 没有任何规则": "⑤ No rules",
    "无数据": "No data",
    "当前": "Current",
    # 行业
    "新闻": "News", "电商": "E-commerce", "社交": "Social", "视频": "Video", "知识问答": "Knowledge & Q&A",
    "政务": "Government", "门户搜索": "Portals & search", "科技": "Tech", "AI公司": "AI companies",
    "金融": "Finance", "教育": "Education", "生活服务": "Local services", "游戏": "Games", "汽车": "Auto",
    "旅游出行": "Travel", "阅读文学": "Online literature", "音乐音频": "Music & audio",
    "招聘房产": "Jobs & real estate", "医疗健康": "Health",
    # 统计表列名
    "样本数": "n", "总记录": "Records", "有效": "Valid", "有robots网站数": "Sites with robots.txt",
    "点名AI爬虫": "Name AI crawlers", "点名并禁止AI爬虫": "Name & block AI crawlers",
    "只禁训练放行搜索": "Block training, allow search", "当前样本数": "Current n",
    "增量(百分点)": "Change (pp)", "信号": "Signal", "网站数": "Sites", "占比(%)": "Share (%)",
    "period": "Period", "industry": "Industry", "crawler": "Crawler", "label": "Category",
    # 新型信号
    "IETF AI 偏好字符串（robots Content-Usage）": "IETF AI preference (robots Content-Usage)",
    "Cloudflare Content-Signal": "Cloudflare Content-Signal",
    "RSL 许可条款（robots License）": "RSL licensing terms (robots License)",
    "llms.txt": "llms.txt", "llms-full.txt": "llms-full.txt",
    "首页 AI 相关 meta / X-Robots-Tag（noai 等）": "AI meta tags / X-Robots-Tag on homepage (noai etc.)",
    "TDMRep（tdmrep.json）": "TDMRep (tdmrep.json)",
    "用户协议中的禁 AI/数据挖掘条款": "No-AI / data-mining clause in terms of service",
    "付费/许可信号（RSL link、402、条款）": "Paid / licensing signal (RSL link, 402, terms)",
}

# 统计表的索引列名（pandas 里是英文变量名）
INDEX_NAMES = {"period": ("时间点", "Period"), "industry": ("行业", "Industry"), "crawler": ("爬虫", "Crawler"),
               "rule": ("规则基线 ↓ / Claude →", "Rule ↓ / Claude →")}

PERIOD_ZH = {"current": "当前"}
PERIOD_EN = {"current": "Current"}


def t(key: str, lang: str, **kw) -> str:
    zh, en = UI.get(key, (key, key))
    s = en if lang == "en" else zh
    return s.format(**kw) if kw else s


def tr(text, lang: str):
    """翻译数据里的中文标签；英文模式下找不到对照时原样返回。"""
    if lang != "en" or not isinstance(text, str):
        return text
    return ZH2EN.get(text, text)


def period_label(p: str, lang: str) -> str:
    return (PERIOD_EN if lang == "en" else PERIOD_ZH).get(p, p)


def purpose_label(p: str, lang: str) -> str:
    zh, en = PURPOSE.get(p, (p, p))
    return en if lang == "en" else zh


def index_name(name: str, lang: str) -> str:
    zh, en = INDEX_NAMES.get(name, (name, name))
    return en if lang == "en" else zh
