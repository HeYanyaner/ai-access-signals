"""4.3 意愿明确度评分表 + 5.2 法律视角（Claude 用假对象替代，不访问网络）。"""
import re
import time

from ai_signals import legal
from ai_signals.classify_rules import classify_rule
from ai_signals.page_signals import PageSignals
from ai_signals.robots_parser import analyze_robots

from test_web import client  # noqa: F401  复用临时库 fixture


def score(text, ps=None, status=200):
    return legal.clarity(analyze_robots(text, status), ps)


def test_rubric_ordering():
    named_training = score("User-agent: GPTBot\nDisallow: /\n")
    named_ai = score("User-agent: PerplexityBot\nDisallow: /\n")
    generic = score("User-agent: *\nDisallow: /\n")
    paths = score("User-agent: *\nDisallow: /admin\n")
    none = score("User-agent: *\nDisallow:\n")
    assert (named_training, named_ai, generic, paths, none) == (5, 4, 3, 1, 0)
    assert score("User-agent: *\nDisallow:\nContent-Usage: train-ai=n\n") == 5
    tos = PageSignals(tos_ai_clauses=["[AI] 禁止将本站内容用于人工智能训练"])
    assert score("User-agent: *\nDisallow:\n", tos) == 2
    meta = PageSignals(ai_meta=['<meta name="robots" content="noai">'])
    assert score("User-agent: *\nDisallow:\n", meta) == 3


def test_site_score_is_max_and_inventory_lists_all():
    a = analyze_robots("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /\n")
    inv = legal.inventory(a)
    assert [x["key"] for x in inv] == ["named_training_block", "generic_block_all"]
    assert "GPTBot" in inv[0]["evidence"]
    assert classify_rule(a)["clarity"] == 5


def test_every_rubric_entry_is_complete():
    assert [s.score for s in legal.RUBRIC] == sorted((s.score for s in legal.RUBRIC), reverse=True)
    for s in legal.RUBRIC:
        assert s.zh and s.en and s.why_zh and s.why_en
        assert all(getattr(s, k) in (legal.Y, legal.P, legal.N) for k, _, _ in legal.FACTORS)
    assert len(legal.ARGUMENT) >= 4 and all(p["zh"] and p["en"] for p in legal.ARGUMENT)


def test_legal_page_and_method(client):  # noqa: F811
    zh = client.get("/site/people.com.cn/legal?lang=zh").get_data(as_text=True)
    assert "第十三条" in zh and "点名整站禁止 AI 训练爬虫" in zh and "score-big\">5<" in zh
    en = client.get("/site/people.com.cn/legal?lang=en&period=2023").get_data(as_text=True)
    assert "Article 13" in en and "No refusal signal in this period" in en
    assert client.get("/site/people.com.cn/legal?period=2019").status_code == 404
    m = client.get("/method?lang=en").get_data(as_text=True)
    assert "Clarity of intent and Article 13" in m and "Why higher clarity should mean recognition" in m
    s = client.get("/stats?lang=en").get_data(as_text=True)
    assert "Clarity-of-intent distribution" in s and "Mean score" in s
    site = client.get("/site/people.com.cn?lang=zh").get_data(as_text=True)
    assert "/site/people.com.cn/legal" in site


def test_legal_view_job(client, monkeypatch):  # noqa: F811
    from ai_signals import llm
    seen = {}

    def fake_legal_view(con, evidence, lang="zh"):
        seen["evidence"], seen["lang"] = evidence, lang
        return llm.LegalView(
            evidentiary_strength="strong", clarity_score=5, headline="点名禁止训练爬虫，证明力强。",
            analysis="第一段。\n\n第二段。",
            factors=[llm.LegalFactor(factor="specificity", assessment="supports", explanation="点名 GPTBot")],
            counterarguments=["robots 协议没有技术强制力"], evidence_to_preserve=["Wayback 快照与哈希"],
            caveats="研究性分析。"), "k"

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "legal_view", fake_legal_view)
    r = client.post("/site/people.com.cn/legal?lang=zh", data={"period": "current"})
    job_id = re.search(r"/jobs/(\w+)", r.headers["Location"]).group(1)
    for _ in range(50):
        d = client.get(f"/api/jobs/{job_id}").get_json()
        if d["status"] != "running":
            break
        time.sleep(0.1)
    assert d["status"] == "done", d
    assert d["redirect"].endswith("/site/people.com.cn/legal?period=current")
    ev = seen["evidence"]
    assert ev["clarity_score"] == 5 and ev["snapshot"]["sha256"] and ev["signals"][0]["key"] == "named_training_block"
    html = client.get(d["redirect"] + "&lang=zh").get_data(as_text=True)
    assert "证明力强" in html and "第二段。" in html and "支持" in html
    # 英文模式下只有中文版时，提示并显示中文版
    en = client.get(d["redirect"] + "&lang=en").get_data(as_text=True)
    assert "Only a Chinese version exists so far" in en
    assert client.post("/site/people.com.cn/legal", data={"period": "../x"}).status_code == 400


# ------------------------------------------------------------------ 实际访问测试（伪造原始响应，不访问网络）

def _save_probe(con, domain, ts, statuses):
    from ai_signals import storage
    page = b"<html><head><title>Home</title></head><body>" + b"x" * 50_000 + b"</body></html>"
    for key, st in statuses.items():
        body = page if st == 200 else (b"<title>Browser</title>" + b"y" * 3000 if st == "small" else b"Forbidden")
        storage.save_raw(con, domain=domain, source="probe", kind=f"probe_{key}", url=f"https://{domain}/",
                         snapshot_ts=ts, http_status=200 if st in (200, "small") else st, content=body)


def test_probe_verdicts(client):  # noqa: F811
    from ai_signals import probe, storage, pipeline
    ok = {p.key: 200 for p in probe.PROFILES}
    with storage.connect() as con:
        a = pipeline.build_live(con, "people.com.cn")["analysis"]   # robots 禁止 GPTBot、CCBot
        _save_probe(con, "people.com.cn", "20261212000001", {**ok, "gptbot": 403, "claudebot": "small"})
        r = probe.analyze(con, "people.com.cn", a)
        assert r["conclusion"] == "ai_specific" and r["ai_refused"] == ["GPTBot", "ClaudeBot"]
        m = {x["key"]: x["match"] for x in r["results"]}
        assert m["gptbot"] == "enforced" and m["claudebot"] == "undeclared" and m["ccbot"] == "declared_only"
        assert r["undeclared"] == ["ClaudeBot"]
        _save_probe(con, "people.com.cn", "20261212000002", {**ok, "gptbot": 403, "googlebot": 403})
        r = probe.analyze(con, "people.com.cn", a)
        assert r["conclusion"] == "all_bots"
        assert {x["key"]: x["match"] for x in r["results"]}["googlebot"] == "unverified_bot"
        _save_probe(con, "people.com.cn", "20261212000003", {p.key: 403 for p in probe.PROFILES})
        assert probe.analyze(con, "people.com.cn", a)["conclusion"] == "baseline_blocked"
        _save_probe(con, "people.com.cn", "20261212000004", {**ok, "claudebot": 403})
        pipeline.analyze_site(con, "people.com.cn")
    zh = client.get("/site/people.com.cn?lang=zh").get_data(as_text=True)
    assert "服务器只拦截 AI 爬虫" in zh and "没写出来的拦截" in zh
    leg = client.get("/site/people.com.cn/legal?lang=en").get_data(as_text=True)
    assert "Server actually refuses AI crawlers" in leg
    st = client.get("/stats?lang=en").get_data(as_text=True)
    assert "Blocks only AI crawlers" in st and "Undeclared block" in st


def test_probe_mobile_and_visitor_cases(client):  # noqa: F811
    from ai_signals import probe, storage, pipeline
    ok = {p.key: 200 for p in probe.PROFILES}
    with storage.connect() as con:
        a = pipeline.build_live(con, "people.com.cn")["analysis"]
        # Bytespider 是手机 UA：被跳转到小得多的手机版，但手机浏览器也一样 → 不算拦截
        _save_probe(con, "people.com.cn", "20261212000005", {**ok, "bytespider": "small", "browser_mobile": "small"})
        r = probe.analyze(con, "people.com.cn", a)
        assert r["conclusion"] == "no_block", r["ai_refused"]
        # 普通浏览器也要验证、搜索引擎放行：AI 与普通访客同等待遇
        _save_probe(con, "people.com.cn", "20261212000006",
                    {**ok, "browser": 403, "browser_mobile": 403, "gptbot": 403, "bytespider": 403})
        r = probe.analyze(con, "people.com.cn", a)
        assert r["conclusion"] == "visitor_check" and r["ai_refused"] == []
        assert {x["key"]: x["match"] for x in r["results"]}["gptbot"] == "same_as_visitor"
