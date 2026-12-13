"""步骤 3.1：robots.txt 解析（遵循 RFC 9309），并检测 AI 相关信号与不规范写法。

对 robots 的重点审查：
 (1) 是否有 robots.txt？禁止了哪些路径？
 (2) 是否点名禁止了 AI 爬虫？是否"禁止训练爬虫但允许搜索爬虫"？
 (3) 是否使用了 IETF AI 偏好字符串（Content-Usage）、Cloudflare Content-Signal、RSL License 等新型信号？
"""
from __future__ import annotations

import difflib
import re
from dataclasses import asdict, dataclass, field

from . import crawlers as C

KNOWN_DIRECTIVES = {
    "user-agent", "allow", "disallow", "sitemap", "crawl-delay", "host",
    "clean-param", "request-rate", "visit-time", "noindex",
    "content-usage",   # IETF AIPREF（draft-ietf-aipref-attach）
    "content-signal",  # Cloudflare Content Signals Policy
    "license",         # RSL (Really Simple Licensing)
}
STANDARD_DIRECTIVES = {"user-agent", "allow", "disallow", "sitemap"}  # RFC 9309 + sitemap

AI_COMMENT_RE = re.compile(
    r"(\bai\b|a\.i\.|gpt|llm|chatgpt|openai|claude|gemini|artificial intelligence|machine learning|"
    r"\btrain|dataset|scrap|licen[cs]|commercial|pay|"
    r"人工智能|大模型|模型训练|训练|机器学习|生成式|数据挖掘|爬虫|采集|抓取|授权|许可|商业|付费|禁止|版权)",
    re.I,
)
CJK_RE = re.compile(r"[一-鿿]")
PROBE_PATH = "/aisig-probe/article/12345.html"  # 用于判断"整站禁止"的任意深层路径


@dataclass
class Group:
    agents: list[str]
    rules: list[tuple[str, str]] = field(default_factory=list)  # (allow|disallow, path)
    extras: list[tuple[str, str]] = field(default_factory=list)  # 组内其他指令


@dataclass
class RobotsAnalysis:
    has_robots: bool
    status_note: str = ""
    n_lines: int = 0
    n_groups: int = 0
    user_agents: list[str] = field(default_factory=list)
    wildcard_disallowed_paths: list[str] = field(default_factory=list)
    wildcard_blocks_all: bool = False          # User-agent: * 整站禁止
    whitelist_style: bool = False              # * 整站禁止 + 放行部分搜索引擎
    # 点名的 AI 爬虫：token -> {"blocked": bool, "partial": bool, "purpose": .., "fuzzy": bool, "as_written": ..}
    named_ai: dict = field(default_factory=dict)
    named_search_engines: dict = field(default_factory=dict)
    # 实际效果（含 * 组的继承）：
    training_bots_blocked: list[str] = field(default_factory=list)
    training_bots_allowed: list[str] = field(default_factory=list)
    ai_search_bots_blocked: list[str] = field(default_factory=list)
    ai_search_bots_allowed: list[str] = field(default_factory=list)
    search_engines_blocked: list[str] = field(default_factory=list)
    blocks_training_allows_search: bool = False
    # 新型信号
    content_usage: list[str] = field(default_factory=list)    # IETF aipref
    content_signal: list[str] = field(default_factory=list)   # Cloudflare
    rsl_license: list[str] = field(default_factory=list)
    sitemaps: list[str] = field(default_factory=list)
    # 不规范写法
    unknown_directives: list[str] = field(default_factory=list)
    typo_directives: list[str] = field(default_factory=list)
    fuzzy_agents: list[str] = field(default_factory=list)
    malformed_lines: list[str] = field(default_factory=list)
    rules_before_agent: int = 0
    ai_comments: list[str] = field(default_factory=list)
    chinese_comments: list[str] = field(default_factory=list)

    @property
    def needs_llm(self) -> bool:
        return bool(
            self.typo_directives or self.fuzzy_agents or self.malformed_lines
            or self.ai_comments or self.chinese_comments or self.rules_before_agent
            or [d for d in self.unknown_directives if d not in KNOWN_DIRECTIVES]
        )

    @property
    def ai_named_any(self) -> bool:
        return bool(self.named_ai)

    @property
    def ai_named_blocked(self) -> list[str]:
        return [t for t, v in self.named_ai.items() if v["blocked"]]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["needs_llm"] = self.needs_llm
        d["ai_named_blocked"] = self.ai_named_blocked
        return d


# ---------------------------------------------------------------- 解析

def looks_like_html(text: str) -> bool:
    head = text.lstrip()[:500].lower()
    return head.startswith("<!doctype") or "<html" in head or "<head" in head or "<body" in head


def _split(line: str) -> tuple[str, str]:
    """返回 (内容, 注释)"""
    if "#" in line:
        i = line.index("#")
        return line[:i].strip(), line[i + 1:].strip()
    return line.strip(), ""


def parse_groups(text: str, a: RobotsAnalysis) -> list[Group]:
    groups: list[Group] = []
    cur: Group | None = None
    last_was_agent = False
    known = sorted(KNOWN_DIRECTIVES)
    for raw in text.splitlines():
        content, comment = _split(raw.replace("﻿", ""))
        if comment:
            if AI_COMMENT_RE.search(comment):
                a.ai_comments.append(comment[:300])
            if CJK_RE.search(comment):
                a.chinese_comments.append(comment[:300])
        if not content:
            continue
        if ":" not in content:
            a.malformed_lines.append(content[:200])
            if CJK_RE.search(content) and content not in a.chinese_comments:
                a.chinese_comments.append(content[:300])
            continue
        key, val = content.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key not in KNOWN_DIRECTIVES:
            close = difflib.get_close_matches(key, known, n=1, cutoff=0.75)
            if close:
                a.typo_directives.append(f"{key} -> {close[0]}")
                key = close[0]            # 按意图纠正后继续解析
            else:
                a.unknown_directives.append(key)
                continue
        if key == "user-agent":
            if cur is None or not last_was_agent:
                cur = Group(agents=[])
                groups.append(cur)
            cur.agents.append(val)
            last_was_agent = True
            continue
        last_was_agent = False
        if key == "sitemap":
            a.sitemaps.append(val)
        elif key == "content-usage":
            a.content_usage.append(val)
        elif key == "content-signal":
            a.content_signal.append(val)
        elif key == "license":
            a.rsl_license.append(val)
        elif key in ("allow", "disallow"):
            if cur is None:
                a.rules_before_agent += 1
                continue
            cur.rules.append((key, val))
        elif cur is not None:
            cur.extras.append((key, val))
    return groups


# ---------------------------------------------------------------- 匹配（RFC 9309）

def _pattern_to_regex(path: str) -> re.Pattern:
    anchored = path.endswith("$")
    if anchored:
        path = path[:-1]
    rx = "".join(".*" if ch == "*" else re.escape(ch) for ch in path)
    return re.compile("^" + rx + ("$" if anchored else ""))


def is_allowed(rules: list[tuple[str, str]], path: str) -> bool:
    best_len, best_allow = -1, True
    for kind, pat in rules:
        if pat == "":
            continue  # 空 Disallow 表示不限制
        if _pattern_to_regex(pat).match(path):
            ln = len(pat)
            if ln > best_len or (ln == best_len and kind == "allow"):
                best_len, best_allow = ln, (kind == "allow")
    return best_allow


def _agent_key(v: str) -> str:
    return v.split("/")[0].strip().lower()


def rules_for(groups: list[Group], token: str, fuzzy_map: dict[str, str]) -> tuple[list, bool]:
    """返回该爬虫适用的规则，以及是否有专门（点名）的组。fuzzy_map: 写法 -> 意图 token。"""
    t = token.lower()
    specific = []
    for g in groups:
        for ag in g.agents:
            k = _agent_key(ag)
            if k == t or fuzzy_map.get(k) == t:
                specific.extend(g.rules)
                break
    if specific or any(
        _agent_key(ag) == t or fuzzy_map.get(_agent_key(ag)) == t for g in groups for ag in g.agents
    ):
        return specific, True
    star = [r for g in groups if any(ag.strip() == "*" for ag in g.agents) for r in g.rules]
    return star, False


def analyze_robots(text: str | None, status: int | None = 200) -> RobotsAnalysis:
    if text is None or status is None or status >= 400:
        return RobotsAnalysis(has_robots=False, status_note=f"HTTP {status}" if status else "unreachable")
    if looks_like_html(text):
        return RobotsAnalysis(has_robots=False, status_note="返回的是 HTML 页面而非 robots.txt（软404）")
    a = RobotsAnalysis(has_robots=True, n_lines=len(text.splitlines()))
    groups = parse_groups(text, a)
    if not groups and not (a.content_usage or a.content_signal or a.rsl_license):
        a.has_robots = bool(text.strip())
        a.status_note = "文件为空或没有任何有效规则" if not text.strip() else "没有 User-agent 组"
    a.n_groups = len(groups)
    a.user_agents = sorted({ag for g in groups for ag in g.agents})

    # 拼写近似的 UA
    fuzzy_map: dict[str, str] = {}
    for ag in a.user_agents:
        crawler, fuzzy = C.match_user_agent(_agent_key(ag))
        if crawler and fuzzy:
            fuzzy_map[_agent_key(ag)] = crawler.token.lower()
            a.fuzzy_agents.append(f"{ag} -> {crawler.token}")

    star_rules = [r for g in groups if any(ag.strip() == "*" for ag in g.agents) for r in g.rules]
    a.wildcard_disallowed_paths = sorted({p for k, p in star_rules if k == "disallow" and p})
    a.wildcard_blocks_all = bool(star_rules) and not is_allowed(star_rules, PROBE_PATH)

    for c in C.load_crawlers():
        rules, named = rules_for(groups, c.token, fuzzy_map)
        blocked = not is_allowed(rules, PROBE_PATH)
        partial = (not blocked) and any(k == "disallow" and p for k, p in rules)
        if named:
            written = next((ag for g in groups for ag in g.agents
                            if _agent_key(ag) == c.token.lower() or fuzzy_map.get(_agent_key(ag)) == c.token.lower()), c.token)
            info = {"blocked": blocked, "partial": partial, "purpose": c.purpose,
                    "company": c.company, "fuzzy": _agent_key(written) in fuzzy_map, "as_written": written}
            (a.named_ai if c.is_ai else a.named_search_engines)[c.token] = info
        if c.kind == "search":
            if blocked:
                a.search_engines_blocked.append(c.token)
        elif c.purpose == "training":
            (a.training_bots_blocked if blocked else a.training_bots_allowed).append(c.token)
        elif c.purpose in ("search", "user_fetch"):
            (a.ai_search_bots_blocked if blocked else a.ai_search_bots_allowed).append(c.token)

    allowed_engines = [c.token for c in C.search_engines() if c.token not in a.search_engines_blocked]
    a.whitelist_style = a.wildcard_blocks_all and bool(allowed_engines)
    named_training_blocked = [t for t, v in a.named_ai.items() if v["blocked"] and v["purpose"] == "training"]
    a.blocks_training_allows_search = bool(named_training_blocked) and bool(a.ai_search_bots_allowed) \
        and not a.wildcard_blocks_all
    return a


def parse_kv_signal(values: list[str]) -> dict[str, str]:
    """把 'train-ai=n, search=y' 或 'ai-train=no' 解析成字典。"""
    out: dict[str, str] = {}
    for v in values:
        for part in re.split(r"[,;\s]+", v):
            if "=" in part:
                k, val = part.split("=", 1)
                out[k.strip().lower()] = val.strip().lower()
    return out
