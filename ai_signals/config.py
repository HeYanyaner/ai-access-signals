"""项目全局配置。可通过环境变量覆盖。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = Path(os.environ.get("AISIG_RAW_DIR", DATA_DIR / "raw"))
DB_PATH = Path(os.environ.get("AISIG_DB", DATA_DIR / "signals.db"))
SITES_CSV = DATA_DIR / "sites.csv"
CRAWLERS_CSV = DATA_DIR / "ai_crawlers.csv"

# 诚实的 User-Agent：写明项目名称与联系方式（请改成你自己的邮箱）
CONTACT = os.environ.get("AISIG_CONTACT", "mailto:your-email@example.com")
USER_AGENT = f"AISignalsResearchBot/0.1 (CMU MSSM application research; robots/AI-preference measurement; {CONTACT})"

# 礼貌抓取：同一网站两次请求之间的最小间隔（秒）
PER_SITE_DELAY = float(os.environ.get("AISIG_SITE_DELAY", "1.5"))
# Wayback Machine 两次请求之间的间隔（秒）——archive.org 对 CDX 有限速
WAYBACK_DELAY = float(os.environ.get("AISIG_WAYBACK_DELAY", "1.5"))
HTTP_TIMEOUT = float(os.environ.get("AISIG_TIMEOUT", "20"))
MAX_BYTES = 2_000_000  # 单个文件最多保存 2MB

YEARS = [2022, 2023, 2024, 2025, 2026]

# Claude
CLAUDE_MODEL = os.environ.get("AISIG_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.environ.get("AISIG_EFFORT", "medium")
