"""步骤 3.2 / 3.3：用 Claude 解读不规范写法，并把网站归入五类之一（结构化输出）。

- 模型默认 claude-opus-5-5（可用 AISIG_MODEL 覆盖），adaptive thinking 默认开启，effort=medium。
- 开启服务端 refusal fallback（fallbacks="default"），被安全分类器误拒时自动换模型重试。
- 结果按输入的 SHA-256 缓存在 SQLite，同一份 robots/信号组合只调用一次，保证可复现、省钱。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Literal

from pydantic import BaseModel, Field

from . import crawlers as C
from . import storage
from .config import CLAUDE_EFFORT, CLAUDE_MODEL
from .taxonomy import CATEGORY_DEFINITIONS

MAX_ROBOTS_CHARS = 60_000
BETAS = ["server-side-fallback-2026-07-01"]


# ------------------------------------------------------------------ 输出结构

class AgentIntent(BaseModel):
    as_written: str = Field(description="robots.txt 中的原始 User-agent 写法")
    intended_crawler: str = Field(description="推断的真实爬虫名（若是拼写错误则给出正确 token；未知则原样）")
    is_ai_crawler: bool
    purpose: Literal["training", "search", "user_fetch", "mixed", "traditional_search", "other", "unknown"]
    effect: Literal["blocked_site_wide", "partially_blocked", "allowed", "unclear"]


class NonstandardInterpretation(BaseModel):
    agents: list[AgentIntent]
    comment_meanings: list[str] = Field(description="注释/中文说明/非标准指令的含义，每条一句话（中文）")
    corrections: list[str] = Field(description="发现的拼写错误或非标准指令，以及按意图应如何理解")
    expresses_ai_refusal: bool = Field(description="整体上是否表达了拒绝 AI 爬取/训练的意愿")
    expresses_paid_or_license: bool = Field(description="是否表达了'授权/付费后可用'")
    summary: str = Field(description="一句话总结（中文）")
    summary_en: str = Field(description="The same one-sentence summary in English")


class SiteClassification(BaseModel):
    category: Literal["block_all", "block_training", "paid", "allow_all", "no_rules"]
    clarity_score: int = Field(description="意愿明确度 0-5：5=点名禁止 AI 训练/许可条款，3=笼统整站禁止，1=路径级限制，0=无规则")
    confidence: float = Field(description="0-1 之间的置信度")
    reason: str = Field(description="2-4 句中文理由，引用具体证据")
    reason_en: str = Field(description="The same reason in English (2-4 sentences)")
    key_evidence: list[str] = Field(description="最关键的 1-5 条原文证据（robots 行、meta、条款句子）")


# ------------------------------------------------------------------ 提示词

def _crawler_table() -> str:
    lines = ["token | 公司 | 类型 | 用途"]
    for c in C.load_crawlers():
        lines.append(f"{c.token} | {c.company} | {'AI' if c.is_ai else '传统搜索'} | {c.purpose}")
    return "\n".join(lines)


SYSTEM_PROMPT = f"""你是研究网站 AI 爬取偏好信号的数据标注员，服务于一项关于中文网站 robots.txt 与 AI 爬虫的实证研究。
你的标注会被用来统计和用于法律分析（网站是否"明确表达了拒绝"），所以要忠实于证据：不要臆测网站没写的意图，
证据不足时降低 confidence 并在理由中说明。

## 已知爬虫名单（用途：training=训练，search=AI 搜索索引，user_fetch=用户触发的实时抓取，mixed=混合）
{_crawler_table()}

## robots.txt 语义要点（RFC 9309）
- 爬虫匹配最具体的 User-agent 组；没有点名时使用 `User-agent: *` 组。
- 同一路径以最长匹配为准，长度相同时 Allow 优先；`Disallow:`（空值）表示不限制。
- 新型信号：IETF AIPREF `Content-Usage:`（如 train-ai=n）、Cloudflare `Content-Signal:`（如 ai-train=no）、
  RSL `License:` 指向许可文件、llms.txt、meta `noai`/`noimageai`、TDMRep `tdm-reservation`。

## 分类口径
{CATEGORY_DEFINITIONS}
"""


def _robots_excerpt(text: str | None, analysis: dict) -> str:
    if not text:
        return "（无 robots.txt 正文）"
    if len(text) <= MAX_ROBOTS_CHARS:
        return text
    keep = [l for l in text.splitlines() if "#" in l or "user-agent" in l.lower()][:400]
    return (f"【注意：原文 {len(text)} 字符，过长，以下为节选：开头 20000 字符 + 所有注释与 User-agent 行；"
            f"完整解析结果见'程序解析摘要'】\n" + text[:20000] + "\n...\n" + "\n".join(keep))


# ------------------------------------------------------------------ 调用

class ClaudeUnavailable(RuntimeError):
    pass


_client = None


def get_client():
    global _client
    if _client is None:
        import anthropic
        try:
            # 零参数构造：依次读取 ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / `ant auth login` 的配置
            _client = anthropic.Anthropic()
        except Exception as e:  # 凭证缺失等
            raise ClaudeUnavailable(str(e)) from e
    return _client


def available() -> bool:
    """粗略判断本机是否配置了 Claude 凭证（真正的校验发生在第一次调用时）。"""
    import os
    from pathlib import Path
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()


def _call(con: sqlite3.Connection | None, task: str, payload: dict, schema: type[BaseModel]):
    import anthropic

    key = storage.sha256_json({"task": task, "model": CLAUDE_MODEL, "payload": payload,
                               "schema": schema.model_json_schema()})
    if con is not None:
        row = con.execute("SELECT output FROM llm_interpretations WHERE input_sha256=?", (key,)).fetchone()
        if row:
            return schema.model_validate_json(row["output"]), key, True
    client = get_client()
    user = f"任务：{task}\n\n```json\n{json.dumps(payload, ensure_ascii=False, indent=1)}\n```"
    try:
        resp = client.beta.messages.parse(
            model=CLAUDE_MODEL,
            max_tokens=16000,
            betas=BETAS,
            fallbacks="default",
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": CLAUDE_EFFORT},
            output_format=schema,
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.AuthenticationError as e:
        raise ClaudeUnavailable(f"Claude 认证失败：{e.message}") from e
    except anthropic.RateLimitError as e:
        raise RuntimeError(f"Claude 限流（已自动重试）：{e.message}") from e
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API 错误 {e.status_code}：{e.message}") from e
    except anthropic.APIConnectionError as e:
        raise RuntimeError("无法连接 Claude API") from e
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"Claude 拒绝了该请求：{getattr(resp.stop_details, 'category', None)}")
    if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
        raise RuntimeError(f"Claude 输出不完整（stop_reason={resp.stop_reason}）")
    out = resp.parsed_output
    if con is not None:
        con.execute("INSERT OR REPLACE INTO llm_interpretations VALUES (?,?,?,?)",
                    (key, resp.model, storage.now_iso(), out.model_dump_json()))
    return out, key, False


def interpret_nonstandard(con, robots_text: str, analysis: dict) -> NonstandardInterpretation:
    """3.2：解读拼写错误、注释、中文说明、非标准指令。"""
    payload = {
        "robots_txt": _robots_excerpt(robots_text, analysis),
        "程序检测到的不规范之处": {k: analysis.get(k) for k in (
            "typo_directives", "fuzzy_agents", "unknown_directives", "malformed_lines",
            "rules_before_agent", "ai_comments", "chinese_comments")},
    }
    out, _, _ = _call(con, "解读这份 robots.txt 中不规范的写法：逐个说明 User-agent 的真实意图与效果，"
                           "解释注释/中文说明/非标准指令的含义，判断整体是否表达了拒绝 AI 或授权付费的意愿。",
                      payload, NonstandardInterpretation)
    return out


def classify_site(con, *, domain: str, period: str, robots_text: str | None, analysis: dict,
                  page_signals: dict | None, interpretation: dict | None, rule_result: dict) -> tuple[SiteClassification, str]:
    """3.3：给网站在某时间点归入五类之一并说明理由。"""
    slim = {k: v for k, v in analysis.items() if k not in ("user_agents",)}
    payload = {
        "domain": domain, "period": period,
        "robots_txt": _robots_excerpt(robots_text, analysis),
        "程序解析摘要": slim,
        "页面与其他信号": page_signals or "（历史快照只有 robots.txt，无页面信号）",
        "不规范写法的解读": interpretation,
        "规则基线的判断（仅供参考，可以不同意）": rule_result,
    }
    out, key, _ = _call(con, "根据证据把该网站在该时间点归入五个信号类别之一，给出意愿明确度评分、置信度、理由与关键证据。",
                        payload, SiteClassification)
    return out, key
