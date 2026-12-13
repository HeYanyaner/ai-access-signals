"""Streamlit 网页：中文网站 AI 爬虫信号分析。

运行：streamlit run app.py
"""
from __future__ import annotations

import difflib
import json

import altair as alt
import pandas as pd
import streamlit as st

from ai_signals import analysis, collect, llm, pipeline, storage
from ai_signals.classify_rules import UNAVAILABLE
from ai_signals.page_signals import tos_has_ai_clause
from ai_signals.taxonomy import CATEGORY_LABELS, SignalCategory

st.set_page_config(page_title="AI 爬虫信号分析", page_icon="🤖", layout="wide")

CAT_COLORS = {  # 分类色板：固定顺序（参考调色板 slot 1-5）
    CATEGORY_LABELS[SignalCategory.BLOCK_ALL]: "#257de0",
    CATEGORY_LABELS[SignalCategory.BLOCK_TRAINING]: "#f47230",
    CATEGORY_LABELS[SignalCategory.PAID]: "#00b894",
    CATEGORY_LABELS[SignalCategory.ALLOW_ALL]: "#f2a600",
    CATEGORY_LABELS[SignalCategory.NO_RULES]: "#ee7fac",
}
PURPOSE_ZH = {"training": "训练", "search": "AI搜索", "user_fetch": "用户实时抓取", "mixed": "混合"}


def label(cat: str | None) -> str:
    if not cat or cat == UNAVAILABLE:
        return "无数据"
    return CATEGORY_LABELS[SignalCategory(cat)]


def get_con():
    return storage.connect()


# ====================================================================== 单站查询

def page_lookup():
    st.subheader("输入任意网址，查看它向 AI 爬虫表达的信号")
    c1, c2, c3 = st.columns([3, 1, 1])
    url = c1.text_input("网址或域名", placeholder="例如 zhihu.com 或 https://www.people.com.cn/")
    with_wayback = c2.checkbox("同时获取 2022–2026 历史快照", value=True, help="通过 Wayback Machine CDX 接口，约需 15–40 秒")
    refetch = c3.checkbox("忽略缓存重新抓取", value=False)
    go = st.button("分析", type="primary")
    if go and url:
        domain = collect.normalize_domain(url)
        st.session_state["lookup_domain"] = domain
        with get_con() as con:
            have = con.execute("SELECT 1 FROM raw_files WHERE domain=? AND source='live' AND kind='robots'",
                               (domain,)).fetchone()
            have_wb = con.execute("SELECT 1 FROM raw_files WHERE domain=? AND source='wayback' AND kind='cdx'",
                                  (domain,)).fetchone()
            with st.status(f"正在分析 {domain} …", expanded=False) as s:
                if refetch or not have:
                    s.write("抓取当前 robots.txt / llms.txt / 首页 meta / 用户协议 …")
                    collect.collect_live(con, domain)
                if with_wayback and (refetch or not have_wb):
                    s.write("查询 Wayback Machine 历史快照 …")
                    try:
                        collect.collect_wayback(con, domain)
                    except Exception as e:
                        st.warning(f"Wayback 获取失败：{e}")
                con.commit()
                pipeline.analyze_site(con, domain)
                s.update(label="完成", state="complete")
    domain = st.session_state.get("lookup_domain")
    if domain:
        render_site(domain)


def render_site(domain: str):
    with get_con() as con:
        live = pipeline.build_live(con, domain)
        tl = analysis.site_timeline(con, domain)
        claude_rows = pd.read_sql("SELECT * FROM classifications WHERE domain=? AND method='claude'", con,
                                  params=(domain,))
    if not live:
        st.info("还没有该网站的数据。")
        return
    a, ps = live["analysis"], live["page_signals"]
    cur = tl[tl["period"] == "current"]
    rule_cur = None
    with get_con() as con:
        r = con.execute("SELECT * FROM classifications WHERE domain=? AND period='current' AND method='rule'",
                        (domain,)).fetchone()
        rule_cur = dict(r) if r else None
    cl_cur = claude_rows[claude_rows["period"] == "current"]

    st.markdown(f"### {domain}")
    m1, m2, m3 = st.columns(3)
    final = cl_cur.iloc[0] if len(cl_cur) else (pd.Series(rule_cur) if rule_cur else None)
    if final is not None:
        m1.metric("信号类别（当前）", label(final["category"]), help="有 Claude 结果时显示 Claude 的判断，否则为规则基线")
        m2.metric("意愿明确度 (0–5)", "—" if pd.isna(final["clarity"]) else int(final["clarity"]))
        m3.metric("判定方法", "Claude" if len(cl_cur) else "规则基线")
        st.caption(final["reason"])

    # ---- Claude
    if llm.available():
        if st.button("让 Claude 解读并分类（含不规范写法）"):
            with st.spinner("Claude 正在分析 …"), get_con() as con:
                try:
                    res = pipeline.claude_classify_site(con, domain)
                    st.session_state[f"claude_{domain}"] = res
                    st.rerun()
                except (llm.ClaudeUnavailable, RuntimeError) as e:
                    st.error(str(e))
    else:
        st.info("未检测到 Claude 凭证：当前显示规则基线结果。运行 `ant auth login` 或设置 ANTHROPIC_API_KEY 后可启用 Claude 分类。")
    res = st.session_state.get(f"claude_{domain}", {}).get("current")
    if res and res.get("interpretation"):
        with st.expander("Claude 对不规范写法的解读", expanded=True):
            it = res["interpretation"]
            st.write(it["summary"])
            if it["corrections"]:
                st.markdown("**拼写/非标准指令**：\n" + "\n".join(f"- {x}" for x in it["corrections"]))
            if it["comment_meanings"]:
                st.markdown("**注释与中文说明**：\n" + "\n".join(f"- {x}" for x in it["comment_meanings"]))
            st.dataframe(pd.DataFrame(it["agents"]), hide_index=True)

    # ---- 三个审查问题
    st.markdown("#### （1）是否有 robots.txt？禁止了哪些路径？")
    if a.has_robots:
        st.write(f"有。共 {a.n_lines} 行、{a.n_groups} 个 User-agent 组；"
                 f"`User-agent: *` {'**整站禁止**' if a.wildcard_blocks_all else '未整站禁止'}"
                 f"{'（白名单写法：只放行部分搜索引擎）' if a.whitelist_style else ''}。")
        if a.wildcard_disallowed_paths:
            st.write("对所有爬虫禁止的路径：", ", ".join(f"`{p}`" for p in a.wildcard_disallowed_paths[:40]),
                     "…" if len(a.wildcard_disallowed_paths) > 40 else "")
    else:
        st.write(f"没有可用的 robots.txt（{a.status_note}，HTTP {live['status']}）。")

    st.markdown("#### （2）是否点名禁止了 AI 爬虫？是否只禁训练、放行搜索？")
    if a.named_ai:
        rows = [{"爬虫": t, "原文写法": v["as_written"], "公司": v["company"], "用途": PURPOSE_ZH.get(v["purpose"], v["purpose"]),
                 "效果": "整站禁止" if v["blocked"] else ("部分路径禁止" if v["partial"] else "允许"),
                 "拼写近似": "是" if v["fuzzy"] else ""} for t, v in a.named_ai.items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.write("没有点名任何已知 AI 爬虫。")
    c1, c2, c3 = st.columns(3)
    c1.metric("被禁止的训练爬虫", f"{len(a.training_bots_blocked)} / {len(a.training_bots_blocked) + len(a.training_bots_allowed)}")
    c2.metric("被禁止的 AI 搜索/实时抓取爬虫", f"{len(a.ai_search_bots_blocked)} / {len(a.ai_search_bots_blocked) + len(a.ai_search_bots_allowed)}")
    c3.metric("只禁训练、放行搜索", "是" if a.blocks_training_allows_search else "否")
    st.caption("计数包含经由 `User-agent: *` 继承的效果；名单见 data/ai_crawlers.csv。")

    st.markdown("#### （3）是否使用了新型信号？")
    sig = [
        ("IETF AI 偏好字符串（Content-Usage）", a.content_usage),
        ("Cloudflare Content-Signal", a.content_signal + ([ps.http_content_usage] if ps.http_content_usage else [])),
        ("RSL 许可条款", a.rsl_license + ps.rsl_links),
        ("llms.txt", [ps.llms_txt_preview[:200]] if ps.has_llms_txt else []),
        ("网页 AI 相关 meta / X-Robots-Tag", ps.ai_meta + ([ps.x_robots_tag] if ps.x_robots_tag else [])),
        ("TDMRep", [json.dumps(ps.tdmrep, ensure_ascii=False)[:200]] if ps.tdmrep else []),
        ("付费抓取（HTTP 402 / crawler-price）", ps.pay_per_crawl),
        ("用户协议禁 AI 训练条款", [c for c in ps.tos_ai_clauses if c.startswith("[AI]")]),
    ]
    st.dataframe(pd.DataFrame([{"信号": n, "是否出现": "✅" if v else "—", "证据": " | ".join(map(str, v))[:300]}
                               for n, v in sig]), hide_index=True, width="stretch")
    if ps.homepage_skipped:
        st.caption("首页：" + ps.homepage_skipped)
    if ps.tos_url:
        st.caption(f"用户协议：{ps.tos_url}（HTTP {ps.tos_status}）")
    if a.needs_llm:
        st.warning("检测到不规范写法（拼写错误/注释/中文说明/非标准指令），建议用 Claude 解读："
                   + "; ".join((a.typo_directives + a.fuzzy_agents + a.unknown_directives + a.chinese_comments)[:6]))

    # ---- 时间线
    st.markdown("#### 2022–2026 变化时间线")
    render_timeline(domain, tl)
    with st.expander("当前 robots.txt 原文（含 SHA-256）"):
        st.caption(f"抓取时间 {live['ts']} UTC · sha256 {live['sha256'] or '—'}")
        st.code(live["text"] or "（无）", language="text")


def render_timeline(domain: str, tl: pd.DataFrame):
    if tl.empty:
        st.write("暂无时间线数据。")
        return
    t = tl.copy()
    t["时间点"] = t["period"].replace({"current": "当前"})
    chart = alt.Chart(t[t["category"] != UNAVAILABLE]).mark_circle(size=220).encode(
        x=alt.X("时间点:N", sort=list(t["时间点"])),
        y=alt.Y("label:N", title=None, sort=analysis.CAT_ORDER, scale=alt.Scale(domain=analysis.CAT_ORDER)),
        color=alt.Color("label:N", scale=alt.Scale(domain=list(CAT_COLORS), range=list(CAT_COLORS.values())), legend=None),
        tooltip=["时间点", "label", "method", "clarity", "reason"],
    ).properties(height=220)
    st.altair_chart(chart, width="stretch")
    st.dataframe(t[["时间点", "label", "method", "clarity", "reason"]].rename(
        columns={"label": "类别", "method": "方法", "clarity": "明确度", "reason": "理由"}), hide_index=True,
        width="stretch")


# ====================================================================== 时间线浏览

def page_timeline():
    with get_con() as con:
        sites = pd.read_sql("SELECT DISTINCT s.domain, s.name, s.category FROM sites s "
                            "JOIN robots_analysis r USING(domain) ORDER BY s.category, s.domain", con)
    if sites.empty:
        st.info("数据库里还没有已采集的网站。先运行 `python cli.py collect`。")
        return
    opts = [f"{r.name}（{r.domain}）· {r.category}" for r in sites.itertuples()]
    pick = st.selectbox("选择网站", opts)
    domain = sites.iloc[opts.index(pick)]["domain"]
    with get_con() as con:
        tl = analysis.site_timeline(con, domain)
        way = pipeline.build_wayback(con, domain)
        live = pipeline.build_live(con, domain)
    render_timeline(domain, tl)
    st.markdown("#### 逐年 robots.txt 变化（diff）")
    texts = [(str(y), s.get("text") or "") for y, s in way.items() if not s.get("missing")]
    if live:
        texts.append(("current", live["text"] or ""))
    for (p1, t1), (p2, t2) in zip(texts, texts[1:]):
        diff = list(difflib.unified_diff(t1.splitlines(), t2.splitlines(), p1, p2, lineterm="", n=0))
        with st.expander(f"{p1} → {p2}：{'无变化' if not diff else f'{len(diff)} 行差异'}"):
            st.code("\n".join(diff) or "（相同）", language="diff")


# ====================================================================== 整体统计

def page_stats():
    with get_con() as con:
        df = analysis.final_labels(con)
        if df.empty:
            st.info("还没有数据。先运行 `python cli.py collect`。")
            return
        cov = analysis.coverage(con)
        q1 = analysis.q1_when_ai_rules_rose(con)
        q2 = analysis.q2_most_active_industries(con)
        q3 = analysis.q3_new_signals(con)
        ag = analysis.agreement(con)
    core_only = st.toggle("只看 300 个核心样本", value=True)
    if core_only:
        df = df[df["core"] == 1]
    n_sites = df["domain"].nunique()
    st.caption(f"已采集 {n_sites} 个网站。类别优先使用 Claude 判断，没有时使用规则基线。'无数据'（抓取失败/无存档）不计入占比。")

    st.markdown("#### 各时间点五类信号占比")
    d = df[df["category"] != UNAVAILABLE].copy()
    d["时间点"] = d["period"].replace({"current": "当前"})
    order = [p if p != "current" else "当前" for p in analysis.PERIOD_ORDER]
    bar = alt.Chart(d).mark_bar(cornerRadiusEnd=4, stroke="white", strokeWidth=2).encode(
        x=alt.X("时间点:N", sort=order),
        y=alt.Y("count():Q", stack="normalize", title="占比", axis=alt.Axis(format="%")),
        color=alt.Color("label:N", title="类别", scale=alt.Scale(domain=list(CAT_COLORS), range=list(CAT_COLORS.values())),
                        sort=analysis.CAT_ORDER),
        order=alt.Order("label:N"),
        tooltip=["时间点", "label", alt.Tooltip("count():Q", title="网站数")],
    ).properties(height=320)
    st.altair_chart(bar, width="stretch")
    st.dataframe(analysis.category_share(df), width="stretch")
    with st.expander("数据覆盖（每个时间点的有效样本）"):
        st.dataframe(cov, width="stretch")

    st.markdown("#### 不同行业的差异（当前）")
    st.dataframe(analysis.industry_share(df), width="stretch")

    st.markdown("---\n### 三个核心问题")
    st.markdown("**问题一：中文网站针对 AI 爬虫的规则是什么时候开始增加的？**")
    by = q1["by_period"]
    if not by.empty:
        long = by.reset_index().melt(id_vars="period", value_vars=["点名AI爬虫", "点名并禁止AI爬虫", "只禁训练放行搜索"],
                                     var_name="指标", value_name="占比")
        long["时间点"] = long["period"].replace({"current": "当前"})
        line = alt.Chart(long).mark_line(point=alt.OverlayMarkDef(size=80), strokeWidth=2).encode(
            x=alt.X("时间点:N", sort=order), y=alt.Y("占比:Q", title="有 robots 的网站中 %"),
            color=alt.Color("指标:N", scale=alt.Scale(range=["#257de0", "#f47230", "#00b894"])),
            tooltip=["时间点", "指标", "占比"]).properties(height=280)
        st.altair_chart(line, width="stretch")
        st.dataframe(by, width="stretch")
        c1, c2 = st.columns(2)
        c1.markdown("首次点名 AI 爬虫的年份（网站数）")
        c1.dataframe(q1["first_year"].rename("网站数"), width="stretch")
        c2.markdown("被点名禁止最多的 AI 爬虫")
        c2.dataframe(q1["top_bots"].head(15), width="stretch")

    st.markdown("**问题二：哪些行业最积极？**（点名禁止 AI 爬虫的网站占比 %）")
    st.dataframe(q2, width="stretch")

    st.markdown(f"**问题三：新型信号在中文网站里出现了吗？**（当前，n={q3.attrs.get('n')}）")
    st.dataframe(q3, hide_index=True, width="stretch")

    if not ag.empty:
        st.markdown("#### 规则基线 vs Claude 的一致性（为人工抽查 3.4 做准备）")
        st.dataframe(ag, width="stretch")
    st.download_button("下载全部分类结果 CSV", df.to_csv(index=False).encode("utf-8-sig"), "classifications.csv")


# ====================================================================== 主体

st.title("中文网站 AI 爬虫信号分析")
st.caption("robots.txt · AI 爬虫点名 · IETF AI 偏好 / RSL / llms.txt / meta / 用户协议 · Wayback 2022–2026")
tab1, tab2, tab3 = st.tabs(["① 单站查询", "② 网站时间线", "③ 整体统计"])
with tab1:
    page_lookup()
with tab2:
    page_timeline()
with tab3:
    page_stats()
