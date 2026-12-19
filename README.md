# ai-access-signals: AI crawler signals on Chinese websites

**English** | [中文](README.zh.md)

A Python web app (Flask, bilingual Chinese/English) and data pipeline that analyzes the "allow / deny" signals a website gives AI crawlers through robots.txt and related channels, and tracks how they changed from 2022 to 2026 using Wayback Machine snapshots. The sample is 300 Chinese websites, plus 39 alternates.

The research question: can these signals count as a "technical management measure" (技术管理措施) under **Article 13 of China's revised Anti-Unfair Competition Law**, which prohibits obtaining data by circumventing or breaking such measures?

## What it checks

| Question | Where it's implemented |
|---|---|
| (1) Does the site have a robots.txt? Which paths are disallowed? | `robots_parser.py` (RFC 9309: groups, longest match, Allow precedence, `*`/`$` wildcards; detects soft 404s and anti-bot pages) |
| (2) Does it name AI crawlers? Does it block training while allowing search? | `crawlers.py` + `data/ai_crawlers.csv` (48 crawlers: company, training / search / live fetch); computes the effective rule for each crawler, including inheritance from `*` |
| (3) Does it use IETF AI preferences, RSL, llms.txt, AI meta tags, or "no AI" clauses in its terms of service? | `Content-Usage` / `Content-Signal` / `License` lines in robots.txt; `page_signals.py` handles llms.txt, `noai` meta, TDMRep, HTTP 402, and sentence-level search of the terms of service |
| (4) Does the server actually block AI crawlers, beyond what it declares? | `probe.py`: requests the homepage once each as a desktop and a mobile browser, 5 AI crawlers, Googlebot / Baiduspider (controls), and the tool's own identity, then compares the responses with each other and with robots.txt |

## Mapping to the project steps

| Step | Content | File |
|---|---|---|
| 1.1 | 300 Chinese websites across 19 sectors (news, e-commerce, social, video, Q&A, government, …) | `data/sites.csv` (`core=1` = the 300 core sites, `core=0` = alternates) |
| 1.2 | List of known AI crawlers | `data/ai_crawlers.csv` |
| 1.3 | Five signal categories + clarity-of-intent score | `ai_signals/taxonomy.py` |
| 2.1 | Current robots.txt, llms.txt, homepage meta tags, terms of service | `ai_signals/collect.py::collect_live` |
| 2.2 | Wayback CDX: one snapshot per year (closest to July 1, HTTP 200 preferred, content validated after download) | `ai_signals/collect.py::collect_wayback` |
| 2.3 | Raw files stored by site / source / timestamp, with a SHA-256 manifest | `ai_signals/storage.py`, `data/raw/` |
| 3.1 | robots.txt parsing; detection of named AI crawlers | `ai_signals/robots_parser.py` |
| 3.2 | Non-standard syntax interpreted by Claude (structured output) | `ai_signals/llm.py::interpret_nonstandard` |
| 3.3 | Claude assigns one of the five categories, with reasons | `ai_signals/llm.py::classify_site` |
| 4.1 | SQLite + pandas: shares, sector differences, year-over-year change | `ai_signals/analysis.py` |
| 4.2 | The three core research questions | `analysis.q1_* / q2_* / q3_*` |
| 4.3 | Legal mapping: clarity-of-intent rubric (0–5) and the Article 13 argument | `ai_signals/legal.py` (shown on the web app's Method page) |
| 5.2 | "Legal view" button: Claude assesses the evidentiary strength of the signals under Article 13 | `llm.py::legal_view`, `pipeline.py::legal_evidence`, `/site/<domain>/legal` |
| Extra | Live access test (does the server really block?) | `ai_signals/probe.py`, `python cli.py probe` |

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Claude credentials are needed only for steps 3.2, 3.3 and 5.2. Without them, everything else runs normally and the rule-based classifier is used:

```bash
ant auth login        # or: export ANTHROPIC_API_KEY=...
```

Put your contact details in the User-Agent (polite-crawling practice):

```bash
export AISIG_CONTACT="mailto:you@example.com"
```

## Usage

```bash
python cli.py init                      # create the database, import the site and crawler lists
python cli.py collect --skip-done       # collect all 300 sites (current + Wayback); resumable; about 2–3 hours
python cli.py collect --category 新闻    # collect one sector only (sector names are in Chinese, see data/sites.csv)
python cli.py analyze                   # re-parse and re-classify offline from the raw files (reproducible)
python cli.py classify --skip-done      # Claude interpretation and classification (cached by input hash)
python cli.py probe --skip-done         # live access test (10 requests per site, about 13 seconds)
python cli.py report                    # print statistics and the three core questions
python cli.py verify                    # verify the SHA-256 of every raw file
python app.py                           # open the web app at http://127.0.0.1:5000 (change with --port)
```

## Web app

Switch between **中文 / English** in the top-right corner (stored in a cookie; `?lang=en` also works). Pages:

| URL | Content |
|---|---|
| `/` | Look up any URL: it is collected in the background with a progress display, then opens the site page. Also shows a dataset overview and recently analyzed sites |
| `/site/<domain>` | Site details: signal category, clarity score, the four questions (including the live access test), evidence for newer signal types, a 2022–2026 timeline chart, year-by-year robots.txt diffs, raw files and hashes. One click asks Claude to interpret and classify; another deletes the site's data |
| `/site/<domain>/legal` | Legal view: clarity score, signal evidence and snapshot hash for a chosen point in time; Claude's analysis of evidentiary strength under Article 13 |
| `/sites` | All collected sites (filter by sector, one category badge per year) |
| `/stats` | Overall statistics: category shares, sector differences, the three core questions, rule vs. Claude agreement, CSV downloads |
| `/method` | Category definitions, the clarity rubric and Article 13 argument, and the list of known AI crawlers |

Implementation: `webapp/` (`views.py` routes, `i18n.py` bilingual text, `jobs.py` background jobs, `templates/` pages, `static/` styles and scripts). Chart.js is bundled in `webapp/static/vendor/`, so there is no external CDN dependency. Both the rule-based and Claude classifications give reasons in Chinese and English. Single-site lookups refuse private / localhost addresses (SSRF protection).

## Method notes

- **Polite crawling**: at most about 6 requests per site (robots.txt, llms.txt, llms-full.txt, tdmrep.json, homepage, terms of service), 1.5 seconds apart, with an honest User-Agent. If robots.txt disallows unnamed crawlers from the whole site, the tool does not fetch the homepage or terms of service (`--ignore-robots-for-pages` overrides this, and the data records that it was used). As a result, meta-tag and terms signals are missing for "whitelist" sites.
- **A failed fetch is not "no rules"**: 403 / 412 / 5xx / timeouts are recorded as "no data" and excluded from the category shares.
- **Wayback**: one CDX query covers 2022–2026. For each year, up to 6 candidate snapshots are tried in priority order, skipping anti-bot challenge pages, error JSON and other invalid content (saved as `robots_invalid`). For 2026 the snapshot closest to today / July 1 is used. Sites and years without a valid archive are listed in the "data coverage" table.
- **What counts as "named"**: exact product-token matching per RFC 9309. Near-misspellings (e.g. `GPT-Bot`, `ClaudBot`) are counted by intent, flagged as non-standard, and sent to Claude for review. "Whole-site block" means any deep path is disallowed, not just `/`.
- **Category precedence**: ③ paid access > ① block everything > ② block AI training only > ④ allow everything > ⑤ no rules (see `taxonomy.py`; the same rules are written into Claude's prompt). The report prints an agreement matrix between the rule baseline and Claude, a starting point for the manual spot check in step 3.4.
- **Claude**: `claude-opus-5-5` by default, adaptive thinking, `effort=medium` (override with `AISIG_MODEL`, `AISIG_EFFORT`), with server-side refusal fallback enabled; structured outputs are validated with Pydantic.
- **Clarity of intent (4.3)**: each signal type is scored 0–5 on four factors: AI-specific, use-specific, machine-readable, and a recognized standard. A site's score at a point in time is the highest score among the signals present. The rubric and argument are in `legal.py`. The score only answers "was refusal clearly expressed?"; it is not a legal conclusion.
- **Live access test**: each identity requests the homepage once, with no retries, and the User-Agent ends with a note about this research and a contact address. All raw responses are saved. Test requests don't come from AI companies' IP addresses, so spoofed Googlebot / Baiduspider requests serve as controls: if the controls are blocked too, the conclusion is "blocks all crawlers" (generic anti-bot measures or crawler verification), not AI-specific blocking. This step visits homepages under AI crawler identities that robots.txt may disallow, which the measurement requires. It is therefore not part of bulk collection and must be run separately with `cli.py probe` or the button in the web app.
- **Sample source**: `data/sites.csv` is a hand-compiled list of well-known Chinese websites by sector, based on common sites in the Chinaz (站长之家) sector rankings. Before using it in a thesis, check it against the current Chinaz rankings and record the date.

## License

- Code: [GNU AGPL v3.0](LICENSE). Copyright (c) 2026 He Yanyan. If you run a modified version as a network service, you must offer its source code to its users.
- Raw website content (robots.txt, web pages) belongs to the respective sites and is not redistributed here.
