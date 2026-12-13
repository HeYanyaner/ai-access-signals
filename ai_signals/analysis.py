"""步骤 4.1 / 4.2：用 pandas 从 SQLite 做统计，并回答三个核心问题。"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter

import pandas as pd

from .classify_rules import UNAVAILABLE
from .taxonomy import CATEGORY_LABELS, SignalCategory

PERIOD_ORDER = ["2022", "2023", "2024", "2025", "2026", "current"]
CAT_ORDER = [CATEGORY_LABELS[c] for c in SignalCategory]


def load_frames(con: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    cls = pd.read_sql("SELECT * FROM classifications", con)
    sites = pd.read_sql("SELECT * FROM sites", con)
    ra = pd.read_sql("SELECT * FROM robots_analysis", con)
    ps = pd.read_sql("SELECT * FROM page_signals", con)
    return {"cls": cls, "sites": sites, "ra": ra, "ps": ps}


def final_labels(con, prefer="claude") -> pd.DataFrame:
    """每个 (网站, 时间点) 一个最终类别：有 Claude 结果用 Claude，否则用规则基线。"""
    f = load_frames(con)
    cls = f["cls"]
    if cls.empty:
        return pd.DataFrame(columns=["domain", "name", "industry", "core", "period", "category", "label", "method",
                                     "clarity", "reason", "reason_en", "confidence"])
    cls["rank"] = (cls["method"] != prefer).astype(int)
    best = cls.sort_values("rank").drop_duplicates(["domain", "period"])
    df = best.merge(f["sites"].rename(columns={"category": "industry"}), on="domain", how="left")
    df["label"] = df["category"].map(lambda c: CATEGORY_LABELS.get(SignalCategory(c)) if c != UNAVAILABLE else "无数据")
    if "reason_en" not in df.columns:
        df["reason_en"] = None
    return df[["domain", "name", "industry", "core", "period", "category", "label", "method", "clarity", "reason",
               "reason_en", "confidence"]]


def category_share(df: pd.DataFrame) -> pd.DataFrame:
    """各时间点五类信号占比（剔除无数据）。"""
    d = df[df["category"] != UNAVAILABLE]
    t = pd.crosstab(d["period"], d["label"], normalize="index").mul(100).round(1)
    t = t.reindex(index=[p for p in PERIOD_ORDER if p in t.index], columns=[c for c in CAT_ORDER if c in t.columns])
    t["样本数"] = d.groupby("period").size()
    return t


def industry_share(df: pd.DataFrame, period="current") -> pd.DataFrame:
    d = df[(df["period"] == period) & (df["category"] != UNAVAILABLE)]
    t = pd.crosstab(d["industry"], d["label"], normalize="index").mul(100).round(1)
    t = t.reindex(columns=[c for c in CAT_ORDER if c in t.columns])
    t["样本数"] = d.groupby("industry").size()
    return t.sort_values(t.columns[0], ascending=False) if not t.empty else t


def clarity_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """4.3：各时间点意愿明确度（0–5）的分布（%）与平均分，剔除无数据。"""
    d = df[(df["category"] != UNAVAILABLE) & df["clarity"].notna()].copy()
    if d.empty:
        return pd.DataFrame()
    d["clarity"] = d["clarity"].astype(int)
    t = pd.crosstab(d["period"], d["clarity"], normalize="index").mul(100).round(1)
    t = t.reindex(index=[p for p in PERIOD_ORDER if p in t.index], columns=range(6), fill_value=0.0)
    t.columns = [f"{c} 分" for c in t.columns]
    g = d.groupby("period")["clarity"]
    t["平均分"] = g.mean().round(2)
    t["≥4 分占比(%)"] = (g.apply(lambda s: (s >= 4).mean() * 100)).round(1)
    t["样本数"] = g.size()
    return t


def coverage(con) -> pd.DataFrame:
    """数据覆盖：每个时间点有可用数据的网站数（Wayback 缺失是主要风险，需要写进论文）。"""
    df = final_labels(con)
    if df.empty:
        return df
    g = df.groupby("period").agg(总记录=("domain", "count"), 无数据=("category", lambda s: (s == UNAVAILABLE).sum()))
    g["有效"] = g["总记录"] - g["无数据"]
    return g.reindex([p for p in PERIOD_ORDER if p in g.index])


def _detail(ra: pd.DataFrame) -> pd.DataFrame:
    ra = ra.copy()
    ra["d"] = ra["detail"].map(json.loads)
    return ra


# ------------------------------------------------------------------ 三个核心问题

def q1_when_ai_rules_rose(con) -> dict:
    """问题一：中文网站针对 AI 爬虫的规则是什么时候开始增加的？"""
    ra = pd.read_sql("SELECT ra.*, s.category AS industry FROM robots_analysis ra JOIN sites s USING(domain)", con)
    if ra.empty:
        return {"by_period": pd.DataFrame(), "first_year": pd.Series(dtype=int), "top_bots": pd.DataFrame()}
    ra = _detail(ra[ra["has_robots"] == 1])
    by = ra.groupby("period").agg(
        有robots网站数=("domain", "count"),
        点名AI爬虫=("ai_named_any", "mean"),
        点名并禁止AI爬虫=("n_ai_named_blocked", lambda s: (s > 0).mean()),
        只禁训练放行搜索=("blocks_training_allows_search", "mean"),
    )
    for c in ["点名AI爬虫", "点名并禁止AI爬虫", "只禁训练放行搜索"]:
        by[c] = (by[c] * 100).round(1)
    by = by.reindex([p for p in PERIOD_ORDER if p in by.index])
    # 每个网站首次点名 AI 爬虫的年份
    yrs = ra[(ra["period"] != "current") & (ra["ai_named_any"] == 1)]
    first = yrs.groupby("domain")["period"].min().value_counts().sort_index()
    # 被点名最多的 AI 爬虫（按时间点）
    cnt = []
    for p, g in ra.groupby("period"):
        c = Counter(t for d in g["d"] for t, v in d["named_ai"].items() if v["blocked"])
        for tok, n in c.items():
            cnt.append({"period": p, "crawler": tok, "sites": n})
    top = pd.DataFrame(cnt)
    if not top.empty:
        top = top.pivot_table(index="crawler", columns="period", values="sites", fill_value=0)
        top = top.reindex(columns=[p for p in PERIOD_ORDER if p in top.columns])
        top = top.sort_values(top.columns[-1], ascending=False)
    return {"by_period": by, "first_year": first, "top_bots": top}


def q2_most_active_industries(con) -> pd.DataFrame:
    """问题二：哪些行业最积极？—— 当前点名 AI 爬虫比例，以及相对 2022/2023 的增量。"""
    ra = pd.read_sql("SELECT ra.domain, ra.period, ra.ai_named_any, ra.n_ai_named_blocked, ra.has_robots, "
                     "s.category AS industry FROM robots_analysis ra JOIN sites s USING(domain)", con)
    if ra.empty:
        return pd.DataFrame()
    ra["ai_block"] = (ra["n_ai_named_blocked"] > 0).astype(int)
    p = ra.pivot_table(index="industry", columns="period", values="ai_block", aggfunc="mean").mul(100).round(1)
    p = p.reindex(columns=[c for c in PERIOD_ORDER if c in p.columns])
    n = ra[ra["period"] == "current"].groupby("industry").size().rename("当前样本数")
    out = p.join(n)
    base = next((c for c in ("2022", "2023") if c in out.columns), None)
    last = "current" if "current" in out.columns else (out.columns[-2] if len(out.columns) > 1 else None)
    if base and last:
        out["增量(百分点)"] = (out[last] - out[base]).round(1)
    sort_col = last or out.columns[0]
    return out.sort_values(sort_col, ascending=False)


def q3_new_signals(con) -> pd.DataFrame:
    """问题三：新型信号在中文网站里出现了吗？"""
    ra = pd.read_sql("SELECT * FROM robots_analysis WHERE period='current'", con)
    ps = pd.read_sql("SELECT * FROM page_signals", con)
    n = len(ra)
    rows = [
        ("IETF AI 偏好字符串（robots Content-Usage）", int(ra["has_content_usage"].sum()) if n else 0),
        ("Cloudflare Content-Signal", int(ra["has_content_signal"].sum()) if n else 0),
        ("RSL 许可条款（robots License）", int(ra["has_rsl"].sum()) if n else 0),
        ("llms.txt", int(ps["has_llms_txt"].sum()) if len(ps) else 0),
        ("llms-full.txt", int(ps["has_llms_full"].sum()) if len(ps) else 0),
        ("首页 AI 相关 meta / X-Robots-Tag（noai 等）", int(ps["ai_meta"].sum()) if len(ps) else 0),
        ("TDMRep（tdmrep.json）", int(ps["tdmrep"].sum()) if len(ps) else 0),
        ("用户协议中的禁 AI/数据挖掘条款", int(ps["tos_ai_clause"].sum()) if len(ps) else 0),
        ("付费/许可信号（RSL link、402、条款）", int(ps["paid_signal"].sum()) if len(ps) else 0),
    ]
    df = pd.DataFrame(rows, columns=["信号", "网站数"])
    df["占比(%)"] = (df["网站数"] / max(n, 1) * 100).round(1)
    df.attrs["n"] = n
    return df


def site_timeline(con, domain: str) -> pd.DataFrame:
    df = final_labels(con)
    d = df[df["domain"] == domain].copy()
    d["order"] = d["period"].map({p: i for i, p in enumerate(PERIOD_ORDER)})
    return d.sort_values("order").drop(columns="order")


def agreement(con) -> pd.DataFrame:
    """规则基线 vs Claude 的一致率（为 3.4 人工抽查做准备）。"""
    cls = pd.read_sql("SELECT domain, period, method, category FROM classifications", con)
    p = cls.pivot_table(index=["domain", "period"], columns="method", values="category", aggfunc="first")
    if "claude" not in p.columns or "rule" not in p.columns:
        return pd.DataFrame()
    p = p.dropna(subset=["claude", "rule"])
    return pd.crosstab(p["rule"], p["claude"], margins=True)


# ------------------------------------------------------------------ 实际访问测试

PROBE_CONCLUSIONS = {"ai_specific": "只拦截 AI 爬虫", "all_bots": "拦截所有爬虫（含冒充的搜索引擎）",
                     "no_block": "未拦截", "visitor_check": "普通访客也需验证（AI 爬虫同等待遇）", "baseline_blocked": "浏览器也打不开（无法判断）"}
PROBE_MATCH = {"enforced": "说到做到（robots 禁止且服务器拦截）", "declared_only": "只是声明（robots 禁止但服务器放行）",
               "undeclared": "没写出来的拦截（robots 允许但服务器拦截）", "open": "都允许",
               "same_as_visitor": "与普通访客相同（需验证）"}


def probe_stats(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    """实际访问测试：(1) 各结论的网站数；(2) AI 爬虫逐个身份的'声明 vs 实际'对照次数。"""
    rows = con.execute("SELECT p.domain, p.conclusion, p.detail FROM probe_summary p").fetchall()
    if not rows:
        return pd.DataFrame(), pd.DataFrame()
    c = pd.Series([PROBE_CONCLUSIONS.get(r["conclusion"], r["conclusion"]) for r in rows]).value_counts()
    concl = c.rename_axis("结论").to_frame("网站数")
    concl["占比(%)"] = (concl["网站数"] / concl["网站数"].sum() * 100).round(1)
    recs = []
    for r in rows:
        d = json.loads(r["detail"])
        for x in d["results"]:
            if x["group"] in ("ai_training", "ai_search") and x.get("match"):
                recs.append({"crawler": x["token"], "对照": PROBE_MATCH[x["match"]]})
    if not recs:
        return concl, pd.DataFrame()
    m = pd.crosstab(pd.DataFrame(recs)["crawler"], pd.DataFrame(recs)["对照"])
    m = m.reindex(columns=[v for v in PROBE_MATCH.values() if v in m.columns])
    return concl, m
