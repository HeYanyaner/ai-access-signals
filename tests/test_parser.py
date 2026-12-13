from datetime import date

from ai_signals.classify_rules import classify_rule
from ai_signals.collect import looks_like_robots, pick_yearly
from ai_signals.crawlers import match_user_agent
from ai_signals.page_signals import PageSignals, parse_homepage, scan_tos, tos_has_ai_clause
from ai_signals.robots_parser import analyze_robots, is_allowed


def cat(text, status=200, ps=None):
    return classify_rule(analyze_robots(text, status), ps, status)["category"]


def test_no_robots():
    assert cat(None, 404) == "no_rules"
    assert cat("<!DOCTYPE html><html>not found</html>") == "unavailable"  # 反爬页/软404：保守处理


def test_fetch_failure_is_not_no_rules():
    assert cat(None, 403) == "unavailable"
    assert cat(None, None) == "unavailable"


def test_allow_all_and_paths():
    a = analyze_robots("User-agent: *\nDisallow: /admin\nDisallow: /search\n")
    assert a.wildcard_disallowed_paths == ["/admin", "/search"]
    assert not a.wildcard_blocks_all
    assert classify_rule(a)["category"] == "allow_all"


def test_block_all_wildcard():
    assert cat("User-agent: *\nDisallow: /\n") == "block_all"


def test_whitelist_style():
    a = analyze_robots("User-agent: Baiduspider\nAllow: /\n\nUser-agent: *\nDisallow: /\n")
    assert a.wildcard_blocks_all and a.whitelist_style
    assert "Baiduspider" not in a.search_engines_blocked
    assert "GPTBot" in a.training_bots_blocked
    assert classify_rule(a)["category"] == "block_all"


def test_block_training_only():
    txt = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: CCBot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin\n"
    a = analyze_robots(txt)
    assert set(a.ai_named_blocked) == {"GPTBot", "CCBot"}
    assert a.blocks_training_allows_search
    assert "OAI-SearchBot" in a.ai_search_bots_allowed
    assert classify_rule(a)["category"] == "block_training"


def test_block_training_and_ai_search():
    txt = "User-agent: GPTBot\nUser-agent: OAI-SearchBot\nUser-agent: PerplexityBot\nDisallow: /\n"
    assert cat(txt) == "block_all"


def test_ietf_content_usage():
    a = analyze_robots("User-agent: *\nAllow: /\nContent-Usage: train-ai=n, search=y\n")
    assert a.content_usage
    assert classify_rule(a)["category"] == "block_training"


def test_rsl_license_is_paid():
    assert cat("License: https://example.com/license.xml\nUser-agent: *\nAllow: /\n") == "paid"


def test_typos_and_fuzzy_agents_flagged():
    txt = "Useragent: GPT-Bot\nDissallow: /\n# 禁止AI大模型训练抓取本站内容\n"
    a = analyze_robots(txt)
    assert a.typo_directives and a.fuzzy_agents and a.chinese_comments
    assert a.needs_llm
    assert "GPTBot" in a.ai_named_blocked  # 按意图理解


def test_longest_match_and_allow_tie():
    rules = [("disallow", "/"), ("allow", "/public/")]
    assert is_allowed(rules, "/public/a.html")
    assert not is_allowed(rules, "/private")
    assert is_allowed([("disallow", "/a"), ("allow", "/a")], "/a")
    assert not is_allowed([("disallow", "/*.php$")], "/x/y.php")
    assert is_allowed([("disallow", "/*.php$")], "/x/y.php?q=1")


def test_match_user_agent():
    assert match_user_agent("gptbot")[0].token == "GPTBot"
    c, fuzzy = match_user_agent("ClaudBot")
    assert c.token == "ClaudeBot" and fuzzy
    assert match_user_agent("SomeRandomBot")[0] is None


def test_meta_and_tos():
    ps = PageSignals()
    html = ('<html><head><meta name="robots" content="index, noai, noimageai">'
            '<meta name="tdm-reservation" content="1"></head><body>'
            '<a href="/agreement">用户协议</a></body></html>').encode()
    tos = parse_homepage(html, "https://example.cn/", ps)
    assert tos == "https://example.cn/agreement"
    assert ps.any_ai_meta and len(ps.ai_meta) == 2
    scan_tos("<p>未经本站书面许可，任何人不得将本站内容用于人工智能模型训练。</p>".encode(), ps)
    assert tos_has_ai_clause(ps)


def test_pick_yearly_prefers_200_near_midyear():
    rows = [
        {"timestamp": "20230101000000", "statuscode": "200", "mimetype": "text/plain", "digest": "A", "original": "x"},
        {"timestamp": "20230705000000", "statuscode": "403", "mimetype": "text/html", "digest": "B", "original": "x"},
        {"timestamp": "20230801000000", "statuscode": "200", "mimetype": "text/plain", "digest": "C", "original": "x"},
        {"timestamp": "20240301000000", "statuscode": "404", "mimetype": "text/html", "digest": "D", "original": "x"},
    ]
    p = pick_yearly(rows, years=[2022, 2023, 2024], today=date(2026, 12, 1))
    assert p[2022] is None
    assert p[2023]["timestamp"] == "20230801000000"
    assert p[2024]["statuscode"] == "404"


def test_looks_like_robots():
    assert looks_like_robots("User-agent: *\nDisallow:")
    assert looks_like_robots("")
    assert not looks_like_robots('{"error": 1}')
    assert not looks_like_robots("<!doctype html><title>安全验证</title>")


def test_json_error_body_is_not_llms_or_tdmrep():
    from ai_signals.page_signals import is_valid_text_file, parse_tdmrep
    assert not is_valid_text_file(200, b'{"code":404,"message":"not found"}')
    assert is_valid_text_file(200, "# Site\n> 简介".encode())
    assert parse_tdmrep(b'{"code":404}') is None
    assert parse_tdmrep(b'[{"location":"/","tdm-reservation":1}]')
