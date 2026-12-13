"""网页测试：用临时数据库和伪造的原始文件，不访问网络。"""
import re

import pytest

from ai_signals import config, pipeline, storage


ROBOTS = """# 本站禁止AI大模型训练抓取
User-agent: GPTBot
Disallow: /

User-agent: CCBot
Disallow: /

User-agent: *
Disallow: /admin
"""


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    with storage.connect() as con:
        pipeline.init_db(con)
        ts = "20261201000000"
        storage.save_raw(con, domain="people.com.cn", source="live", kind="robots",
                         url="https://www.people.com.cn/robots.txt", snapshot_ts=ts, http_status=200,
                         content=ROBOTS.encode())
        storage.save_raw(con, domain="people.com.cn", source="live", kind="llms", url="x", snapshot_ts=ts,
                         http_status=200, content="# People\n> 简介".encode())
        storage.save_raw(con, domain="people.com.cn", source="wayback", kind="cdx", url="x", snapshot_ts="20261201",
                         http_status=200, content=b"[]")
        storage.save_raw(con, domain="people.com.cn", source="wayback", kind="robots", url="x",
                         snapshot_ts="20230701000000", http_status=200, content=b"User-agent: *\nDisallow:\n")
        pipeline.analyze_site(con, "people.com.cn")
    from webapp import create_app
    app = create_app({"TESTING": True})
    return app.test_client()


def test_index_both_languages(client):
    zh = client.get("/").get_data(as_text=True)
    assert "这个网站允许 AI 爬取吗" in zh
    en = client.get("/?lang=en").get_data(as_text=True)
    assert "Does this website allow AI crawlers?" in en
    # 语言记在 cookie 里
    again = client.get("/").get_data(as_text=True)
    assert "Does this website allow AI crawlers?" in again


def test_site_page_zh_and_en(client):
    r = client.get("/site/people.com.cn?lang=zh")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "② 只禁止AI训练" in html and "GPTBot" in html and "人民网" in html
    assert "点名整站禁止训练爬虫" in html
    en = client.get("/site/people.com.cn?lang=en").get_data(as_text=True)
    assert "② Block AI training only" in en
    assert "Names and blocks training crawlers" in en
    assert "Year-by-year robots.txt changes" in en
    assert "人民网" in en  # 网站名保持原文


def test_sites_stats_method(client):
    for lang in ("zh", "en"):
        for path in ("/sites", "/stats", "/method", "/stats?all=1"):
            r = client.get(f"{path}{'&' if '?' in path else '?'}lang={lang}")
            assert r.status_code == 200, path
    en = client.get("/stats?lang=en").get_data(as_text=True)
    assert "Three research questions" in en and "Share of the five signal categories" in en
    m = client.get("/method?lang=en").get_data(as_text=True)
    assert "Collects public web pages to train OpenAI foundation models" in m
    csv = client.get("/stats.csv")
    assert csv.status_code == 200 and b"people.com.cn" in csv.data


def test_raw_robots_and_404(client):
    assert client.get("/site/people.com.cn/robots.txt").get_data(as_text=True).startswith("# 本站")
    assert client.get("/site/unknown-example.cn").status_code == 404


def test_lookup_validation(client):
    r = client.post("/lookup", data={"q": "not a domain"})
    assert "error=err_invalid_domain" in r.headers["Location"]
    r = client.post("/lookup", data={"q": "http://127.0.0.1/"})
    assert "error=" in r.headers["Location"]
    r = client.post("/lookup", data={"q": "localhost"})
    assert "error=" in r.headers["Location"]


def test_lookup_cached_redirects_to_site(client):
    r = client.post("/lookup", data={"q": "https://www.people.com.cn/", "wayback": "1"})
    assert r.headers["Location"].endswith("/site/people.com.cn")


def test_lookup_job_flow(client, monkeypatch):
    from ai_signals import collect
    from webapp import views

    def fake_live(con, domain, **kw):
        storage.save_raw(con, domain=domain, source="live", kind="robots", url="x",
                         snapshot_ts="20261202000000", http_status=200, content=b"User-agent: *\nDisallow: /\n")
    monkeypatch.setattr(collect, "collect_live", fake_live)
    monkeypatch.setattr(views, "is_public_host", lambda h: True)
    r = client.post("/lookup", data={"q": "example-site.cn"})
    m = re.search(r"/jobs/(\w+)", r.headers["Location"])
    assert m
    import time
    for _ in range(50):
        d = client.get(f"/api/jobs/{m.group(1)}?lang=en").get_json()
        if d["status"] != "running":
            break
        time.sleep(0.1)
    assert d["status"] == "done", d
    assert d["steps"][0]["label"].startswith("Fetching current robots.txt")
    html = client.get("/site/example-site.cn?lang=en").get_data(as_text=True)
    assert "① Block all" in html


def test_delete_site(client):
    raw_dir = config.RAW_DIR / "people.com.cn"
    assert raw_dir.exists()
    page = client.get("/site/people.com.cn?lang=en").get_data(as_text=True)
    assert "/site/people.com.cn/delete" in page and "Delete all collected data" in page
    r = client.post("/site/people.com.cn/delete?lang=en")
    assert r.status_code == 302 and "deleted=people.com.cn" in r.headers["Location"]
    assert client.get("/site/people.com.cn").status_code == 404
    assert not raw_dir.exists()
    with storage.connect() as con:
        for t in storage.DATA_TABLES:
            assert con.execute(f"SELECT COUNT(*) FROM {t} WHERE domain='people.com.cn'").fetchone()[0] == 0
        # 研究样本名单保留
        assert con.execute("SELECT 1 FROM sites WHERE domain='people.com.cn'").fetchone()
    msg = client.get("/sites?deleted=people.com.cn&lang=en").get_data(as_text=True)
    assert "All collected data for people.com.cn has been deleted." in msg
