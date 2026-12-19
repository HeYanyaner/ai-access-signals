# ai-access-signals：中文网站 AI 爬虫信号分析

一个 Python Web 应用（Flask，中英文双语）+ 数据流水线：分析任意网站通过 robots.txt 等渠道向 AI 爬虫表达的"允许/拒绝"信号，
并用 Wayback Machine 历史快照追踪 2022–2026 年的变化。样本为 300 个中文网站（另有 39 个备选）。

## 对 robots 的重点审查

| 问题 | 实现位置 |
|---|---|
| (1) 是否有 robots.txt？禁止了哪些路径？ | `robots_parser.py`（RFC 9309：分组、最长匹配、Allow 优先、`*`/`$` 通配；识别软 404 / 反爬页） |
| (2) 是否点名禁止 AI 爬虫？是否只禁训练、放行搜索？ | `crawlers.py` + `data/ai_crawlers.csv`（48 个爬虫：公司、训练/搜索/实时抓取）；逐个爬虫计算实际效果（含 `*` 继承） |
| (3) 是否使用 IETF AI 偏好、RSL、llms.txt、AI meta、用户协议禁 AI 条款？ | robots 中的 `Content-Usage` / `Content-Signal` / `License`；`page_signals.py` 处理 llms.txt、meta `noai`、TDMRep、HTTP 402、用户协议句子级检索 |
| (4) 服务器是否真的拦截 AI 爬虫？（声明之外的实际行为） | `probe.py`：以电脑和手机浏览器、5 个 AI 爬虫、Googlebot / Baiduspider（对照）和本工具自己的身份各请求一次首页，比较服务器反应，并与 robots.txt 对照 |

## 步骤对应

| 步骤 | 内容 | 文件 |
|---|---|---|
| 1.1 | 300 个中文网站，19 个行业（新闻、电商、社交、视频、知识问答、政务等） | `data/sites.csv`（`core=1` 为 300 个核心样本，`core=0` 为备选） |
| 1.2 | 已知 AI 爬虫名单 | `data/ai_crawlers.csv` |
| 1.3 | 五类信号定义 + 意愿明确度评分 | `ai_signals/taxonomy.py` |
| 2.1 | 当前 robots.txt、llms.txt、首页 meta、用户协议 | `ai_signals/collect.py::collect_live` |
| 2.2 | Wayback CDX：每年一份快照（最接近 7 月 1 日，优先 HTTP 200，下载后校验内容） | `ai_signals/collect.py::collect_wayback` |
| 2.3 | 原始文件按"网站/来源/时间戳"保存 + SHA-256 清单 | `ai_signals/storage.py`，`data/raw/` |
| 3.1 | robots 解析、AI 爬虫点名判断 | `ai_signals/robots_parser.py` |
| 3.2 | 不规范写法交给 Claude 解读（结构化输出） | `ai_signals/llm.py::interpret_nonstandard` |
| 3.3 | Claude 分到五类并给理由 | `ai_signals/llm.py::classify_site` |
| 4.1 | SQLite + pandas：占比、行业差异、逐年变化 | `ai_signals/analysis.py` |
| 4.2 | 三个核心问题 | `analysis.q1_* / q2_* / q3_*` |
| 4.3 | 法律映射：意愿明确度评分表（0–5）与第十三条论证 | `ai_signals/legal.py`（网页"方法"页展示） |
| 5.2 | "法律视角"按钮：Claude 分析信号在第十三条下的证明力 | `llm.py::legal_view`，`pipeline.py::legal_evidence`，`/site/<域名>/legal` |
| 补充 | 实际访问测试（服务器是否真的拦截） | `ai_signals/probe.py`，`python cli.py probe` |

## 安装

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Claude 凭证（只有第 3.2/3.3 步需要；没有凭证时一切照常运行，只是使用规则基线分类）：

```bash
ant auth login        # 或者 export ANTHROPIC_API_KEY=...
```

请在 User-Agent 中写上你的联系方式（礼貌抓取的要求）：

```bash
export AISIG_CONTACT="mailto:你的邮箱"
```

## 使用

```bash
python cli.py init                      # 建库，导入网站与爬虫名单
python cli.py collect --skip-done       # 采集 300 个网站（当前 + Wayback），可断点续跑；约 2–3 小时
python cli.py collect --category 新闻    # 只采集一个行业
python cli.py analyze                   # 从原始文件离线重新解析 + 规则分类（可复现）
python cli.py classify --skip-done      # Claude 解读与分类（结果按输入哈希缓存）
python cli.py probe --skip-done         # 实际访问测试（每站 10 个请求，约 13 秒）
python cli.py report                    # 打印统计与三个核心问题
python cli.py verify                    # 校验所有原始文件的 SHA-256
python app.py                           # 打开网页 http://127.0.0.1:5000（--port 可改端口）
```

## 网页（版本 2：Flask + 中英文切换）

右上角可在 **中文 / English** 之间切换（记在 cookie 里，也可用 `?lang=en`）。页面：

| 网址 | 内容 |
|---|---|
| `/` | 查询：输入任意网址；后台抓取并显示进度，完成后跳转到详情页；数据集概览与最近分析的网站 |
| `/site/<域名>` | 网站详情：信号类别、明确度、四个审查问题（含实际访问测试）、新型信号证据、2022–2026 时间线图、逐年 robots.txt diff、原文与哈希；可一键让 Claude 解读并分类，或删除该网站数据 |
| `/site/<域名>/legal` | 法律视角：选定时间点的明确度评分、信号证据与快照哈希；Claude 生成第十三条下的证明力分析 |
| `/sites` | 已采集网站一览（按行业筛选，每年一个类别徽章） |
| `/stats` | 整体统计：五类占比图、行业差异、三个核心问题、规则 vs Claude 一致性、CSV 下载 |
| `/method` | 五类定义、意愿明确度评分表与第十三条论证、已知 AI 爬虫名单 |

实现：`webapp/`（`views.py` 路由、`i18n.py` 双语文字、`jobs.py` 后台任务、`templates/` 页面、`static/` 样式与脚本）。
Chart.js 已放在 `webapp/static/vendor/`，不依赖外部 CDN。规则分类与 Claude 分类都同时输出中文和英文理由。
单站查询会拒绝内网 / 本机地址（防止 SSRF）。

## 方法说明（写论文时需要交代的口径）

- **抓取礼貌**：每个网站最多约 6 个请求（robots、llms.txt、llms-full.txt、tdmrep.json、首页、用户协议），
  同站间隔 1.5 秒，诚实 UA。若 robots.txt 对未点名爬虫整站禁止，本工具不抓首页与用户协议（可用
  `--ignore-robots-for-pages` 关闭，但会在数据中标明）。因此"白名单"网站的 meta/条款信号会缺失。
- **抓取失败 ≠ 没有规则**：403/412/5xx/超时记为"无数据"，不计入五类占比。
- **Wayback**：一次 CDX 查询覆盖 2022–2026；每年按优先级尝试最多 6 份候选快照，跳过反爬验证页、错误 JSON
  等无效内容（保存为 `robots_invalid`）。2026 年取最接近今天/7 月 1 日的快照。部分网站部分年份没有有效存档，
  在"数据覆盖"表中列出。
- **点名的判定**：按 RFC 9309 精确匹配产品名；拼写近似（如 `GPT-Bot`、`ClaudBot`）按意图计入并标记为不规范，
  交由 Claude 复核。"整站禁止"指任意深层路径被禁止（而不仅是 `/`）。
- **分类优先级**：③ 付费 > ① 全部禁止 > ② 只禁训练 > ④ 全部允许 > ⑤ 没有规则（详见 `taxonomy.py`，
  同一套口径写进了 Claude 的提示词）。规则基线与 Claude 的一致性矩阵在报告中输出，可作为 3.4 人工抽查的起点。
- **Claude**：默认 `claude-opus-5-5`、adaptive thinking、`effort=medium`（可用 `AISIG_MODEL`、`AISIG_EFFORT` 覆盖），
  开启服务端 refusal fallback；结构化输出由 Pydantic 校验。
- **意愿明确度（4.3）**：每种信号按 AI 特定性、用途区分、机器可读、公认标准四个要素评分（0–5），
  网站在某时间点的分数取出现信号的最高分；评分表与论证见 `legal.py`。它只回答"是否明确表达了拒绝"，不是法律结论。
- **实际访问测试**：每个身份只请求首页一次、不重试，User-Agent 末尾附本研究说明与联系方式；原始响应全部保存。
  测试请求并非来自 AI 公司 IP，所以用冒充的 Googlebot / Baiduspider 作对照：对照也被拦，结论为"拦截所有爬虫"
  （通用反爬或爬虫身份验证），不认定为针对 AI。这一步会以 robots.txt 禁止的 AI 爬虫身份访问首页，属于测量所必需，
  默认不在批量采集中运行，需要单独执行 `cli.py probe` 或在网页上点按钮。
- **样本来源**：`data/sites.csv` 是按行业手工整理的知名中文网站列表，参考站长之家行业排名的常见站点；
  正式写论文前建议对照站长之家当期排名核对并记录核对日期。

## 许可证 / License

- 代码 / Code: [GNU AGPL v3.0](LICENSE). Copyright (c) 2026 He Yanyan. 修改后作为网络服务提供时，也须公开源代码。If you run a modified version as a network service, you must offer its source code to users.
- 原始网站内容（robots.txt、网页等）版权归各网站所有，本仓库不再分发。Raw website content (robots.txt, pages) belongs to the respective sites and is not redistributed here.
