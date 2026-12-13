"""步骤 1.2：已知 AI 爬虫名单的加载与匹配（含拼写错误的模糊匹配）。"""
from __future__ import annotations

import csv
import difflib
import re
from dataclasses import dataclass
from functools import lru_cache

from .config import CRAWLERS_CSV


@dataclass(frozen=True)
class Crawler:
    token: str
    company: str
    country: str
    kind: str      # ai | search（传统搜索引擎）
    purpose: str   # training | search | user_fetch | mixed
    notes: str
    notes_en: str = ""

    @property
    def is_ai(self) -> bool:
        return self.kind == "ai"


@lru_cache(maxsize=1)
def load_crawlers() -> tuple[Crawler, ...]:
    with open(CRAWLERS_CSV, encoding="utf-8") as f:
        return tuple(Crawler(**row) for row in csv.DictReader(f))


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def match_user_agent(ua_value: str) -> tuple[Crawler | None, bool]:
    """把 robots.txt 里的 User-agent 值对应到已知爬虫。

    返回 (crawler, is_fuzzy)。is_fuzzy=True 表示是拼写近似（如 "GPT-Bot"、"ClaudBot"），
    这类情况会被标记为"不规范写法"交给 Claude 复核。
    """
    v = ua_value.strip()
    if not v or v == "*":
        return None, False
    crawlers = load_crawlers()
    low = v.lower()
    # 精确（大小写不敏感）
    for c in crawlers:
        if c.token.lower() == low:
            return c, False
    # 规范化后相等（去掉空格/连字符等），例如 "Google Extended"
    nv = _norm(v)
    for c in crawlers:
        if _norm(c.token) == nv:
            return c, True
    # 模糊匹配拼写错误
    names = {_norm(c.token): c for c in crawlers}
    close = difflib.get_close_matches(nv, list(names), n=1, cutoff=0.85)
    if close:
        return names[close[0]], True
    return None, False


def ai_crawlers() -> list[Crawler]:
    return [c for c in load_crawlers() if c.is_ai]


def training_crawlers() -> list[Crawler]:
    return [c for c in load_crawlers() if c.is_ai and c.purpose == "training"]


def ai_search_crawlers() -> list[Crawler]:
    return [c for c in load_crawlers() if c.is_ai and c.purpose in ("search", "user_fetch")]


def search_engines() -> list[Crawler]:
    return [c for c in load_crawlers() if c.kind == "search"]
