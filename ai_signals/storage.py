"""步骤 2.3 / 4.1：原始文件按"网站 + 日期"保存并记录 SHA-256；所有结构化结果存入 SQLite。"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    domain TEXT PRIMARY KEY, name TEXT, category TEXT, core INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS crawlers (
    token TEXT PRIMARY KEY, company TEXT, country TEXT, kind TEXT, purpose TEXT, notes TEXT
);
-- 每一个抓到的原始文件（现时抓取或 Wayback 快照）
CREATE TABLE IF NOT EXISTS raw_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT, source TEXT,           -- live | wayback
    kind TEXT,                          -- robots | llms | llms_full | homepage | tdmrep | tos | cdx
    url TEXT, snapshot_ts TEXT,         -- Wayback 时间戳 YYYYMMDDhhmmss；live 为抓取时间
    fetched_at TEXT, http_status INTEGER, content_type TEXT,
    sha256 TEXT, bytes INTEGER, path TEXT, headers TEXT, error TEXT,
    UNIQUE(domain, source, kind, snapshot_ts)
);
-- 每个网站在每个时间点（current / 2022..2026）的 robots 解析结果
CREATE TABLE IF NOT EXISTS robots_analysis (
    domain TEXT, period TEXT, snapshot_ts TEXT, raw_sha256 TEXT,
    has_robots INTEGER, wildcard_blocks_all INTEGER, whitelist_style INTEGER,
    ai_named_any INTEGER, n_ai_named_blocked INTEGER, blocks_training_allows_search INTEGER,
    has_content_usage INTEGER, has_content_signal INTEGER, has_rsl INTEGER,
    needs_llm INTEGER, detail TEXT,
    PRIMARY KEY (domain, period)
);
-- 首页与其他新型信号（仅 current）
CREATE TABLE IF NOT EXISTS page_signals (
    domain TEXT PRIMARY KEY, has_llms_txt INTEGER, has_llms_full INTEGER,
    ai_meta INTEGER, tdmrep INTEGER, tos_ai_clause INTEGER, paid_signal INTEGER, detail TEXT
);
-- Claude 对不规范写法的解读（按输入哈希缓存，保证同一输入只调用一次）
CREATE TABLE IF NOT EXISTS llm_interpretations (
    input_sha256 TEXT PRIMARY KEY, model TEXT, created_at TEXT, output TEXT
);
-- 最终类别：方法 rule（规则基线）或 claude
CREATE TABLE IF NOT EXISTS classifications (
    domain TEXT, period TEXT, method TEXT, category TEXT, clarity INTEGER,
    reason TEXT, confidence REAL, model TEXT, input_sha256 TEXT, created_at TEXT,
    reason_en TEXT, interpretation TEXT,
    PRIMARY KEY (domain, period, method)
);
-- 实际访问测试的结论（可由 raw_files 中 source='probe' 的原始响应重新计算）
CREATE TABLE IF NOT EXISTS probe_summary (
    domain TEXT PRIMARY KEY, ts TEXT, conclusion TEXT, ai_refused TEXT, controls_refused TEXT,
    undeclared TEXT, detail TEXT
);
-- 5.2 Claude"法律视角"分析（按网站、时间点、语言保存）
CREATE TABLE IF NOT EXISTS legal_views (
    domain TEXT, period TEXT, lang TEXT, model TEXT, input_sha256 TEXT, created_at TEXT, output TEXT,
    PRIMARY KEY (domain, period, lang)
);
"""

# 旧库（版本 1）迁移：补上新增列
MIGRATIONS = [
    ("classifications", "reason_en", "TEXT"),
    ("classifications", "interpretation", "TEXT"),
]

CLS_COLS = ("domain, period, method, category, clarity, reason, confidence, model, input_sha256, created_at, "
            "reason_en, interpretation")


def upsert_classification(con, *, domain, period, method, category, clarity, reason, reason_en="",
                          confidence=None, model=None, input_sha256="", interpretation=None):
    con.execute(f"INSERT OR REPLACE INTO classifications ({CLS_COLS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (domain, period, method, category, clarity, reason, confidence, model, input_sha256, now_iso(),
                 reason_en, json.dumps(interpretation, ensure_ascii=False) if interpretation else None))



def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_json(obj) -> str:
    return sha256_bytes(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8"))


@contextmanager
def connect(db_path: Path | None = None):
    db_path = Path(db_path or config.DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    for table, col, typ in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)


def save_raw(con: sqlite3.Connection, *, domain: str, source: str, kind: str, url: str,
             snapshot_ts: str, http_status: int | None, content: bytes | None,
             content_type: str = "", headers: dict | None = None, error: str = "") -> dict:
    """保存原始文件：data/raw/<domain>/<source>/<snapshot_ts>_<kind>.<ext>，并写入清单表。"""
    path, digest, size = "", "", 0
    if content is not None:
        ext = "html" if kind in ("homepage", "tos") or kind.startswith("probe_") else ("json" if kind in ("tdmrep", "cdx") else "txt")
        p = config.RAW_DIR / _safe(domain) / source / f"{_safe(snapshot_ts)}_{kind}.{ext}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
        path = str(p.relative_to(config.RAW_DIR))
        digest, size = sha256_bytes(content), len(content)
    con.execute(
        """INSERT OR REPLACE INTO raw_files
           (domain, source, kind, url, snapshot_ts, fetched_at, http_status, content_type,
            sha256, bytes, path, headers, error)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (domain, source, kind, url, snapshot_ts, now_iso(), http_status, content_type,
         digest, size, path, json.dumps(headers or {}, ensure_ascii=False), error),
    )
    return {"path": path, "sha256": digest, "bytes": size}


def read_raw(rel_path: str) -> bytes:
    return (config.RAW_DIR / rel_path).read_bytes()


DATA_TABLES = ("raw_files", "robots_analysis", "page_signals", "classifications", "legal_views", "probe_summary")


def delete_site(con: sqlite3.Connection, domain: str) -> dict:
    """删除一个网站的全部采集数据（数据库记录 + data/raw/<domain>/ 原始文件）。

    不删除 sites 表里的样本定义：300 个研究样本仍在名单中，以后可以重新采集。
    Claude 解读缓存按输入哈希保存、与网站无直接关联，保留不动。
    """
    counts = {t: con.execute(f"DELETE FROM {t} WHERE domain=?", (domain,)).rowcount for t in DATA_TABLES}
    raw_root = Path(config.RAW_DIR).resolve()
    site_dir = (raw_root / _safe(domain)).resolve()
    files = 0
    # 只删 RAW_DIR 下面的这个网站目录，防止路径穿越
    if site_dir.parent == raw_root and site_dir.is_dir():
        files = sum(1 for f in site_dir.rglob("*") if f.is_file())
        shutil.rmtree(site_dir)
    counts["files"] = files
    return counts


def verify_hashes(con: sqlite3.Connection) -> list[dict]:
    """复现性检查：重新计算每个原始文件的哈希并与清单比对。"""
    bad = []
    for r in con.execute("SELECT id, path, sha256 FROM raw_files WHERE path != ''"):
        p = config.RAW_DIR / r["path"]
        if not p.exists():
            bad.append({"id": r["id"], "path": r["path"], "problem": "missing"})
        elif sha256_bytes(p.read_bytes()) != r["sha256"]:
            bad.append({"id": r["id"], "path": r["path"], "problem": "hash mismatch"})
    return bad
