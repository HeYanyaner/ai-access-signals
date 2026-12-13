"""页面与接口。"""
from __future__ import annotations

import difflib
import ipaddress
import json
import math
import re
import socket

import pandas as pd
from flask import (Blueprint, Response, abort, g, jsonify, redirect, render_template, request, url_for)

from ai_signals import analysis, collect, crawlers, legal, llm, pipeline, probe, storage
from ai_signals.classify_rules import UNAVAILABLE
from ai_signals.page_signals import tos_has_ai_clause
from ai_signals.taxonomy import CATEGORY_LABELS, SignalCategory

from . import i18n, jobs

bp = Blueprint("web", __name__)

CATEGORIES = [c.value for c in SignalCategory]
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


# ====================================================================== 工具函数

def L() -> str:
    return g.lang


def cat_label(cat: str | None) -> str:
    if not cat or cat == UNAVAILABLE:
        return i18n.tr("无数据", L())
    return i18n.tr(CATEGORY_LABELS[SignalCategory(cat)], L())


def reason_of(row) -> str:
    if row is None:
        return ""
    en = row.get("reason_en") if hasattr(row, "get") else None
    if L() == "en" and isinstance(en, str) and en:
        return en
    return row.get("reason") or ""


def _fmt(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:.1f}"
    return i18n.tr(v, L()) if isinstance(v, str) else v


def df_table(df: pd.DataFrame | pd.Series, index=True) -> dict:
    """把 pandas 表转成模板可渲染的结构，并翻译表头与标签。"""
    if isinstance(df, pd.Series):
        df = df.to_frame()
    if df is None or df.empty:
        return {"columns": [], "rows": []}
    cols = [i18n.tr(str(c), L()) for c in df.columns]
    rows = []
    for idx, r in df.iterrows():
        cells = [_fmt(v) for v in r.tolist()]
        if index:
            label = idx if not isinstance(idx, tuple) else " / ".join(map(str, idx))
            label = i18n.period_label(str(label), L()) if str(label) in ("current",) else _fmt(label)
            cells = [label] + cells
        rows.append(cells)
    if index:
        name = df.index.name or ""
        cols = [i18n.index_name(name, L()) if name else ""] + cols
    return {"columns": cols, "rows": rows}


def is_public_host(host: str) -> bool:
    """防止 SSRF：拒绝 IP 字面量、localhost、内网/保留地址。"""
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost", ".lan")):
        return False
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return True  # 解析失败交给抓取阶段报错（会记录为无法访问）
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def site_name(con, domain: str) -> tuple[str, str | None]:
    r = con.execute("SELECT name, category FROM sites WHERE domain=?", (domain,)).fetchone()
    return (r["name"], r["category"]) if r else (domain, None)


# ====================================================================== 首页 / 查询

@bp.get("/")
def index():
    error = request.args.get("error")
    with storage.connect() as con:
        n_sites = con.execute("SELECT COUNT(DISTINCT domain) FROM robots_analysis").fetchone()[0]
        n_core = con.execute("SELECT COUNT(*) FROM sites WHERE core=1").fetchone()[0]
        cur = con.execute("SELECT COUNT(*) n, SUM(n_ai_named_blocked>0) b "
                          "FROM robots_analysis WHERE period='current' AND has_robots=1").fetchone()
        new_signals = con.execute(
            "SELECT COUNT(*) FROM (SELECT domain FROM robots_analysis WHERE period='current' AND "
            "(has_content_usage OR has_content_signal OR has_rsl) UNION SELECT domain FROM page_signals "
            "WHERE has_llms_txt OR ai_meta OR tdmrep OR paid_signal)").fetchone()[0]
        recent = con.execute(
            "SELECT r.domain, MAX(r.fetched_at) t, s.name FROM raw_files r LEFT JOIN sites s USING(domain) "
            "WHERE r.source='live' AND r.kind='robots' GROUP BY r.domain ORDER BY t DESC LIMIT 10").fetchall()
        recent_rows = []
        for r in recent:
            c = _final_current(con, r["domain"])
            recent_rows.append({"domain": r["domain"], "name": r["name"] or r["domain"],
                                "category": c["category"] if c else None})
    pct = (cur["b"] or 0) / cur["n"] * 100 if cur and cur["n"] else 0
    stats = {"n_sites": n_sites, "n_core": n_core, "pct_ai": f"{pct:.1f}%", "new_signals": new_signals}
    return render_template("index.html", stats=stats, recent=recent_rows, error=error, cat_label=cat_label)


@bp.post("/lookup")
def lookup():
    q = (request.form.get("q") or "").strip()
    domain = collect.normalize_domain(q) if q else ""
    if not DOMAIN_RE.match(domain):
        return redirect(url_for("web.index", error="err_invalid_domain"))
    if not is_public_host(domain):
        return redirect(url_for("web.index", error="err_private_host"))
    wayback = request.form.get("wayback") == "1"
    refresh = request.form.get("refresh") == "1"
    do_probe = request.form.get("probe") == "1"
    with storage.connect() as con:
        have = con.execute("SELECT 1 FROM robots_analysis WHERE domain=? AND period='current'", (domain,)).fetchone()
        have_wb = con.execute("SELECT 1 FROM raw_files WHERE domain=? AND source='wayback' AND kind='cdx'",
                              (domain,)).fetchone()
    if have and not refresh and not do_probe and (have_wb or not wayback):
        return redirect(url_for("web.site", domain=domain))
    job = jobs.lookup_job(domain, wayback=wayback, refresh=refresh, probe=do_probe)
    return redirect(url_for("web.job_page", job_id=job.id))


@bp.get("/jobs/<job_id>")
def job_page(job_id):
    job = jobs.get(job_id)
    if not job:
        abort(404)
    return render_template("job.html", job=job)


@bp.get("/api/jobs/<job_id>")
def job_api(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "not found"}), 404
    d = job.to_dict()
    d["steps"] = [{**s, "label": i18n.t(s["key"], L())} for s in d["steps"]]
    d["redirect"] = job.redirect or url_for("web.site", domain=job.domain)
    return jsonify(d)


# ====================================================================== 网站详情

def _final_current(con, domain):
    rows = con.execute("SELECT * FROM classifications WHERE domain=? AND period='current' "
                       "ORDER BY method='claude' DESC", (domain,)).fetchall()
    return dict(rows[0]) if rows else None


def _signals(a, ps) -> list[dict]:
    rows = [
        ("sig_ietf", a.content_usage),
        ("sig_cf", a.content_signal + ([ps.http_content_usage] if ps.http_content_usage else [])),
        ("sig_rsl", a.rsl_license + ps.rsl_links),
        ("sig_llms", [ps.llms_txt_preview[:200]] if ps.has_llms_txt else []),
        ("sig_meta", ps.ai_meta + ([ps.x_robots_tag] if ps.x_robots_tag else [])),
        ("sig_tdm", [json.dumps(ps.tdmrep, ensure_ascii=False)[:200]] if ps.tdmrep else []),
        ("sig_paid", ps.pay_per_crawl),
        ("sig_tos", [c[5:] for c in ps.tos_ai_clauses if c.startswith("[AI]")]),
    ]
    return [{"key": k, "present": bool(v), "evidence": " | ".join(map(str, v))[:400]} for k, v in rows]


@bp.get("/site/<domain>")
def site(domain):
    domain = collect.normalize_domain(domain)
    with storage.connect() as con:
        live = pipeline.build_live(con, domain)
        if not live:
            return render_template("site.html", domain=domain, live=None, name=domain), 404
        name, industry = site_name(con, domain)
        way = pipeline.build_wayback(con, domain)
        tl = analysis.site_timeline(con, domain)
        final = _final_current(con, domain)
        claude_rows = {r["period"]: dict(r) for r in con.execute(
            "SELECT * FROM classifications WHERE domain=? AND method='claude'", (domain,))}
        a, ps = live["analysis"], live["page_signals"]
        pr = probe.analyze(con, domain, a)

    named = [{"token": t, "as_written": v["as_written"], "company": v["company"],
              "purpose": i18n.purpose_label(v["purpose"], L()),
              "effect": "eff_blocked" if v["blocked"] else ("eff_partial" if v["partial"] else "eff_allowed"),
              "fuzzy": v["fuzzy"]} for t, v in a.named_ai.items()]

    interp = None
    cc = claude_rows.get("current")
    if cc and cc.get("interpretation"):
        interp = json.loads(cc["interpretation"])

    # 时间线
    timeline = []
    for r in tl.to_dict("records"):
        timeline.append({"period": r["period"], "period_label": i18n.period_label(r["period"], L()),
                         "category": r["category"], "label": cat_label(r["category"]),
                         "method": r["method"], "clarity": _fmt(r["clarity"]), "reason": reason_of(r)})
    chart = {"labels": [x["period_label"] for x in timeline],
             "categories": [cat_label(c) for c in CATEGORIES],
             "points": [{"x": x["period_label"], "y": x["label"], "cat": x["category"]}
                        for x in timeline if x["category"] != UNAVAILABLE]}

    # 逐年 diff
    texts = [(str(y), s.get("text") or "") for y, s in way.items() if not s.get("missing")]
    texts.append(("current", live["text"] or ""))
    diffs = []
    for (p1, t1), (p2, t2) in zip(texts, texts[1:]):
        d = list(difflib.unified_diff(t1.splitlines(), t2.splitlines(), i18n.period_label(p1, L()),
                                      i18n.period_label(p2, L()), lineterm="", n=0))
        diffs.append({"from": i18n.period_label(p1, L()), "to": i18n.period_label(p2, L()),
                      "n": len(d), "text": "\n".join(d)})

    nonstandard = (a.typo_directives + a.fuzzy_agents + a.unknown_directives + a.chinese_comments)[:6]
    return render_template(
        "site.html", domain=domain, name=name, industry=industry, live=live, a=a, ps=ps, final=final,
        final_label=cat_label(final["category"]) if final else "—",
        final_reason=reason_of(final), named=named, signals=_signals(a, ps), interp=interp,
        timeline=timeline, chart=chart, diffs=diffs, nonstandard=nonstandard,
        claude_ok=llm.available(), tos_ai=tos_has_ai_clause(ps), probe=pr,
        n_train=(len(a.training_bots_blocked), len(a.training_bots_blocked) + len(a.training_bots_allowed)),
        n_search=(len(a.ai_search_bots_blocked), len(a.ai_search_bots_blocked) + len(a.ai_search_bots_allowed)),
    )


@bp.post("/site/<domain>/claude")
def site_claude(domain):
    domain = collect.normalize_domain(domain)
    try:
        job = jobs.claude_job(domain)
    except llm.ClaudeUnavailable:
        return redirect(url_for("web.site", domain=domain))
    return redirect(url_for("web.job_page", job_id=job.id))


def _rubric_rows(lang: str) -> list[dict]:
    return [{"key": r.key, "score": r.score, "label": r.en if lang == "en" else r.zh,
             "why": r.why_en if lang == "en" else r.why_zh,
             "factors": [getattr(r, k) for k, _, _ in legal.FACTORS]} for r in legal.RUBRIC]


def _factor_names(lang: str) -> list[str]:
    return [en if lang == "en" else zh for _, zh, en in legal.FACTORS]


@bp.get("/site/<domain>/legal")
def site_legal(domain):
    domain = collect.normalize_domain(domain)
    with storage.connect() as con:
        periods = pipeline.available_periods(con, domain)
        if not periods:
            abort(404)
        period = request.args.get("period") or ("current" if "current" in periods else periods[-1])
        if period not in periods:
            abort(404)
        name, industry = site_name(con, domain)
        ev = pipeline.legal_evidence(con, domain, period)
        view = pipeline.get_legal_view(con, domain, period, L())
        other = None if view else pipeline.get_legal_view(con, domain, period, "zh" if L() == "en" else "en")
    signals = []
    if ev:
        for x in ev["signals"]:
            r = legal.BY_KEY[x["key"]]
            signals.append({"score": x["score"], "label": r.en if L() == "en" else r.zh, "evidence": x["evidence"],
                            "factors": [getattr(r, k) for k, _, _ in legal.FACTORS]})
    return render_template(
        "legal.html", domain=domain, name=name, industry=industry, period=period,
        periods=[{"key": p, "label": i18n.period_label(p, L())} for p in periods],
        ev=ev, signals=signals, view=view, other=other, factor_names=_factor_names(L()),
        article=legal.ARTICLE_13_EN if L() == "en" else legal.ARTICLE_13_ZH, claude_ok=llm.available(),
        cat=cat_label(ev["category_rule_baseline"]) if ev else "—", cat_key=ev["category_rule_baseline"] if ev else None)


@bp.post("/site/<domain>/legal")
def site_legal_run(domain):
    domain = collect.normalize_domain(domain)
    period = request.form.get("period") or "current"
    if period != "current" and not (period.isdigit() and len(period) == 4):
        abort(400)
    back = url_for("web.site_legal", domain=domain, period=period)
    try:
        job = jobs.legal_job(domain, period, L(), redirect=back)
    except llm.ClaudeUnavailable:
        return redirect(back)
    return redirect(url_for("web.job_page", job_id=job.id))


@bp.post("/site/<domain>/probe")
def site_probe(domain):
    domain = collect.normalize_domain(domain)
    if not DOMAIN_RE.match(domain) or not is_public_host(domain):
        abort(400)
    job = jobs.probe_job(domain)
    return redirect(url_for("web.job_page", job_id=job.id))


@bp.get("/site/<domain>/robots.txt")
def site_raw_robots(domain):
    with storage.connect() as con:
        live = pipeline.build_live(con, collect.normalize_domain(domain))
    if not live or live["text"] is None:
        abort(404)
    return Response(live["text"], mimetype="text/plain; charset=utf-8")


# ====================================================================== 网站列表

@bp.post("/site/<domain>/delete")
def site_delete(domain):
    domain = collect.normalize_domain(domain)
    if not DOMAIN_RE.match(domain):
        abort(400)
    with storage.connect() as con:
        storage.delete_site(con, domain)
    return redirect(url_for("web.sites", deleted=domain))


@bp.get("/sites")
def sites():
    industry = request.args.get("industry") or ""
    deleted = request.args.get("deleted") or ""
    with storage.connect() as con:
        df = analysis.final_labels(con)
        industries = [r[0] for r in con.execute("SELECT DISTINCT category FROM sites ORDER BY category")]
    rows = []
    if not df.empty:
        if industry:
            df = df[df["industry"] == industry]
        for domain, g_ in df.groupby("domain", sort=False):
            byp = {r["period"]: r["category"] for r in g_.to_dict("records")}
            first = g_.iloc[0]
            rows.append({"domain": domain, "name": first["name"] if isinstance(first["name"], str) else domain,
                         "industry": first["industry"],
                         "cells": [{"cat": byp.get(p), "label": cat_label(byp.get(p)) if p in byp else ""}
                                   for p in analysis.PERIOD_ORDER]})
        rows.sort(key=lambda r: (str(r["industry"]), r["domain"]))
    periods = [i18n.period_label(p, L()) for p in analysis.PERIOD_ORDER]
    return render_template("sites.html", rows=rows, periods=periods, industries=industries, industry=industry,
                           deleted=deleted)


# ====================================================================== 统计

@bp.get("/stats")
def stats():
    include_all = request.args.get("all") == "1"
    with storage.connect() as con:
        df = analysis.final_labels(con)
        if df.empty:
            return render_template("stats.html", empty=True)
        cov = analysis.coverage(con)
        q1 = analysis.q1_when_ai_rules_rose(con)
        q2 = analysis.q2_most_active_industries(con)
        q3 = analysis.q3_new_signals(con)
        ag = analysis.agreement(con)
        probe_concl, probe_match = analysis.probe_stats(con)
    if not include_all:
        df = df[df["core"] == 1]
    share = analysis.category_share(df)
    labels_zh = [CATEGORY_LABELS[SignalCategory(c)] for c in CATEGORIES]
    bar = {"labels": [i18n.period_label(p, L()) for p in share.index],
           "series": [{"cat": c, "label": i18n.tr(lz, L()),
                       "data": [float(share.loc[p, lz]) if lz in share.columns else 0.0 for p in share.index]}
                      for c, lz in zip(CATEGORIES, labels_zh)]}
    by = q1["by_period"]
    line = {"labels": [i18n.period_label(p, L()) for p in by.index],
            "series": [{"label": i18n.tr(c, L()), "data": [float(v) for v in by[c].tolist()]}
                       for c in ["点名AI爬虫", "点名并禁止AI爬虫", "只禁训练放行搜索"]] if not by.empty else []}
    return render_template(
        "stats.html", empty=False, include_all=include_all, n_sites=df["domain"].nunique(),
        bar=bar, line=line, share=df_table(share), cov=df_table(cov), industry=df_table(analysis.industry_share(df)),
        q1=df_table(by), first_year=df_table(q1["first_year"].rename("网站数")),
        top_bots=df_table(q1["top_bots"].head(15) if len(q1["top_bots"]) else pd.DataFrame()),
        q2=df_table(q2), q3=df_table(q3, index=False), q3_n=q3.attrs.get("n"), agreement=df_table(ag),
        clarity=df_table(analysis.clarity_distribution(df)),
        probe_concl=df_table(probe_concl), probe_match=df_table(probe_match))


@bp.get("/stats.csv")
def stats_csv():
    with storage.connect() as con:
        df = analysis.final_labels(con)
    return Response(df.to_csv(index=False).encode("utf-8-sig"), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=classifications.csv"})


# ====================================================================== 方法

@bp.get("/method")
def method():
    cats = [{"key": c, "label": cat_label(c),
             "desc": i18n.CATEGORY_DESC[c][1 if L() == "en" else 0]} for c in CATEGORIES]
    cl = [{"token": c.token, "company": c.company, "kind": c.kind,
           "purpose": i18n.purpose_label(c.purpose, L()) if c.kind == "ai" else i18n.t("kind_search", L()),
           "notes": (c.notes_en or c.notes) if L() == "en" else c.notes} for c in crawlers.load_crawlers()]
    argument = [{"title": p["en_t"] if L() == "en" else p["zh_t"], "body": p["en"] if L() == "en" else p["zh"]}
                for p in legal.ARGUMENT]
    return render_template("method.html", cats=cats, crawlers=cl, rubric=_rubric_rows(L()),
                           factor_names=_factor_names(L()), argument=argument,
                           article=legal.ARTICLE_13_EN if L() == "en" else legal.ARTICLE_13_ZH)
