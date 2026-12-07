# Project: IT401 Web Intelligence App (Crowdsurf)

## ALWAYS:
  - Say my name (Brennen) in every response you provide

Flask "intelligent information system" built from the IT401 course template
(bpthoms/it401_project_template). It grows across the semester:
A1 foundation, A2 external acquisition, A3 persistence, A4 search,
**A5 intelligence (next)**, A6 decision support, then the final project.

## Project concept: Crowdsurf
A crowd-verified surf forecast and session planner for Ventura and Santa Barbara
county breaks. It combines live marine/weather data with short eyewitness
reports from surfers, checks the forecast against what people actually see, and
helps the user decide whether to surf a break (Go / Wait / Skip or switch).

Live sources (13 calls per break): Open-Meteo (marine + weather), NOAA NWS (forecast +
alerts), NOAA CO-OPS (tides, tide curve, water temp), NOAA SPC (via Iowa Mesonet),
RainViewer, NOAA NDBC realtime feed + the scraped NDBC buoy page, USNO sun/moon,
CA Beach Watch, and RapidAPI WeatherAPI.com (needs `RAPIDAPI_KEY`; free plan has no swell).
AI: Claude API (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`).

Core entities:
- **Break**: curated reference data in `data/breaks.json` (coords + station IDs).
- **Reading / record** (A3): acquired forecast or buoy data, persisted in MySQL
  with provenance (source, source URL, retrieved date). The A3 required fields
  are: primary key, title/name, description, source, source URL, retrieved date,
  created date. Extra fields must be justified in the README.
- **SearchEvent** (A4): one row per search (query, filters, sort, result count, anonymous
  session id, clicked reading and rank). Feeds later intelligence and ranking.
- **Survey report** (not built yet; candidate for A5/A6): break_id, timestamp, wave size, quality,
  wind, crowd. Open user input. Validate everything, collect no PII.

## Stack
- Python 3 + Flask (app factory), Jinja2, Foundation CSS (CDN), Chart.js (CDN)
- `requests` + BeautifulSoup for the NDBC scrape
- **Flask-SQLAlchemy + Flask-Migrate + PyMySQL + cloud MySQL (CI-Keys)**
- `python-dotenv` (`.env` loaded in `app.py` before `config.py` is imported)
- pytest. Tests use an in-memory SQLite `TestConfig`, never the live MySQL.

## Project structure (as of A4; A5 starts from here)
```
app.py              # create_app() factory
config.py           # Config + TestConfig (builds the DB URL from env vars)
extensions.py       # db = SQLAlchemy(); migrate = Migrate()
models/             # reading.py, search_event.py (A4 telemetry)
routes/             # main.py, readings.py (CRUD), search.py (A4: /search, /search/history)
services/           # one file per external source, reading_service (persistence),
                    # search_service (A4: query processing, filters, ranking, telemetry),
                    # ai_service (grounded Claude summary, built early in A3; A5 starts here)
scripts/            # run_search_eval.py (A4 evaluation; real DB, never in pytest)
migrations/         # Flask-Migrate output, committed
templates/ static/ data/ tests/ docs/
```

## Common commands
```bash
source .venv/bin/activate              # or call .venv/bin/python directly (no `python` on PATH)
pip install -r requirements.txt
python app.py                         # http://127.0.0.1:5000
python -m pytest tests/
flask acquire-all                     # save a snapshot of every break (needs the tunnel)
python scripts/run_search_eval.py     # A4 precision/recall on real data (needs the tunnel)
flask db init                         # once per project
flask db migrate -m "message"         # generate a migration, then REVIEW it
flask db upgrade                      # apply it
```
The CI-Keys MySQL server is only reachable through an SSH tunnel that Brennen
opens on his own machine (see `.claude/rules/database.md`). Never try to read
his SSH key or open the tunnel yourself.

## How Claude should work here
- Read `.claude/rules/*.md` before writing code. Course material is in
  `.claude/course-material.md`: read the relevant module section on demand.
- Keep routes thin: parse request, call a service, render a template.
- New pages extend `templates/base.html`.
- Before finishing any change: run the app and run `pytest`. Report exactly what
  you ran and the result.
- Brennen is a student: explain non-obvious changes in plain language (what
  changed and why). He must be able to explain every line in a lab write-up.
  Use the course's Codex pattern: explain the goal, inspect first, make a plan,
  implement, test, review the diff, then commit.
- Never commit `.venv/`, `.env`, API keys, DB credentials, or SSH keys.
- Small commits on the assignment branch (`brennenmeixner-it401-a6`; earlier assignments are submitted
  from their own branches, e.g. `brennenmeixner-it401-a5`, so never commit A6 work there).
- Keep a short list of what AI helped with, in case an AI-usage reflection is required.
- Make design choices yourself by rubric fit, efficiency and user-friendliness; don't run
  rounds of questions. Ask only for decisions that are truly Brennen's.
- Never invent results. Evaluation judgments (what counts as relevant, correct or useful)
  are Brennen's: Claude may draft them, Brennen reviews and approves before the run, and the
  README says so.

## Assignment deliverables pattern (A4 set it; expect the same for A5)
- A new branch `brennenmeixner-it401-aN` off the previous one.
- README rewritten in the brief's section order, with real results and screenshots.
- A PDF that shows every required element (`docs/Crowdsurf-AN-Submission.pdf`).
- Screenshots: with the tunnel open, run the app and capture with headless Chrome
  (`google-chrome --headless=new --window-size=1280,H --screenshot=docs/screenshots/aN-*.png URL`),
  then open each image and check that no `.env`, username or host is visible.

## Build order (match assignments; do not skip ahead)
1. **A1 (done):** homepage, base layout, `/explore`, JSON store, filter.
2. **A2 (done):** live APIs + NDBC scrape on `/break/<id>`, `live: True/False` shape.
3. **A3 (done):** MySQL via Flask-SQLAlchemy, `Reading` model, CRUD, validation,
   duplicate handling, README per the A3 spec.
4. **A4 (done; submitted from `brennenmeixner-it401-a4`):** `/search` over stored readings only (never external calls):
   Retrieve → Filter → Rank → Paginate → Display in one SQL query. Keyword search
   (AND across tokens, OR across title/description/break name), filters (break,
   source, kind, date range), sort + SQL relevance score, 10 per page, four page
   states, `SearchEvent` telemetry + `/search/history`, error handling, and a
   precision/recall evaluation on real data (Brennen approves the relevant records).
5. **A5 (next, Module 7, Hulten 13 to 15):** information analysis and intelligence
   generation. **Wait for Brennen to paste the A5 brief before building.** From the term
   project: the capability must use *retrieved application information* (now possible
   through `search_service`), build **bounded context**, protect the API key, **validate the
   output**, fail gracefully, and record model / prompt / generation metadata. Evaluate it
   on groundedness, accuracy, relevance, completeness, consistency, usefulness.
   Starting point: `services/ai_service.py` already does a grounded per-break summary
   (bounded context, number check, metadata in `data_json`, mocked tests). Likely A5 work:
   feed search results into it (retrieval-augmented), telemetry for intelligent-feature use
   and processing time, an evaluation of real outputs.
6. **A6 (in progress on `brennenmeixner-it401-a6`):** `/decide` decision support (Go / Wait / Skip from
   stated rules over stored readings + the A5 summary per break, alternatives, comparison, confidence
   capped at the AI's own, `decisions` telemetry + outcomes). Prompt v4 adds break profiles.
7. **Final project (in progress on `brennenmeixner-it401-a6`):** integration and cleanup done (rewards mock-up
   removed, homepage lifecycle guide, `/activity` telemetry overview, next-step links, debugger opt-in via
   `FLASK_DEBUG`), `scripts/system_check.py`, final README, `docs/final_evaluation.md`,
   `docs/user_evaluation.md` (Brennen runs 2+ test users; no PII), `docs/presentation_outline.md`.
   Still Brennen's: system check + screenshots with the tunnel, the user tests, the recording.

If asked to build something from a later step, say which step it belongs to and
confirm with Brennen first.
