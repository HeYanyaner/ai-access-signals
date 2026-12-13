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
    "step_probe": ("实际访问测试：以浏览器、AI 爬虫、搜索引擎等 10 种身份请求首页（约 15 秒）",
                   "Live access test: requesting the homepage under 10 identities (about 15 s)"),
    "opt_probe": ("同时做实际访问测试（以 AI 爬虫等身份请求首页，看服务器是否真的拦截）",
                  "Also run a live access test (request the homepage as AI crawlers etc. to see if the server really blocks)"),
    "q4": ("（4）服务器是否真的拦截 AI 爬虫？（实际访问测试）", "(4) Does the server actually block AI crawlers? (live access test)"),
    "probe_intro": ("robots.txt 只是\"声明\"。这里用 10 种身份各请求一次首页，比较服务器的实际反应，并和 robots.txt 的规则对照。",
                    "robots.txt is only a statement. Here the homepage is requested once under each of 10 identities to compare "
                    "how the server actually responds, and the result is checked against robots.txt."),
    "probe_none": ("还没有做实际访问测试。", "No live access test yet."),
    "probe_run": ("运行实际访问测试", "Run live access test"),
    "probe_rerun": ("重新测试", "Test again"),
    "probe_at": ("测试时间", "Tested at"),
    "probe_caveat": ("局限：测试请求不是从 AI 公司的 IP 发出的，有的网站会验证爬虫身份，所以用 Googlebot、Baiduspider 作对照；"
                     "只测首页一次，不代表全站。每个请求的 User-Agent 末尾都附有本研究的说明。",
                     "Limits: the test requests do not come from the AI companies' IP addresses, and some sites verify crawler "
                     "identity, so Googlebot and Baiduspider are used as controls. Only the homepage is tested once, which may "
                     "not represent the whole site. Every request's User-Agent ends with a note identifying this research."),
    "concl_ai_specific": ("服务器只拦截 AI 爬虫：浏览器和搜索引擎都能正常打开，以下 AI 爬虫被拒绝或被换成其他页面：{bots}",
                          "The server blocks only AI crawlers: the browser and search engines get the page, but these AI "
                          "crawlers are refused or served a different page: {bots}"),
    "concl_all_bots": ("服务器拦截所有爬虫：AI 爬虫被拦，冒充的搜索引擎（{ctrl}）也被拦。这是通用反爬或爬虫身份验证，不能认定专门针对 AI。",
                       "The server blocks all crawlers: AI crawlers are refused, and so are spoofed search engines ({ctrl}). "
                       "This is generic anti-bot protection or crawler verification, not AI-specific."),
    "concl_no_block": ("服务器没有拦截任何 AI 爬虫：所有身份得到的页面基本相同。",
                       "The server blocks no AI crawler: every identity gets essentially the same page."),
    "concl_visitor_check": ("普通浏览器访问也要先通过验证，搜索引擎被放行；AI 爬虫得到的待遇和普通访客相同，不算专门针对 AI。",
                            "Ordinary browsers must pass a check first while search engines are let through; AI crawlers "
                            "are treated like ordinary visitors, so this is not AI-specific."),
    "concl_baseline_blocked": ("连浏览器和搜索引擎都打不开首页（反爬验证或网站故障），无法判断。",
                               "Even the browser and search engines cannot open the homepage (anti-bot check or outage), so "
                               "no conclusion is possible."),
    "probe_undeclared": ("没写出来的拦截：robots.txt 允许 {bots}，服务器却拦截了它们。",
                         "Undeclared blocking: robots.txt allows {bots}, but the server blocks them."),
    "col_identity": ("身份", "Identity"), "col_group": ("类型", "Type"), "col_status": ("HTTP", "HTTP"),
    "col_size": ("大小", "Size"), "col_result": ("服务器反应", "Server response"),
    "col_robots": ("robots.txt", "robots.txt"), "col_match": ("声明 vs 实际", "Statement vs reality"),
    "grp_browser": ("浏览器（基准）", "Browser (baseline)"), "grp_ai_training": ("AI 训练", "AI training"),
    "grp_ai_search": ("AI 搜索", "AI search"), "grp_search_control": ("传统搜索（对照）", "Traditional search (control)"),
    "grp_self": ("本工具（未点名爬虫）", "This tool (unnamed crawler)"),
    "st_ok": ("正常", "OK"), "st_blocked": ("拒绝", "Refused"), "st_challenge": ("验证页", "Challenge page"),
    "st_different": ("换成其他页面", "Different page"), "st_error": ("连接失败", "Connection failed"),
    "rb_yes": ("禁止", "Disallowed"), "rb_no": ("允许", "Allowed"),
    "m_enforced": ("说到做到", "Enforced"), "m_declared_only": ("只是声明", "Declared only"),
    "m_undeclared": ("没写出来的拦截", "Undeclared block"), "m_open": ("都允许", "Open"),
    "m_same_as_visitor": ("与普通访客相同", "Same as ordinary visitors"),
    "id_browser": ("浏览器（电脑）", "Browser (desktop)"), "id_browser_mobile": ("浏览器（手机）", "Browser (mobile)"),
    "id_self": ("本工具", "This tool"),
    "m_unverified_bot": ("验证爬虫身份", "Verifies crawler identity"),
    "probe_stats": ("实际访问测试", "Live access test"),
    "probe_stats_note": ("只统计做过测试的网站。下表是逐个 AI 爬虫身份的\"robots 声明 vs 服务器实际\"次数。",
                         "Only sites that were tested. The second table counts, per AI crawler identity, robots.txt "
                         "statements against what the server actually did."),
    "step_legal": ("Claude 生成法律视角分析", "Claude writing the legal view"),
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
    "delete": ("删除", "Delete"),
    "delete_confirm": ("确定删除 {domain} 的全部采集数据吗？包括数据库记录和原始文件，无法撤销。"
                       "（研究样本名单不受影响，以后可以重新采集。）",
                       "Delete all collected data for {domain}? This removes its database records and raw files "
                       "and cannot be undone. (The research sample list is unaffected; you can collect it again.)"),
    "deleted_msg": ("已删除 {domain} 的全部采集数据。", "All collected data for {domain} has been deleted."),
    "legal_btn": ("法律视角", "Legal view"),
    "legal_title": ("法律视角：第十三条下的证明力", "Legal view: evidentiary strength under Article 13"),
    "legal_period": ("分析的时间点", "Period analyzed"),
    "legal_period_hint": ("应选择被爬取时的时间点。历史年份只有 robots.txt 存档，没有当时的网页与用户协议。",
                          "Pick the period when the crawling happened. Past years only have the archived robots.txt, "
                          "not the pages or terms of that time."),
    "legal_show": ("查看", "Show"),
    "legal_signals": ("意愿明确度：出现的信号", "Clarity of intent: signals found"),
    "legal_score": ("意愿明确度", "Clarity score"),
    "legal_no_signals": ("这个时间点没有任何拒绝类信号，明确度为 0。", "No refusal signal in this period; clarity is 0."),
    "legal_unavailable": ("这个时间点的 robots.txt 无法读取（反爬页或抓取失败），不能评分。",
                          "The robots.txt for this period could not be read (anti-bot page or fetch failure), so it cannot be scored."),
    "legal_snapshot": ("证据快照", "Evidence snapshot"),
    "legal_claude": ("Claude 的法律视角分析", "Claude's legal analysis"),
    "legal_run": ("让 Claude 生成法律视角分析", "Ask Claude for a legal analysis"),
    "legal_rerun": ("重新生成", "Regenerate"),
    "legal_none_yet": ("还没有生成这个时间点的分析。", "No analysis for this period yet."),
    "legal_other_lang": ("目前只有英文版分析：", "Only a Chinese version exists so far:"),
    "legal_strength": ("整体证明力", "Overall evidentiary strength"),
    "strength_strong": ("强", "Strong"), "strength_moderate": ("中", "Moderate"),
    "strength_weak": ("弱", "Weak"), "strength_none": ("无", "None"),
    "legal_factors": ("要素评价", "Factor assessment"),
    "legal_counter": ("被诉方可能的抗辩", "Likely counterarguments"),
    "legal_preserve": ("应固定或补强的证据", "Evidence to preserve or strengthen"),
    "legal_caveats": ("局限", "Limits"),
    "legal_disclaimer": ("研究性分析，不构成法律意见。评分只回答\"网站是否明确表达了拒绝\"这一事实问题。",
                         "Research analysis, not legal advice. The score only answers the factual question of whether "
                         "the site clearly expressed refusal."),
    "legal_see_method": ("评分表与完整论证见\"方法\"页。", "See the Method page for the full rubric and argument."),
    "assess_supports": ("支持", "Supports"), "assess_neutral": ("中性", "Neutral"), "assess_undermines": ("削弱", "Undermines"),
    "factor_management_intent": ("管理意愿", "Intent to manage"), "factor_specificity": ("针对性", "Targeting"),
    "factor_use_distinction": ("用途区分", "Use distinction"), "factor_machine_readability": ("机器可读", "Machine-readable"),
    "factor_standardization": ("标准化", "Standardization"), "factor_timing": ("时间点", "Timing"),
    "factor_consistency": ("相互印证", "Consistency"),
    "fv_yes": ("是", "Yes"), "fv_partial": ("部分", "Partly"), "fv_no": ("否", "No"),
    "rubric_title": ("意愿明确度评分与第十三条（4.3 法律映射）", "Clarity of intent and Article 13 (4.3 legal mapping)"),
    "rubric_intro": ("每种信号按四个要素评价，得到 0–5 分；一个网站在某个时间点的明确度取它出现的所有信号中的最高分。",
                     "Each signal type is rated on four factors to give a 0–5 score. A site's score for a period is the "
                     "highest score among the signals it shows."),
    "col_score": ("分数", "Score"),
    "col_why": ("理由", "Rationale"),
    "argument_title": ("论证：明确度越高，越应当认定为技术管理措施", "Argument: the clearer the signal, the stronger the case for a technical management measure"),
    "clarity_dist": ("意愿明确度分布（%）", "Clarity-of-intent distribution (%)"),
    "clarity_dist_note": ("每个网站每个时间点取最高分；≥4 分为点名 AI 爬虫或更明确的信号。",
                          "Highest score per site and period; ≥4 means AI crawlers are named or the signal is clearer."),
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
    "增量(百分点)": "Change (pp)", "平均分": "Mean score", "≥4 分占比(%)": "Share ≥4 (%)",
    "结论": "Conclusion", "对照": "Comparison",
    "只拦截 AI 爬虫": "Blocks only AI crawlers", "拦截所有爬虫（含冒充的搜索引擎）": "Blocks all crawlers (incl. spoofed search engines)",
    "未拦截": "No blocking", "普通访客也需验证（AI 爬虫同等待遇）": "Visitors checked too (AI treated the same)", "浏览器也打不开（无法判断）": "Browser blocked too (inconclusive)",
    "说到做到（robots 禁止且服务器拦截）": "Enforced (disallowed and blocked)", "与普通访客相同（需验证）": "Same as visitors (checked)",
    "只是声明（robots 禁止但服务器放行）": "Declared only (disallowed but served)",
    "没写出来的拦截（robots 允许但服务器拦截）": "Undeclared block (allowed but blocked)", "都允许": "Open",
    "0 分": "0", "1 分": "1", "2 分": "2", "3 分": "3", "4 分": "4", "5 分": "5", "信号": "Signal", "网站数": "Sites", "占比(%)": "Share (%)",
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
