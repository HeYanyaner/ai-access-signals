"""步骤 1.3：信号分类定义。"""
from __future__ import annotations

from enum import Enum


class SignalCategory(str, Enum):
    BLOCK_ALL = "block_all"            # ① 全部禁止
    BLOCK_TRAINING = "block_training"  # ② 只禁止 AI 训练
    PAID = "paid"                      # ③ 付费可用
    ALLOW_ALL = "allow_all"            # ④ 全部允许
    NO_RULES = "no_rules"              # ⑤ 没有任何规则


CATEGORY_LABELS = {
    SignalCategory.BLOCK_ALL: "① 全部禁止",
    SignalCategory.BLOCK_TRAINING: "② 只禁止AI训练",
    SignalCategory.PAID: "③ 付费可用",
    SignalCategory.ALLOW_ALL: "④ 全部允许",
    SignalCategory.NO_RULES: "⑤ 没有任何规则",
}

# 判定口径（同时写入给 Claude 的提示词，保证人工规则与模型使用同一套定义）
CATEGORY_DEFINITIONS = """\
五个信号类别（每个网站/每个时间点只能归入一类，按以下优先级判断）：

③ paid（付费可用）——网站表达了"AI 可以用，但需授权/付费"：
   robots.txt 中有 RSL `License:` 指令、指向许可条款或付费抓取（pay-per-crawl / HTTP 402）的说明，
   或注释/条款中明确写出"商业授权后方可用于 AI/数据使用需付费"等。优先级最高。

① block_all（全部禁止）——AI 爬虫无论训练还是搜索/实时抓取都被拒绝：
   - `User-agent: *` 下 `Disallow: /`（整站禁止所有爬虫，或只放行少数传统搜索引擎的白名单写法，
     使所有未点名的 AI 爬虫被整站禁止）；或
   - 点名禁止了 AI 训练爬虫，同时也禁止了 AI 搜索/实时抓取爬虫（如 OAI-SearchBot、PerplexityBot、ChatGPT-User）。

② block_training（只禁止 AI 训练）——禁止训练用途，但允许搜索/检索用途：
   - 点名整站禁止 GPTBot、ClaudeBot、Google-Extended、CCBot、Bytespider 等训练爬虫，
     而 AI 搜索爬虫与传统搜索引擎仍被允许；或
   - 使用 IETF AI 偏好 `Content-Usage: train-ai=n` / Cloudflare `Content-Signal: ai-train=no` 等只针对训练的偏好；
   - 或 meta 标签 noai / TDMRep `tdm-reservation: 1` 等保留训练/文本数据挖掘权利、但未拒绝搜索。

④ allow_all（全部允许）——存在 robots.txt 等规则，但没有对 AI 爬虫整站禁止
   （可能只禁止了 /admin、/search 等个别路径；这些路径级限制不改变类别）。

⑤ no_rules（没有任何规则）——没有可用的 robots.txt（404/空文件/非文本错误页），
   也没有 llms.txt、AI meta 标签、AI 偏好字符串等任何信号。
"""

# 意愿明确度评分：完整评分表与论证见 legal.py（4.3）。这里保留旧名称，供分类代码引用。
CLARITY_SCORE = {
    "named_training_block": 5,   # 点名禁止 AI 训练爬虫 / train-ai=n
    "paid_license": 5,           # RSL / HTTP 402 等机器可读许可条款
    "named_ai_block": 4,         # 点名禁止 AI 爬虫（未区分训练）
    "generic_block_all": 3,      # 笼统整站禁止（* Disallow: /）或白名单
    "ai_meta_tdm": 3,            # noai meta / X-Robots-Tag / TDMRep
    "meta_or_tos_only": 2,       # 仅用户协议条款
    "partial_paths": 1,          # 只有路径级限制
    "none": 0,                   # 没有任何规则
}
