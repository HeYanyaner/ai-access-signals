# ai-access-signals

[![License: AGPL v3](https://img.shields.io/github/license/HeYanyaner/ai-access-signals)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.x-lightgrey?logo=flask)](https://flask.palletsprojects.com/)
[![Claude](https://img.shields.io/badge/LLM-Claude%20(optional)-d97757)](https://www.anthropic.com/claude)
[![UI: 中文 | English](https://img.shields.io/badge/UI-中文%20%7C%20English-informational)](#)

**Find out what a website tells AI crawlers, and whether it actually enforces it.**

`ai-access-signals` is a web app that collects and interprets every machine-readable "yes / no" a site gives AI crawlers (robots.txt rules, AI-preference strings, llms.txt, meta tags, TDMRep, terms-of-service clauses) and tracks how they changed over time using the Wayback Machine. A live access test then checks whether the server really treats AI crawlers differently from ordinary visitors.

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
- **Reproducible.** Every raw file is stored with a SHA-256 manifest.
- **Bilingual interface** (中文 / English).

## 🚀 Quick start

```bash
git clone https://github.com/HeYanyaner/ai-access-signals.git
cd ai-access-signals
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export AISIG_CONTACT="mailto:you@example.com"   # your contact, added to the User-Agent
python app.py                                    # open http://127.0.0.1:5000
```

To enable the Claude features (optional):

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=...
```

## 🤝 Responsible crawling

- At most ~6 requests per site, 1.5 s apart, with an honest User-Agent that includes your contact address (`AISIG_CONTACT`).
- If robots.txt disallows unnamed crawlers from the whole site, the homepage and terms of service are **not** fetched.
- The live access test sends one request per identity with no retries. It uses AI crawler User-Agents that robots.txt may disallow, so it only runs when you explicitly start it.
- Lookups of private and localhost addresses are refused.

## 📚 Background

This tool was built for research on whether these signals can count as a "technical management measure" (技术管理措施) under Article 13 of China's revised Anti-Unfair Competition Law, which prohibits obtaining data by circumventing such measures. The clarity-of-intent score and the legal view come from that work. The score only measures how clearly a site expressed refusal; it is not legal advice.

## 🧪 Tests

```bash
python -m pytest
```

## 📄 License

Code: [GNU AGPL v3.0](LICENSE). Copyright (c) 2026 He Yanyan. If you run a modified version as a network service, you must offer its source code to its users.

Raw website content (robots.txt, web pages) belongs to the respective sites and is not redistributed in this repository.
