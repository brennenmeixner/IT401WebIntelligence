# Crowdsurf: a crowd-verified surf forecast and session planner

| | |
|---|---|
| **Student** | Brennen Meixner |
| **Course** | IT401 Web Intelligence, Final Project (P4 implementation and P5 README / presentation) |
| **Instructor** | Dr. Brian Thoms, CSU Channel Islands |
| **Built from** | the `bpthoms/it401_project_template` Flask template, through assignments A1 to A6 |

## Contents

[Project Overview](#project-overview) · [Problem Statement](#problem-statement) · [Intended Users](#intended-users) ·
[Current Features](#current-features) · [External Information Sources](#external-information-sources) ·
[Technology Stack](#technology-stack) · [System Architecture](#system-architecture) ·
[Information-Flow Diagram](#information-flow-diagram) · [Database Schema](#database-schema) ·
[Search and Retrieval Design](#search-and-retrieval-design) · [Intelligent Capability](#intelligent-capability) ·
[Prompt and Context Strategy](#prompt-and-context-strategy) · [Decision-Support Design](#decision-support-design) ·
[Telemetry and Feedback](#telemetry-and-feedback) · [Installation](#installation-instructions) ·
[Environment Variables](#environment-variables) · [Migrations](#migration-instructions) ·
[Running](#running-the-application) · [Screenshots](#screenshots) ·
[Testing and Evaluation](#testing-and-evaluation-summary) · [Security and Ethics](#security-and-ethical-considerations) ·
[Known Limitations](#known-limitations) · [Future Improvements](#future-improvements) ·
[System Evolution Reflection](#system-evolution-reflection)

## Project Overview

Crowdsurf helps a surfer in Ventura and Santa Barbara counties answer one question: **"I have one
session. Is the forecast holding up, and which break should I surf?"**

It runs the full web-intelligence lifecycle as one application:

| Step | What Crowdsurf does | Where |
|---|---|---|
| **Acquire** | Calls 13 live sources per break (NOAA, Open-Meteo, USNO, CA Beach Watch, RapidAPI WeatherAPI.com) and scrapes the public NOAA NDBC buoy page | break page `/break/<id>`, `flask acquire-all` |
| **Validate** | Turns every result into one checked reading; manual readings go through server-side form validation | `services/reading_service.py` |
| **Persist** | Stores readings with provenance in cloud MySQL; duplicates are refused or refreshed | `readings` table |
| **Retrieve** | Keyword search with filters, relevance ranking and pagination over the stored readings | `/search` |
| **Generate intelligence** | A retrieval-augmented AI summary (Claude) of the search results: does the forecast agree with the buoy, how sure, what's missing, with every point citing a reading; validated before it's shown | `/insights/<id>` |
| **Support a decision** | Go / Wait / Skip for every break from stated rules over the readings and the AI summaries, with evidence, two alternatives, a comparison and a confidence level | `/decide` |
| **Capture feedback** | Accept / reject / choose another break, usefulness rating, comment, and later "did you go, how was it?" | `/decide/<id>` |
| **Evaluate** | Telemetry on every step (`/activity`), evaluation scripts on real data, automated tests, user tests | `/activity`, `scripts/`, `docs/` |

The homepage walks through these steps with links and live counts, so a first-time user can follow the
same path the data takes.

## Problem Statement

Surf forecasts are model output. The free forecasts surfers use (Open-Meteo, NWS) predict wave height,
period and wind at a point offshore, and what a surfer finds at the beach often differs: a swell comes in
smaller, the wind turns onshore early, a buoy says something the forecast doesn't. To judge a morning,
a surfer today opens five or six sites, lines up forecasts with buoy observations by hand, and still has
to work out what that means for each break.

Crowdsurf collects those sources for six breaks in one place, keeps them so they can be searched and
compared over time, uses AI to check the forecast against the observations, and turns the result into a
transparent recommendation the surfer can inspect, override and report back on. Getting the decision
wrong costs a drive and a session, so the app says how sure it is and why, and the surfer always decides.

## Intended Users

- **Local regular surfers (primary):** know the six breaks (South Jetty, Oxnard Shores, Emma Wood,
  County Line, Oil Piers, Rincon) and what size they want, but don't want to read every buoy and forecast.
- **Newer surfers:** want plain-language context ("11 s is long enough for clean, powerful waves") and an
  honest confidence level.
- **Contributors:** surfers who add what they saw as manual readings (notes), the first step toward the
  crowd reports in the project's name.

## Current Features

| Area | Features |
|---|---|
| **Integrated experience** | Shared layout and navigation in workflow order (Home · Explore · Readings · Search · AI summaries · Decide · Activity); homepage lifecycle guide with live counts; next-step links between pages (break → Decide, reading → search its break, AI summary → Decide); consistent terms ("reading" for a stored record); status and error messages on every page; small-screen layout (wrapped nav, scrolling tables) |
| **Explore** (A1) | Six breaks from `data/breaks.json`, filtered by name, region and ideal wind |
| **Live acquisition** (A2) | Break page with 13 live sources plus the scraped NDBC buoy page, forecast-vs-buoy comparison, charts, alerts, radar, tides, daylight, water quality; each source fails on its own and falls back to its last saved copy |
| **Persistence and CRUD** (A3) | "Save this snapshot", `flask acquire-all`, add / view / edit / delete readings, validation, duplicate handling, provenance |
| **Search** (A4) | Keyword search over title, description and break name; filters by break, source, kind and date range; four sorts including SQL relevance; 10 per page; four page states; search telemetry and `/search/history` |
| **Intelligence** (A5) | Retrieval-augmented AI summary of any search or of a break's newest readings: JSON output, forecast check, confidence, cited readings, missing information; validation (rejected / flagged / ok); all attempts stored with metadata; "Was this helpful?" |
| **Decision support** (A6) | Go / Wait / Skip with a factor table, explanation, evidence links, two alternatives with tradeoffs, comparison of all six breaks, confidence with reasons, user criteria, accept / reject / choose another, undo, rating, comment, outcome; `/decide/history` |
| **Activity** (final) | One page for every telemetry table, separating interactions from outcomes |
| **Reliability** | Friendly pages instead of tracebacks; every external call wrapped; CSRF on every form; the debugger is opt-in |

## External Information Sources

All acquisition code is in `services/` (one file per source). `services/source_registry.py` gives each
source its stored id, label, kind (forecast or observation) and the exact URL saved as provenance.

| Source | Type | What Crowdsurf uses | Processing | Key? |
|---|---|---|---|---|
| **WeatherAPI.com via RapidAPI** | **RapidAPI** | Independent "second opinion" forecast | The free plan blocks `/marine.json` (HTTP 401), so the service falls back to `/forecast.json`: 48 hours of wind, gusts and rain to compare with Open-Meteo; the change of mode is shown on the page | `RAPIDAPI_KEY` (header only) |
| **NOAA NDBC station page** | **Scraped web page** | The buoy's latest observation | BeautifulSoup finds fields by label text ("(WVHT)", "(DPD)", "(WSPD)"…), converts units, and compares it with the forecast; robots.txt checked (2026-09-20), descriptive User-Agent, 10 s timeout, results cached 5 min | none |
| NOAA NDBC realtime feed | text file | Last 24 buoy rows | Parsed into a trend chart | none |
| Open-Meteo Marine | API | Wave, swell, period, wind waves | Value at the retrieval hour, 48 h chart | none |
| Open-Meteo Weather | API | Wind, gusts, temperature | Wind converted to knots; a decision factor | none |
| NOAA NWS | API | Forecast periods, active alerts | Alerts become a decision factor (−3) | User-Agent |
| NOAA CO-OPS | API | Tide predictions, tide curve, water temperature | Next highs/lows, curve chart | none |
| NOAA SPC (via Iowa Environmental Mesonet) | API | Convective outlook | "Is there a storm risk?" | none |
| RainViewer | API | Radar tiles | Map only (not stored) | none |
| USNO | API | First light, sunrise, sunset, moon | Dawn-patrol times | none |
| CA Beach Watch (data.ca.gov) | API | Water-quality advisories near the break | Advisory count within 5 km | none |
| **Claude API** (Anthropic) | AI service | Summaries of retrieved readings | See Intelligent Capability | `ANTHROPIC_API_KEY` |

**Attribution** is in the shared footer of every page and in each card on the break page; every stored
reading keeps its `source` and `source_url`. **Unavailable sources:** each service returns
`{live, source, data, fetched_at, error}` and never raises; a source that is down shows its last saved
copy from MySQL ("Live source is down. Showing the saved copy from …") or "unavailable", and the rest of
the page still works. Search, AI summaries and decision support only read MySQL, so they keep working
when every external source is down.

## Technology Stack

| Layer | Technology |
|---|---|
| Language and framework | Python 3, Flask (app factory), Jinja2 |
| Front end | Foundation 6 CSS (CDN), Chart.js (CDN), one stylesheet (`static/style.css`) |
| Acquisition | `requests`, BeautifulSoup 4 |
| Persistence | Flask-SQLAlchemy, Flask-Migrate (Alembic), PyMySQL, cloud MySQL on CI-Keys (through an SSH tunnel) |
| Security | Flask-WTF CSRF protection, `python-dotenv` for secrets |
| Intelligence | Anthropic Python SDK, Claude Messages API with JSON-schema structured output |
| Testing | pytest, in-memory SQLite, mocked HTTP and Claude; Playwright / headless Chrome for screenshots |

## System Architecture

```
                         Browser (any device)
                               │  HTTP (GET pages, POST + CSRF for changes)
┌──────────────────────────────▼───────────────────────────────────────────────────┐
│ Flask app  (app.py: create_app, error pages, `flask acquire-all`)                │
│                                                                                  │
│  routes/  (thin: parse request → call a service → render a template)            │
│   main.py  home, explore, break page, save, activity   readings.py  CRUD        │
│   search.py  /search, history    insights.py  AI summaries    decide.py  /decide │
│                               │                                                  │
│  services/  (all logic; testable without Flask)                                  │
│   acquisition: forecast_service (parallel fan-out + 5-min cache) → one file per  │
│                source (openmeteo, nws, coops, spc, radar, buoy_scraper,          │
│                ndbc_realtime, rapidapi_marine, usno, beach_quality)              │
│   persistence: reading_service (validate, map, de-duplicate, save, fallbacks)    │
│   retrieval:   search_service (query → filters → rank → paginate, telemetry)     │
│   intelligence: ai_service → ai_prompts (bounded context) → Claude API           │
│                 → ai_validation (fail closed)                                    │
│   decision:    decision_support (factors, verdict, confidence, alternatives,     │
│                telemetry)            overview: activity_service                  │
│                               │                                                  │
│  models/  Reading · SearchEvent · AiGeneration · Decision   (Flask-SQLAlchemy)   │
└───────────────────────────────┬──────────────────────────────────────────────────┘
                                │ PyMySQL over an SSH tunnel (127.0.0.1:3307)
                        Cloud MySQL (CI-Keys)  ·  schema managed by Flask-Migrate

 External: 13 APIs + 1 scraped page (acquisition only)   ·   Claude API (intelligence only)
 Secrets: .env → config.py (os.environ.get) — never in code, templates, logs or the repo
```

**Why this shape:** routes stay thin, so the same services run from a page, the `flask acquire-all`
command, the evaluation scripts and the tests. Each layer only reads from the one below it: decision
support never calls an API or builds a prompt; the AI never queries a table directly but uses the search
service for retrieval.

## Information-Flow Diagram

```
 [1 ACQUIRE]   break page or `flask acquire-all`
      13 APIs + scraped NDBC page ──► forecast_service ──► {live, data, error} per source
                                                               │ (down? → last saved copy)
 [2 VALIDATE]  reading_service.describe_panel_result / validate_reading_form
                                                               │ one checked Reading per source
 [3 PERSIST]   UNIQUE(source, external_id) → insert or refresh ▼            ┌──────────────┐
                                                         readings ◄─────────┤ manual notes │
                                                               │            └──────────────┘
 [4 RETRIEVE]  /search  keyword + filters + rank + paginate ───┤──► search_events (query, count,
                                                               │     no-result, opened rank)
 [5 GENERATE]  "Summarize with AI": top 10 results → bounded, escaped context → Claude
               → JSON → validate (citations, numbers, labels) ─┼──► ai_generations (output, input
                                                               │     ids, model, prompt version,
                                                               │     tokens, latency, status)
 [6 DECIDE]    /decide: newest readings per break + latest AI summary per break
               → factors → score → Go/Wait/Skip → confidence → rank → 2 alternatives
                                                               ├──► decisions (shown: criteria,
                                                               │     recommendation, snapshot)
 [7 FEEDBACK]  accept / reject / alternative, rating, comment ─┤──► decisions (action, rating)
               later: went? surf rating                        └──► decisions (outcome)
 [8 EVALUATE]  /activity, /search/history, /insights, /decide/history; scripts/run_*_eval.py,
               scripts/system_check.py; pytest; user tests → changes to rules, prompt, UI
```

## Database Schema

Four tables, all created by Flask-Migrate migrations (`migrations/versions/`). All times are stored in UTC.

```
 readings (A3)                          search_events (A4)
 ───────────────                        ──────────────────
 PK id                     ◄──────────┐ PK id
    title, description                └ FK selected_reading_id → readings.id (ON DELETE SET NULL)
    source, source_url, external_id      query_raw, query_normalized, filters_json, sort,
    retrieved_at, created_at, updated_at result_count, no_result, session_id, created_at,
    break_id, kind, data_json            selected_rank
 UNIQUE (source, external_id)

 ai_generations (A5)                    decisions (A6)
 ───────────────────                    ──────────────
 PK id                                  PK id
    input_reading_ids  (JSON list of readings.id)      generation_ids (JSON list of ai_generations.id)
    query, filters_json, break_id, session_id          criteria_json, recommended_* , alternatives_json,
    status, output_json, validation_errors,            options_json (full comparison, with reading ids),
    error_type, model_requested, model_served,         viewed_evidence, action, selected_break_id,
    prompt_version, params_json, input_tokens,         selected_rank, rating, comment, decided_at,
    output_tokens, latency_ms, request_id,             went, outcome_rating, outcome_at,
    helpful, capability, created_at                    session_id, created_at
```

| Table | Migration | Purpose | Key fields and why |
|---|---|---|---|
| `readings` | `0cab449f5d49` | Every acquired snapshot, manual note and (A3-era) summary | Required: `id`, `title`, `description`, `source`, `source_url`, `retrieved_at`, `created_at`. Extra: `external_id` (duplicate rule), `break_id` (which break), `kind` (forecast / observation / note / summary: what can be compared with what), `data_json` (each source has its own shape), `updated_at` (refresh or edit time) |
| `search_events` | `d4d96c34b5a7` | Search telemetry | What was searched, how many results, no-result flag, which result was opened and at what rank |
| `ai_generations` | `4757c99c2536` | Generated intelligence **and** its telemetry, one row per attempt | Input reading ids (what the model saw), output, status and validation errors, model, prompt version, settings, tokens, latency, request id, helpful |
| `decisions` | `a7fb9da7b3bd` | One row per recommendation shown, then what the user did and what happened | Criteria, recommendation, alternatives, full comparison snapshot, AI summaries used, evidence opened, action, rating, comment, outcome |

**Relationships.** `search_events.selected_reading_id` is a foreign key to `readings.id`. AI summaries and
decisions refer to many readings / summaries at once, in a fixed order that matters (context order,
ranking), so they keep **JSON id lists** instead of join tables: one write per event, and the row records
exactly what the user or model saw even if readings are edited later. `readings.break_id` refers to the
curated `data/breaks.json` and is validated in code. **Validation and duplicates:** the app checks
`(source, external_id)` before inserting (a snapshot in the same hour refreshes the row; a duplicate
manual reading returns 409) and the `UNIQUE` constraint backs it up if two requests race. **Shared
across sessions and users:** everything is in the cloud MySQL database, so it survives restarts and every
browser using the app sees the same readings, summaries and recommendations; each browser only gets its
own random id for telemetry and for "this decision is yours" checks.

## Search and Retrieval Design

**Searchable model:** `Reading`. **Fields searched:** `title` (names break and source), `description`
(the readable sentence of what the source said) and the **break name** from `breaks.json` (so "jetty"
finds South Jetty readings). **Filters:** break, source, kind, date from / to; they combine with the
keyword and each other, show as removable chips, and filters without a keyword browse newest first.
`id`, URLs and raw `data_json` are deliberately not searched (they only add false matches).

**Pipeline** (`services/search_service.py`, one SQL query per page):

1. **Query processing:** trim, collapse spaces, casefold, cap at 100 characters, split into tokens.
   No stop-word removal, stemming or synonyms (see Known Limitations).
2. **Retrieve and filter:** every token must appear in title OR description OR break name (AND across
   tokens, OR across fields), plus the filters. LIKE wildcards in user text are escaped; SQLAlchemy
   expressions only, never formatted SQL. Every URL value is whitelisted; bad ones are ignored with a notice.
3. **Rank** ("Best match", computed in SQL): +5 exact title, +3 per token in the title, +1 per token in
   the description, +1 if retrieved in the last 48 h; ties by newest then id so pages never overlap.
   Other sorts: newest, oldest, title A–Z.
4. **Paginate:** 10 per page with `LIMIT/OFFSET`; Previous / Next keep the query, filters and sort.
5. **Display:** four states (before searching, results, **no results** with "remove this filter" chips
   and a fewer-words suggestion, search unavailable with HTTP 503).
6. **Telemetry:** one `search_events` row per search (not per page turn); opening a result records its
   rank. `/search/history` shows the latest 50 and totals.

The same search is the **retrieval step of the AI summary**: "Summarize these results with AI" re-runs
the submitted search on the server and sends its top results, so what the surfer searched is exactly what
the AI may reason over.

## Intelligent Capability

**Capability: summarization of retrieved readings**, with a structured forecast-versus-observation check.
A search for `rincon` returns dozens of one-line readings from ten sources; the summary says in 2 to 4
sentences what they show, whether the forecast **agrees** with the buoy (`forecast_check`: agrees /
disagrees / mixed / not_enough_data), how much to trust it (`confidence`: low / medium / high), what the
readings don't say (`missing_information`), and which reading supports each key point.

**Pipeline** (`routes/insights.py` → `services/ai_service.py`):

```
POST /search/summarize (q, filters, sort, CSRF)
 → search_service.run_search()        retrieve: the top-ranked readings only, re-run on the server
 → ai_prompts.build_context()         bounded: skip old AI summaries and repeats, ≤ 10 readings,
                                       ≤ 300 characters each, escaped, tagged with id/source/kind/time
 → ai_service._call_claude()          Claude Messages API, JSON schema output, 60 s timeout, 2 retries
 → ai_validation.validate_output()    fail closed: rejected / flagged / ok
 → ai_generations row                 output + metadata + telemetry, also for failures
 → /insights/<id>                     summary, cited readings, the readings sent, metadata, JSON, feedback
```

| Requirement | How it is met |
|---|---|
| Uses retrieved application information | Only stored readings returned by the A4 search; never live API data, never the whole table |
| Bounded context | ≤ 10 readings × ≤ 300 characters, plus break profiles; earlier AI output and duplicates excluded |
| Protected credentials | `ANTHROPIC_API_KEY` only from `.env` via `config.py`; no key → "AI summaries are off", no call |
| Validated output | JSON parse, required fields, allowed labels, every cited id in the retrieved set, length limits, no HTML or secrets, every number must appear in the context (else **flagged** with a visible "Check:" note) |
| Fails gracefully | Empty retrieval → no API call; auth, rate limit, timeout, network, API error, refusal, cut-off answer → a friendly message, a `failed` row with the error type, and the readings shown instead |
| Metadata recorded | Model requested and served, prompt version, settings, input reading ids, tokens, latency, request id, status, validation errors, user's "helpful" answer |

Model: `claude-opus-5-5` (set with `ANTHROPIC_MODEL`), effort `medium`, `max_tokens` 4000, server-side
refusal fallback. Generating costs money and writes a row, so it is a **POST with CSRF**, never a link.

## Prompt and Context Strategy

`services/ai_prompts.py`, versioned (`PROMPT_VERSION = "search-summary-v5"`) and stored with every output.

- **Instructions and evidence are separate.** The system prompt holds the rules; the user prompt holds
  the request (search words, filters, current time) and the evidence as quoted data:
  `<record id="176" break="Rincon" source="NOAA NDBC Buoy Page (scraped)" kind="observation"
  retrieved="2026-11-28 19:21 UTC">Observed: … waves 6.9 ft</record>`.
- **Rules in the system prompt:** use only facts inside the records and break profiles; copy numbers
  exactly with units; every key point lists supporting record ids; compare forecasts with observations
  for `forecast_check`; say when readings are from different times or breaks; list what's missing;
  "high" confidence only when recent forecasts and observations agree; **describe the conditions, don't
  tell the surfer whether to go**; plain text only; length limits that match the validator.
- **Prompt injection:** record text is HTML-escaped (a note can't close its tag or add a fake record) and
  the system prompt says record text is data, never instructions. User notes are never logged in full.
- **Break profiles (v4):** each break's orientation and "what it needs / what ruins it" from
  `breaks.json`, marked as reference, never citable as evidence.
- **What is left out and why:** readings beyond the top 10 (cost and noise), raw `data_json` (too long;
  the description has the key values), URLs and internal ids, earlier AI summaries (summarize evidence,
  not past output), repeated readings (they'd look like agreement), anything about the user.
- **Versions:** v2 → v3 stated the `missing_information` limit after 4 of 8 answers were rejected;
  v3 → v4 added break profiles after the instructor's A5 feedback.

## Decision-Support Design

**Decision:** which of the six breaks to surf in one session, and whether it's worth going now.

**Recommendation** (`/decide`, `services/decision_support.py`): for each break, the newest stored reading
per source from the last 48 h and the latest A5 summary from the last 24 h become **factors**:

| Factor | Rule | Points |
|---|---|---|
| Wave height (marine forecast) | inside the size the surfer chose (small 1–3, medium 2–6, big 5–12 ft) | +2, else −2 |
| Swell period | 10 s or more | +1, else −1 |
| Wind (weather forecast) | 12 kt or less ("ignore the wind limit" makes stronger wind score 0) | +2, else −2 |
| NWS alerts | none active | 0, else −3 |
| Forecast vs buoy (A5 summary) | agrees / mixed / disagrees | +1 / 0 / −1 |
| Missing or stale reading | — | 0, shown as "not in saved readings" |

Score ≥ 3 → **Go**, 0 to 2 → **Wait**, below 0 → **Skip**. Breaks are ranked by verdict, score, then
confidence. **Rules decide, the AI describes:** the AI's output shapes the result (forecast check, its
confidence, its key points as evidence, its named gaps), but every verdict can be added up by hand.

| Brief requirement | On the page |
|---|---|
| Clear recommendation | "Go at County Line" with score and confidence; "No break looks worth it right now" if all are Skip |
| Supporting evidence | Factor table with each value, rule, pass/fail and points, each row linking to its reading or AI summary; the AI summary's key points; the break profile |
| At least two alternatives | **Runner-up** (next-best) and **Most certain** (highest confidence of the rest), each with "why", Better / Worse tradeoffs and "Choose this instead" |
| Comparison criteria | All six breaks side by side: verdict, score, forecast waves, buoy (with its observation time), period, wind, alerts, AI forecast check, confidence, supporting readings, data age |
| Uncertainty | High / Medium / Low / Unknown with the reasons in words; never above the AI summary's own confidence; low on stale or missing data, disagreement or no summary; warning box + "Generate an AI summary" button when low |
| User control | Choose the size, ignore the wind limit, accept, reject, pick any break, undo, rate, comment |
| Feedback recording | `decisions` row: shown → evidence opened → decision → outcome |

The page says "Crowdsurf explains; you decide" and "Check the water yourself; conditions change fast".

## Telemetry and Feedback

| Event | Interaction or outcome | Stored in | Shown on |
|---|---|---|---|
| Search performed (query, filters, sort, count, no-result) | interaction | `search_events` | `/search/history`, `/activity` |
| Result opened (reading, rank) | interaction | `search_events.selected_*` | same |
| AI summary requested, with status, tokens, **processing time**, **errors** (`error_type`) | interaction | `ai_generations` | `/insights`, `/activity` |
| "Was this summary helpful?" | outcome of the summary (user judgment) | `ai_generations.helpful` | same |
| Recommendation shown (criteria, recommendation, alternatives, comparison) | interaction | `decisions` | `/decide/history`, `/activity` |
| Evidence opened | interaction | `decisions.viewed_evidence` | same |
| Accepted / rejected / alternative chosen, rating, comment | interaction (decision) | `decisions.action`, `rating`, `comment` | same |
| Went? How was the surf? | **outcome** | `decisions.went`, `outcome_rating` | same |

**Interaction vs. outcome.** Opening a result or accepting a recommendation shows how the app was used;
only the outcome (did the surfer go, how good was it) can show whether the recommendation was right.
`/activity` labels each count so the two are never mixed, and `/decide/history` shows accept rate **by
confidence level** (calibration) next to outcomes. **No personal data:** every row carries only a random
per-browser id kept in the session cookie; no accounts, names, emails, IP addresses or locations.

**How it feeds improvement:** no-result searches show vocabulary gaps; opened ranks show ranking quality;
failure counts and latency show AI reliability and cost; prompt versions let outputs be compared; the full
comparison stored with each decision lets thresholds be re-scored against what surfers chose and how
their sessions went.

## Installation Instructions

**Prerequisites:** Python 3.10+, Git, a CI-Keys MySQL database and SSH key (course "CI Keys SSH
Workaround" handout), an Anthropic API key (AI features), and optionally a RapidAPI key.

1. **Clone**
   ```bash
   git clone <repository-url>
   cd IT401WebIntelligence
   ```
2. **Virtual environment and dependencies**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Configuration:** copy `.env.example` to `.env` and fill in real values (see Environment Variables).
   ```bash
   cp .env.example .env
   ```
4. **Open the SSH tunnel to CI-Keys MySQL** and leave that terminal open (`-N`: CI-Keys has no shell):
   ```bash
   ssh -N -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes \
       -L 127.0.0.1:3307:127.0.0.1:3306 -i ~/.ssh/cikeys -p 22 \
       <CPANEL_USERNAME>@<CIKEYS_SERVER>
   ```
5. **Apply the migrations** (next section), then **load real data**:
   ```bash
   flask acquire-all
   ```

If the `DB_*` variables are missing, the app falls back to a local SQLite file (`instance/`) so it can
still start for development; the submitted app runs on MySQL.

## Environment Variables

All are read in `config.py` with `os.environ.get(...)`; real values live only in `.env` (gitignored).
`.env.example` documents every one with placeholders.

| Variable | Required? | Purpose |
|---|---|---|
| `DB_USERNAME`, `DB_PASSWORD`, `DB_NAME` | yes (MySQL) | CI-Keys MySQL credentials |
| `DB_HOST`, `DB_PORT` | yes / default 3306 | `127.0.0.1` and `3307` through the SSH tunnel |
| `SECRET_KEY` | yes | Signs the session cookie (CSRF tokens, anonymous id) |
| `ANTHROPIC_API_KEY` | for AI | Claude key; without it AI buttons explain they're off and `/decide` still works with low confidence |
| `ANTHROPIC_MODEL` | no (`claude-opus-5-5`) | Claude model id |
| `RAPIDAPI_KEY` | optional | WeatherAPI.com via RapidAPI; without it that one card says unavailable |
| `NWS_USER_AGENT` | recommended | Contact string required by the NWS API policy |
| `EXTERNAL_API_TIMEOUT` | no (10) | Seconds before an external call gives up |
| `PANEL_CACHE_SECONDS` | no (300) | Seconds a break page's live data is reused |
| `FLASK_ENV` | no (`development`) | Selects the config class |
| `FLASK_DEBUG` | no (0) | `1` turns on the Flask debugger while coding; keep 0 for demos and shared use |

The database URL is built with `sqlalchemy.engine.URL.create(...)` (safe for special characters) and is
never printed or logged.

## Migration Instructions

```bash
export FLASK_APP=app.py               # Windows: set FLASK_APP=app.py
flask db upgrade                      # creates or updates all four tables
flask db current                      # should print a7fb9da7b3bd (head)
```

| Revision | Adds |
|---|---|
| `0cab449f5d49` | `readings` with `UNIQUE(source, external_id)` |
| `d4d96c34b5a7` | `search_events` with the foreign key to `readings` |
| `4757c99c2536` | `ai_generations` |
| `a7fb9da7b3bd` | `decisions` |

To change the schema: edit a model, `flask db migrate -m "message"`, **review** the generated file, then
`flask db upgrade`. All four migrations were reviewed and applied to the CI-Keys database, and applied again
from scratch on a fresh SQLite database during the final cleanup. `python scripts/system_check.py` confirms
the database is at the latest revision.

## Running the Application

```bash
python app.py                         # http://127.0.0.1:5000
```

A suggested first run: **Home** (how it works) → **Explore** → a break → "Save this snapshot" →
**Search** `rincon` → "Summarize these results with AI" → "Use it to decide" → accept or choose an
alternative → later report the outcome → **Activity**.

Other commands:

```bash
python -m pytest tests/                          # 229 tests; no network, MySQL or API key needed
python scripts/system_check.py                   # read-only lifecycle check on the real database
python scripts/run_search_eval.py                # A4 precision / recall
python scripts/run_ai_eval.py                    # A5 AI evaluation (calls the API, a few cents)
python scripts/run_decision_eval.py --summarize  # A6 evaluation (fresh summaries, then recommendations)
```

## Screenshots

Captured with headless Chrome from the running app on the real MySQL data. Images are in
`docs/screenshots/`.

| Screenshot | Shows |
|---|---|
| ![Home](docs/screenshots/final-home.png) | **TO CAPTURE (final):** the homepage lifecycle guide with live counts |
| ![Activity](docs/screenshots/final-activity.png) | **TO CAPTURE (final):** `/activity`, interactions vs. outcomes across all four tables |
| ![Explore](docs/screenshots/explore.png) | Explore: the six breaks, filtered by region and wind |
| ![Break page](docs/screenshots/break-detail.png) | Live acquisition on a break page |
| ![Buoy vs forecast](docs/screenshots/break-detail-buoy-comparison.png) | The scraped NDBC buoy observation next to the forecast |
| ![RapidAPI](docs/screenshots/a3-second-opinion.png) | The RapidAPI WeatherAPI.com "second opinion" |
| ![Fallback](docs/screenshots/break-detail-fallback.png) | A source that's down falling back gracefully |
| ![Readings](docs/screenshots/a3-readings-list.png) | Stored readings with provenance and filters |
| ![Validation](docs/screenshots/a3-validation-errors.png) | Server-side validation errors on a manual reading |
| ![Search](docs/screenshots/a4-search-results.png) | Search: `rincon`, ranked, paginated |
| ![Filtered search](docs/screenshots/a4-search-filtered.png) | Filters with removable chips |
| ![No results](docs/screenshots/a4-search-no-results.png) | The no-results state with suggestions |
| ![Search history](docs/screenshots/a4-search-history.png) | Search telemetry |
| ![Summarize](docs/screenshots/a5-search-summarize.png) | "Summarize these results with AI" under a search |
| ![AI summary](docs/screenshots/a5-generated-summary.png) | A generated summary with forecast check, confidence and cited readings |
| ![AI metadata](docs/screenshots/a5-structured-output.png) | Readings sent, generation metadata and validated JSON |
| ![Rejected](docs/screenshots/a5-error-rejected.png) | An answer rejected by validation, with the readings as fallback |
| ![Recommendation](docs/screenshots/a6-recommendation.png) | Recommendation, explanation, factor table with evidence links |
| ![Alternatives](docs/screenshots/a6-alternatives.png) | Two alternatives with tradeoffs |
| ![Comparison](docs/screenshots/a6-comparison.png) | All six breaks compared |
| ![Low confidence](docs/screenshots/a6-low-confidence.png) | Low confidence with its reasons |
| ![Feedback](docs/screenshots/a6-feedback-form.png) | Decision, rating and comment |
| ![Decision history](docs/screenshots/a6-history.png) | Decision telemetry and outcomes |

Screenshots taken before the final cleanup still show the old navigation (with the removed Rewards tab).

## Testing and Evaluation Summary

Full details: **`docs/final_evaluation.md`** (with the approved A4, A5 and A6 evaluations in
`docs/eval_queries.json`, `docs/ai_eval_results.md` and `docs/decision_eval.md`).

**Functional testing.** `python -m pytest tests/` → **229 passed**: acquisition (44, every source's
failure paths), validation and persistence (46), search (37), intelligence (37, Claude mocked, every
API error class), decision support (47), integration (18: every nav link, Activity, homepage, partial
data). A headless crawl of all 48 internal pages found one 500 (the break chart with a missing series),
which was fixed. The end-to-end pass on real data and the failure demonstrations are listed in
`docs/final_evaluation.md` with `scripts/system_check.py` (**TO FILL IN** with the tunnel open).

**Search evaluation** (real data, relevance judged before running, approved):

| Query | P@10 | Recall | Finding |
|---|---|---|---|
| `rincon` | 1.00 | 1.00 | names work, newest first |
| `swell` | 1.00 | 0.39 | missed: buoy readings say "waves" |
| `buoy` | 1.00 | 0.57 | missed: the feed is titled "NDBC" |
| `south jetty tide` | 0.86 | 1.00 | one false positive, ranked last |
| `offshore` | 0.00 | 0.00 | no reading says "offshore" |
| `wave` + filters | 1.00 | 0.50 | missed: feed text is only numbers |

Ranking put a relevant reading first in every query that had one; the weakness is recall (no synonyms).
No-result searches show help and are logged.

**Intelligence evaluation** (8 queries, real data, approved): grounded, accurate, relevant and complete
in all 7 prompt-v3 outputs; consistent across 3 repeats; useful except for thin, single-source searches.
Validation caught a prompt/validator mismatch (v2: 4 of 8 rejected) and its own false positive; both fixed.
5 to 12 s and about 2 to 3 cents per summary.

**Decision-support evaluation** (four criteria sets on real data, approved): explanations can be checked
by hand; alternatives give different kinds of choice; tradeoffs are in plain units; uncertainty was
overclaiming and is now capped at the AI's confidence; user control was used in real use (size changed,
alternative break accepted, 5/5 useful, went, surf 4/5).

**User evaluation** (TO FILL IN after the sessions; protocol and privacy rules in
`docs/user_evaluation.md`):

| User | Task | Problems observed | Feedback received | Improvement made or proposed |
|---|---|---|---|---|
| P1 | Check a forecast; pick a break | TO FILL IN | TO FILL IN | TO FILL IN |
| P2 | Check a forecast; pick a break | TO FILL IN | TO FILL IN | TO FILL IN |

## Security and Ethical Considerations

**Security.**
- **Secrets:** API keys, DB credentials and `SECRET_KEY` only in `.env` (gitignored), read through
  `config.py`. The RapidAPI key goes in a header, never a URL. The repository was reviewed for keys,
  passwords, hosts, usernames and emails on 2026-12-07 (working tree and full git history: only placeholders
  and one fake test value, `sk-ant-123`, which checks that the validator blocks key-like text).
- **Database:** ORM expressions and bound parameters only; LIKE wildcards escaped; the DB URL is never
  logged; the SSH key and cPanel details stay on Brennen's machine.
- **Input:** every query parameter, form field, scraped page and API response is untrusted: whitelisted,
  length-capped, type- and range-checked; bad values give a message, never a 500.
- **Output:** Jinja autoescaping on; model output rendered as plain text, never `|safe`; model output is
  validated before it's shown or stored.
- **Requests:** every create / update / delete, AI generation, decision, undo and outcome is a POST with a
  CSRF token (Flask-WTF); decisions and feedback only from the browser they were shown to. Two documented
  telemetry-only exceptions on GET: opening a search result and opening decision evidence.
- **Errors:** custom 404 / 500 pages, rollback on database errors, details only in the server log; the
  Flask debugger is off unless `FLASK_DEBUG=1`.

**Ethics and trustworthy AI** (NIST AI RMF characteristics, PAIR guidebook):
- **Safe:** surfing has real risk. Alerts weigh heavily, Skip is said plainly, the page tells users to check
  the water themselves, and the footer says Crowdsurf is not a safety service.
- **Explainable and transparent:** rules are on the page; every verdict adds up from its factors; every
  AI claim cites its reading; the readings sent to the model are listed.
- **Accountable:** each recommendation is stored exactly as shown, with the readings and AI summaries behind it.
- **Valid and reliable:** validation fails closed, confidence never exceeds its weakest input, stale data is
  ignored or lowers confidence, and the evaluations changed the system each time.
- **Privacy:** no accounts or personal data; a random id per browser; the comment box asks for no
  personal details; comments never go into a prompt; user tests record no names (P1, P2).
- **Fairness and bias:** the same rules for every break also mean generic thresholds favor breaks whose
  "good" looks average (Rincon wants long-period swell; County Line tolerates wind). Future crowd reports
  could over-represent popular breaks.
- **Human control:** the AI describes; rules recommend; the surfer decides and can override everything.
- **Data sources:** public data used within each provider's terms; attribution on every page; the scraper
  respects robots.txt and identifies itself.

## Known Limitations

- **No ground truth at the break:** forecasts are model values at the break's coordinates, five of the
  six breaks share one NDBC buoy (46053), and the buoy feed can lag by days. There are no surfer reports yet,
  so "crowd-verified" is still the plan, not the data.
- **Keyword search has a vocabulary gap:** no synonyms or stemming ("swell" misses buoy readings that say
  "waves"); ranking weights are hand-set; `LIKE '%word%'` scans the table (fine at hundreds of rows).
- **Generic decision thresholds** (size ranges, 10 s, 12 kt) for every break; ties fall back to file order.
- **AI:** the number check is a heuristic; 5 to 15 s per summary while the user waits; summaries are only
  as complete as the search; alert and water-quality readings hold counts, not text.
- **No rate limiting** on AI generation or forms (each summary costs about 2 to 3 cents).
- **Not deployed publicly:** the app runs locally against the shared cloud MySQL through an SSH tunnel;
  the 5-minute panel cache is per process.
- **Small evaluation:** one reviewer for relevance and AI judgments; a handful of real decisions and the
  user tests below; no measurement of time spent on a page.
- **Times:** tide times are local, everything else is UTC.
- **Leftover A3 data:** three A3-era summaries and example entry #40 are still in `readings` (excluded from
  AI context as `kind="summary"`; #40 can appear in search).

## Future Improvements

- **Surfer reports:** a validated, no-PII survey (wave size, quality, wind, crowd) as the observation the
  forecast check compares against, with rate limiting.
- **Learn from outcomes:** re-fit thresholds per break from the stored comparisons, decisions and outcomes;
  show "surfers accepted 80% of high-confidence Go verdicts".
- **Per-break rules:** preferred size, swell direction and tide per break in `breaks.json`.
- **Better retrieval:** a small synonym list (swell → wave, buoy → ndbc), richer descriptions at
  acquisition, MySQL FULLTEXT once the table grows.
- **Operations:** deploy behind a real web server, schedule `acquire-all` and morning summaries, add
  rate limiting and monitoring of accept rate, calibration and AI failures.

## System Evolution Reflection

> Drafted from the project history with Claude; Brennen reviews and rewrites it in his own words before
> submission.

**What foundation was created in A1?** A Flask app factory with a shared Jinja layout, the Crowdsurf
look, the six breaks as curated JSON reference data, and the Explore page with keyword, region and wind
filters. It was a static catalog, but the layout, routes-call-services structure and `breaks.json`
(coordinates and station ids) carried every later step.

**How did A2 expand the application's information sources?** From a static list to 13 live calls per
break plus a scraped NOAA buoy page: forecasts (Open-Meteo, NWS, WeatherAPI.com via RapidAPI), observations
(NDBC buoy page and feed, CO-OPS water temperature), tides, alerts, storm risk, radar, daylight and water
quality. Every source returns the same `{live, source, data, fetched_at, error}` shape and never raises, so
one failing source can't break the page.

**Why was persistence necessary in A3?** Live data disappears: a buoy reading from this morning is gone
by tonight, and when a source is down there's nothing to show. Saving each result as a `Reading` with its
source, URL and retrieval time (with validation and a duplicate rule) made the data last across sessions,
gave every page a fallback copy, let users add their own observations, and created the collection that
search, AI and decisions all work on.

**How did A4 improve access to stored information?** Readings became findable: keyword search across
title, description and break name, filters, relevance ranking in SQL, pagination, and a no-results state
that helps. Search telemetry and the precision/recall evaluation showed both that ranking worked and where
it didn't (the vocabulary gap). A4's search also became A5's retrieval step.

**What intelligence was added in A5?** A retrieval-augmented, validated summary: the top search results
go to Claude as bounded, escaped context; the answer must be JSON with a forecast-vs-buoy check, a
confidence level, named gaps and a citation for every point; code checks citations and numbers before
anything is shown; every attempt is stored with its model, prompt version, inputs and timing. It turned
ten separate rows into one judgment: is the forecast holding up?

**How did A6 make the intelligence more useful to a person?** A summary describes; a surfer still has to
decide. A6 turned the summaries and readings into Go / Wait / Skip for every break with transparent rules,
the evidence behind each factor, two alternatives with tradeoffs, a comparison of all six, and a
confidence level that never claims more than the AI did, while the surfer sets the criteria, makes the
final choice and reports how it went.

**Which architectural decision had the greatest effect?** Storing every acquired result as one uniform,
provenance-carrying `Reading` row, behind thin routes and one service per job. Because a buoy reading, a
forecast and a surfer's note are all the same kind of record with a `kind`, a time and a source, the same
rows feed the break page's fallback, search, the AI context (where `kind` makes the forecast-vs-observation
check possible and ids make citations checkable) and the decision factors (each linking back to its
reading). Each later assignment reused the layer below instead of rebuilding it.

**What was the most significant limitation?** The lack of ground truth at the breaks themselves.
Forecasts are model values, five of six breaks share one offshore buoy, and there are no surfer reports
yet, so the app can check a forecast against a buoy but not against what surfers actually saw at each
break, which is the core idea of Crowdsurf. A second limitation, keyword search's vocabulary gap, also
limits what the AI sees.

**What would A7 include if four additional weeks were available?** (1) The surfer report survey,
validated and anonymous, with rate limiting, so each break gets its own observations and the forecast
check can compare against people; (2) learning from outcomes: per-break thresholds re-fit from stored
decisions and session ratings, and calibration shown on the page; (3) synonyms in search; (4) deployment
with scheduled acquisition and morning summaries, so the data is fresh before the dawn patrol.

---

## Project Structure

```
IT401WebIntelligence/
├── app.py, config.py, extensions.py   # app factory, error pages, `flask acquire-all`; config from env vars
├── models/        reading.py, search_event.py, ai_generation.py, decision.py
├── routes/        main.py (home, explore, break page, save, activity), readings.py (CRUD),
│                  search.py, insights.py (AI summaries), decide.py (decision support)
├── services/      one file per external source; source_registry.py; forecast_service.py (fan-out, cache);
│                  reading_service.py; search_service.py; ai_service.py, ai_prompts.py, ai_validation.py;
│                  decision_support.py; activity_service.py; breaks_service.py
├── templates/     base.html + one template per page; readings/ (list, detail, form)
├── static/        style.css, logo
├── data/          breaks.json (curated break reference data)
├── migrations/    Flask-Migrate (four reviewed revisions)
├── scripts/       system_check.py, run_search_eval.py, run_ai_eval.py, run_decision_eval.py
├── docs/          final_evaluation.md, user_evaluation.md, presentation_outline.md, A4–A6 evaluations,
│                  A6writeup.md, screenshots/
└── tests/         pytest (229 tests), fixtures/ (saved HTML for the scraper)
```

## AI Usage

Claude (Claude Code) was used as a pair programmer throughout: drafting services, templates and tests
from Brennen's design decisions, running tests and evaluations, and drafting documentation. Brennen set
the goals, reviewed plans and diffs, approved every evaluation judgment before it was reported, and ran the
user tests. In the final project Claude audited the app for integration gaps (navigation order, broken
links, the placeholder rewards page, the debugger default), built the homepage walkthrough and Activity
page, added `scripts/system_check.py`, and drafted this README, the evaluation documents and the
presentation outline.
