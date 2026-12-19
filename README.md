# 🕷️ ai-access-signals

[![License: AGPL v3](https://img.shields.io/github/license/HeYanyaner/ai-access-signals)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.x-lightgrey?logo=flask)](https://flask.palletsprojects.com/)
[![Claude](https://img.shields.io/badge/LLM-Claude%20(optional)-d97757)](https://www.anthropic.com/claude)
[![UI: 中文 | English](https://img.shields.io/badge/UI-中文%20%7C%20English-informational)](#web-app)

**Find out what a website tells AI crawlers, and whether it actually enforces it.**

`ai-access-signals` collects and interprets every machine-readable "yes / no" a site gives AI crawlers (robots.txt rules, AI-preference strings, llms.txt, meta tags, TDMRep, terms-of-service clauses) and tracks how they changed over time using the Wayback Machine. A live access test then checks whether the server really treats AI crawlers differently from ordinary visitors.

It works on any website, and ships with a curated sample of 300 Chinese websites across 19 sectors.

![Site page](docs/site.png)

## ✨ Features

- **Standards-correct robots.txt parsing.** RFC 9309 groups, longest-match precedence, `Allow` priority, `*` / `$` wildcards; detects soft 404s and anti-bot pages served in place of robots.txt.
- **AI crawler awareness.** A list of 48 known AI crawlers (company, and purpose: training / search / user-triggered fetch). The tool computes the effective rule for each one, including rules inherited from `User-agent: *`, and flags misspelled names like `GPT-Bot`.
- **Newer signals.** IETF AI preferences (`Content-Usage`), Cloudflare `Content-Signal`, RSL licensing, llms.txt, `noai` meta / `X-Robots-Tag`, TDMRep, HTTP 402 pay-per-crawl, and "no AI training" clauses in terms of service.
- **History.** One validated Wayback Machine snapshot per year (2022 to today), with year-by-year robots.txt diffs.
- **Live access test.** Requests the homepage as desktop and mobile browsers, five AI crawlers, and spoofed Googlebot / Baiduspider controls, then separates AI-specific blocking from generic anti-bot protection and compares the result with what robots.txt declares.
- **Clarity-of-intent score (0–5).** Rates how clearly a site has expressed refusal, based on four factors: AI-specific, use-specific, machine-readable, and a recognized standard.
- **Optional Claude analysis.** Interprets non-standard rules, classifies sites with reasons, and writes a legal-view report. Everything else works without an API key.
- **Reproducible.** Every raw file is stored with a SHA-256 manifest, and all analysis can be re-run offline from the raw files.
- **Bilingual web app** (中文 / English) and a full CLI.

## 🚀 Quick start

```bash
git clone https://github.com/HeYanyaner/ai-access-signals.git
cd ai-access-signals
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export AISIG_CONTACT="mailto:you@example.com"   # your contact, added to the User-Agent
python cli.py init                               # create the database and import the site / crawler lists
python app.py                                    # open http://127.0.0.1:5000
```

Type any URL on the home page. The tool fetches it in the background, shows progress, and opens the site's report.

### Optional: enable Claude

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=...
```

Without credentials, the tool uses its rule-based classifier, and the Claude buttons explain how to enable them.

## 🧰 CLI

```bash
python cli.py collect --skip-done       # collect all sample sites (current + Wayback); resumable
python cli.py collect --domain example.com
python cli.py analyze                   # re-parse and re-classify offline from raw files
python cli.py classify --skip-done      # Claude interpretation and classification (cached by input hash)
python cli.py probe --domain example.com   # live access test (10 requests, ~13 s per site)
python cli.py report                    # summary statistics
python cli.py verify                    # check the SHA-256 of every raw file
python cli.py delete --domain example.com
```

`collect`, `classify` and `probe` also accept `--limit N` and `--category <sector>`. Sector names are in Chinese; see `data/sites.csv`.

## 🌐 Web app

The language switch is in the top-right corner; `?lang=en` also works.

| Page | What it shows |
|---|---|
| `/` | Look up any URL; dataset overview; recently analyzed sites |
| `/site/<domain>` | Signal category, clarity score, robots.txt findings, named AI crawlers, newer signals, live access test, 2022–2026 timeline, robots.txt diffs, raw files and hashes |
| `/site/<domain>/legal` | Legal view: clarity score and evidence for a chosen year, plus Claude's analysis |
| `/sites` | All collected sites, filterable by sector |
| `/stats` | Charts and tables across the dataset; CSV downloads |
| `/method` | Category definitions, scoring rubric, crawler list |

![Legal view](docs/legal.png)

## 🔬 How it works

```
collect.py        fetch robots.txt, llms.txt, tdmrep.json, homepage, terms  ─┐
                  + one Wayback snapshot per year                            ├─> data/raw/ + SHA-256 manifest
probe.py          live access test under 10 identities                       ─┘
robots_parser.py  RFC 9309 parsing
crawlers.py       effective rule for each known AI crawler
page_signals.py   llms.txt, meta tags, TDMRep, HTTP 402, terms of service
classify_rules.py rule-based category  ─┐
llm.py            Claude (optional)    ─┴─> SQLite (data/signals.db) ─> analysis.py ─> web app / CLI report
legal.py          clarity-of-intent rubric
```

Each site gets one of five categories per year: ① blocks all AI crawlers, ② blocks AI training only, ③ paid / licensed access, ④ allows everything, ⑤ no rules. A failed fetch (403, 5xx, timeout) is recorded as **no data**, never as "no rules".

## 🤝 Responsible crawling

- At most ~6 requests per site, 1.5 s apart, with an honest User-Agent that includes your contact address (`AISIG_CONTACT`).
- If robots.txt disallows unnamed crawlers from the whole site, the homepage and terms are **not** fetched (`--ignore-robots-for-pages` overrides this, and the data records it).
- The live access test sends one request per identity with no retries. It uses AI crawler User-Agents that robots.txt may disallow, so it never runs during bulk collection: you start it explicitly with `cli.py probe` or the button in the web app.
- Single-site lookups refuse private and localhost addresses.

## 📚 Background

This tool was built for research on whether these signals can count as a "technical management measure" (技术管理措施) under Article 13 of China's revised Anti-Unfair Competition Law, which prohibits obtaining data by circumventing such measures. The clarity-of-intent score and the legal view come from that work. The score only measures how clearly a site expressed refusal; it is not legal advice.

## 🧪 Tests

```bash
python -m pytest
```

## 📄 License

Code: [GNU AGPL v3.0](LICENSE). Copyright (c) 2026 He Yanyan. If you run a modified version as a network service, you must offer its source code to its users.

Raw website content (robots.txt, web pages) belongs to the respective sites and is not redistributed in this repository.
