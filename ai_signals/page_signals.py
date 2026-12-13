"""第三层"新型信号"：llms.txt、首页 AI meta 标签、TDMRep、RSL、付费抓取、用户协议禁 AI 训练条款。"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .robots_parser import looks_like_html

AI_META_NAMES = {"robots", "googlebot", "bingbot", "baiduspider", "gptbot", "claudebot", "ccbot",
                 "google-extended", "bytespider", "tdm-reservation", "tdm-policy", "ai", "aipref"}
AI_META_VALUE_RE = re.compile(r"\b(noai|noimageai|no-ai|notrain|no-train|ai-train|train-ai|genai)\b", re.I)

TOS_LINK_RE = re.compile(r"(用户协议|服务协议|服务条款|使用条款|用户服务协议|法律声明|版权声明|用户须知|网站声明|免责声明|"
                         r"terms of (use|service)|legal notice)", re.I)
TOS_PRIORITY = ["用户协议", "服务协议", "服务条款", "使用条款", "法律声明", "版权声明", "免责声明", "terms"]

AI_TERM_RE = re.compile(r"(人工智能|\bAI\b|机器学习|深度学习|模型训练|训练.{0,8}模型|大模型|大语言模型|生成式|"
                        r"数据挖掘|文本挖掘|text and data mining|machine learning|artificial intelligence|爬虫|机器人|自动化程序|抓取|采集)", re.I)
AI_CORE_RE = re.compile(r"(人工智能|\bAI\b|机器学习|深度学习|模型训练|训练.{0,8}模型|大模型|大语言模型|生成式|"
                        r"数据挖掘|文本挖掘|text and data mining|machine learning|artificial intelligence)", re.I)
PROHIBIT_RE = re.compile(r"(禁止|不得|严禁|未经.{0,12}(许可|授权|同意)|不允许|prohibit|not permitted|may not)", re.I)
PAID_RE = re.compile(r"(pay[- ]per[- ]crawl|付费|收费|商业授权|商业许可|licen[cs]ing|license fee|授权费)", re.I)


@dataclass
class PageSignals:
    homepage_status: int | None = None
    homepage_skipped: str = ""
    meta_robots: list[str] = field(default_factory=list)       # 所有 robots 类 meta
    ai_meta: list[str] = field(default_factory=list)           # AI 相关 meta（noai / tdm-reservation 等）
    x_robots_tag: str = ""
    http_content_usage: str = ""
    rsl_links: list[str] = field(default_factory=list)
    pay_per_crawl: list[str] = field(default_factory=list)
    has_llms_txt: bool = False
    llms_txt_preview: str = ""
    has_llms_full: bool = False
    tdmrep: dict | None = None
    tos_url: str = ""
    tos_status: int | None = None
    tos_ai_clauses: list[str] = field(default_factory=list)
    tos_paid_clauses: list[str] = field(default_factory=list)

    @property
    def any_ai_meta(self) -> bool:
        return bool(self.ai_meta) or bool(AI_META_VALUE_RE.search(self.x_robots_tag or ""))

    @property
    def paid_signal(self) -> bool:
        return bool(self.rsl_links or self.pay_per_crawl or self.tos_paid_clauses)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["any_ai_meta"] = self.any_ai_meta
        d["paid_signal"] = self.paid_signal
        return d


def is_valid_text_file(status: int | None, content: bytes | None, content_type: str = "") -> bool:
    if status != 200 or not content:
        return False
    text = content[:2000].decode("utf-8", errors="ignore").lstrip()
    if looks_like_html(text) or "html" in content_type.lower():
        return False
    # 很多中文网站对不存在的路径返回 200 + JSON 错误体，如 {"code":404,...}
    if text.startswith(("{", "[")):
        return False
    return True



def parse_homepage(html: bytes, base_url: str, ps: PageSignals) -> str | None:
    """解析首页 meta 标签，返回找到的用户协议链接（如有）。"""
    soup = BeautifulSoup(html, "html.parser")
    for m in soup.find_all("meta"):
        name = (m.get("name") or m.get("property") or "").strip().lower()
        content = (m.get("content") or "").strip()
        if not name:
            continue
        if name in AI_META_NAMES:
            entry = f"{name}: {content}"
            if name in ("robots", "googlebot", "bingbot", "baiduspider"):
                ps.meta_robots.append(entry)
            if name.startswith("tdm-") or name in ("gptbot", "claudebot", "ccbot", "google-extended",
                                                   "bytespider", "ai", "aipref") or AI_META_VALUE_RE.search(content):
                ps.ai_meta.append(entry)
    for link in soup.find_all("link"):
        rel = " ".join(link.get("rel") or []).lower()
        typ = (link.get("type") or "").lower()
        if "license" in rel and ("rsl" in typ or link.get("href", "").endswith(".xml")):
            ps.rsl_links.append(urljoin(base_url, link.get("href", "")))
    # 用户协议链接
    best, best_rank = None, 99
    for a in soup.find_all("a", href=True):
        txt = a.get_text(" ", strip=True)[:40]
        if TOS_LINK_RE.search(txt):
            rank = next((i for i, k in enumerate(TOS_PRIORITY) if k.lower() in txt.lower()), 50)
            href = a["href"]
            if href.startswith(("javascript:", "#", "mailto:")):
                continue
            if rank < best_rank:
                best, best_rank = urljoin(base_url, href), rank
    return best


def scan_tos(html: bytes, ps: PageSignals):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = soup.get_text("\n", strip=True)
    for sent in re.split(r"[。；;\n]", text):
        s = sent.strip()
        if len(s) < 6:
            continue
        if AI_TERM_RE.search(s) and PROHIBIT_RE.search(s):
            # 只把真正提到 AI/训练/数据挖掘的句子当作"禁 AI 训练条款"；笼统的反爬条款单独留存在前缀里
            tag = "[AI]" if AI_CORE_RE.search(s) else "[爬虫]"
            ps.tos_ai_clauses.append(f"{tag} {s[:300]}")
        if AI_CORE_RE.search(s) and PAID_RE.search(s):
            ps.tos_paid_clauses.append(s[:300])
    ps.tos_ai_clauses = ps.tos_ai_clauses[:20]
    ps.tos_paid_clauses = ps.tos_paid_clauses[:10]


def tos_has_ai_clause(ps: PageSignals) -> bool:
    return any(c.startswith("[AI]") for c in ps.tos_ai_clauses)


def parse_tdmrep(content: bytes) -> dict | None:
    """只有真正包含 tdm-reservation 字段的 JSON 才算 TDMRep。"""
    try:
        data = json.loads(content.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if "tdm-reservation" in json.dumps(data) else None
