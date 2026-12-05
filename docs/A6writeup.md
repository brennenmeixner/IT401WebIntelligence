# Crowdsurf: Write-up of the Web Intelligence Application (through A6)

**Student:** Brennen Meixner · **Course:** IT401 Web Intelligence · **Assignment:** A6, Intelligence System Support
**Branch:** `brennenmeixner-it401-a6` · **Date:** 2026-12-05

---

## 1. What Crowdsurf is

Crowdsurf is a surf-conditions and decision-support web app for six breaks in Ventura and Santa Barbara
counties: **South Jetty, Oxnard Shores, Emma Wood, County Line, Oil Piers and Rincon**.

Surf forecasts are model output, and what a surfer finds at the beach often differs. Crowdsurf collects
live forecasts and real buoy observations, stores them, makes them searchable, has an AI summarize what
the records say (including whether the forecast agrees with the buoy), and now turns that into a
recommendation: **which break to surf, and Go, Wait or Skip**, with the evidence, alternatives and
confidence a surfer needs to decide for themselves.

**Decision problem:** "I have one session. Which break should I surf, and is it worth going now?"
**Primary user:** a local surfer who knows what size they want but doesn't want to read dozens of buoy,
forecast, tide and alert records across six breaks.
**Other users:** newer surfers who want plain-language context, and contributors who record what they saw.

![Homepage](screenshots/homepage.png)
*The homepage and shared layout (A1).*

---

## 2. How it grew (A1 to A6)

Each assignment added one layer and kept the earlier ones working.

| Step | Layer | What it added |
|---|---|---|
| A1 | Foundation | Flask app factory, shared layout, homepage, Explore page with filters over `data/breaks.json` |
| A2 | Acquisition | 13 live API calls per break (Open-Meteo, NOAA NWS / CO-OPS / SPC / NDBC, RainViewer, USNO, CA Beach Watch, RapidAPI WeatherAPI.com) plus a scraped NDBC buoy page |
| A3 | Persistence | Cloud MySQL (CI-Keys) via Flask-SQLAlchemy and Flask-Migrate; the `Reading` model with provenance; web CRUD; validation and duplicate handling; `flask acquire-all` |
| A4 | Retrieval | `/search` over stored readings: keywords, filters, sorting, SQL relevance ranking, pagination, search telemetry |
| A5 | Intelligence | A retrieval-augmented AI summary (Claude) of search results, with structured output, validation, citations and stored metadata |
| A6 | Decision support | `/decide`: recommendation, explanation, alternatives, comparison, confidence, decisions and outcomes |

The whole flow, information to intelligence to decision support (course slide 22):

```
Acquire (A2) ──► Store (A3) ──► Retrieve (A4) ──► Generate intelligence (A5) ──► Decide (A6) ──► Feedback
 13 APIs +        MySQL           /search,          Claude summary per          /decide          decisions,
 1 scrape         readings        rankings          search or break             Go/Wait/Skip     outcomes
                                                                                                    │
                    ◄────────────────── telemetry improves rules, prompts, thresholds ◄─────────────┘
```

---

## 3. Architecture

**Stack:** Python 3, Flask (app factory), Jinja2, Foundation CSS, Flask-SQLAlchemy, Flask-Migrate, PyMySQL,
cloud MySQL (reached through an SSH tunnel), Flask-WTF (CSRF), `requests` + BeautifulSoup, the official
`anthropic` Python SDK, pytest.

**Organization:** routes stay thin (parse the request, call a service, render). All logic lives in
services, tables in models. Retrieval, intelligence and decision support are separate modules, as the A6
brief asks.

| Layer | Files |
|---|---|
| Routes | `routes/main.py` (home, explore, break pages), `routes/readings.py` (CRUD), `routes/search.py` (A4), `routes/insights.py` (A5), `routes/decide.py` (A6) |
| Retrieval | `services/search_service.py` (A4 search), `services/reading_service.py` (stored readings, persistence) |
| Intelligence | `services/ai_service.py` (orchestration), `services/ai_prompts.py` (prompt, schema, context), `services/ai_validation.py` (output checks) |
| Decision support | `services/decision_support.py` (scoring, confidence, alternatives, tradeoffs, decision telemetry) |
| Acquisition | one `*_service.py` per external source, `services/forecast_service.py` (parallel fan-out) |
| Models | `Reading` (A3), `SearchEvent` (A4), `AiGeneration` (A5), `Decision` (A6) |
| Templates | every page extends `base.html`; `decide.html`, `decide_history.html` are new in A6 |

**Database tables (MySQL, all created by reviewed migrations):**

| Table | Holds |
|---|---|
| `readings` | Every stored forecast, observation and surfer note, with provenance (source, URL, retrieved time) |
| `search_events` | One row per search (query, filters, result count, clicked result) |
| `ai_generations` | One row per AI summary attempt: output, input reading ids, model, prompt version, tokens, latency, status, feedback |
| `decisions` | One row per recommendation shown: criteria, recommendation, alternatives, the full comparison, AI summary ids, then the user's decision, rating, comment and outcome |

---

## 4. Information acquisition and persistence (A2, A3)

A break page calls 13 sources in parallel and shows each one with a `live` flag, so a source that is down
falls back to its last stored copy instead of breaking the page. "Save this snapshot" (or `flask
acquire-all` for all six breaks) stores each source as a `Reading` with its provenance. A duplicate rule
(one reading per break, source and hour) is enforced both in code and by a database unique constraint.

![Break page](screenshots/break-detail.png)
*A break page with live data from many sources (A2).*

![Readings list](screenshots/a3-readings-list.png)
*Stored readings with CRUD (A3). Users can also add their own notes, validated on the server.*

**Fixed in A6:** Open-Meteo returns hourly values starting at local midnight, and the stored
descriptions said "Next hour" while actually using the midnight value. A shared helper, `hourly_at()`,
now reads the hour the data was retrieved, for the stored descriptions and for decision support.

---

## 5. Search and retrieval (A4)

`/search` searches stored readings only, never live APIs: keywords (every word must match the title,
description or break name), filters (break, source, kind, date range), four sort orders, a SQL relevance
score, 10 results per page, and telemetry for every search and click.

![Search results](screenshots/a4-search-results.png)
*Keyword search over stored readings (A4).*

This search is the retrieval step for the AI in A5.

---

## 6. Intelligence generation (A5, updated in A6)

**Capability:** summarization of retrieved records, with a structured check of whether the forecast
agrees with what the buoys observed.

**Retrieval-augmented flow:** the user clicks "Summarize these results with AI" → the server re-runs the
A4 search → it builds a bounded context (top 10 records, each at most 300 characters, HTML-escaped inside
`<record id break source kind retrieved>` tags) → it calls Claude (`claude-opus-5-5`, Messages API, JSON
schema output) → it validates the answer → it stores one `ai_generations` row → it shows the result.

**Structured output:** `summary`, `key_points` (each citing record ids), `forecast_check` (agrees /
disagrees / mixed / not_enough_data), `confidence` (low / medium / high), `missing_information`.

**Validation (fails closed):** valid JSON, required fields, allowed labels, cited ids must be among the
retrieved records, length limits, no HTML or secrets, and every number must appear in the records.
Outcomes: **ok** (shown), **flagged** (shown with a warning about unsupported numbers), **rejected**
(not shown; the records are listed instead), **failed** (API error, refusal or cut-off, with a friendly
message).

![Generated summary](screenshots/a5-generated-summary.png)
*A validated AI summary: forecast check, confidence, key points linked to their records, and what the
records don't say (A5).*

![Stored output and metadata](screenshots/a5-structured-output.png)
*Every summary is stored with the records sent, the model, prompt version, settings, tokens, time and the
validated JSON (A5).*

**Prompt v4 (A6), from the instructor's A5 feedback** ("think about what additional content you can use
to enhance those summaries"): each summary now also receives the **break profile** from `data/breaks.json`:
which way the break faces, what it needs and what ruins it (for example South Jetty: "Wind is the whole
story — anything over 12kt onshore and it's gone"). The system prompt treats the profile as reference,
never as a citable record. The effect is visible in the real v4 summaries:

> Oil Piers (#22): "The profile says Oil Piers faces SW and is best with a light offshore wind, and this
> light WSW wind is not offshore."
>
> South Jetty (#18): wind is "well under the 12kt onshore limit the break profile names for this SW-facing spot."

---

## 7. Decision support (A6)

### 7.1 The decision interface

The **Decide** tab (`/decide`) answers the five questions on slide 22: what is recommended, why, what
evidence, what alternatives, and how confident.

![Recommendation](screenshots/a6-recommendation.png)
*The recommendation: the user's criteria, "Go County Line" with confidence medium, a plain-language
explanation, the factor table with links to the evidence, and the A5 summary it rests on.*

- **Primary recommendation:** one break with a verdict: **Go** (score 3 or more), **Wait** (0 to 2) or
  **Skip** (below 0). If every break is a Skip, the page says so and shows the least bad option.
- **User criteria:** the size wanted (small 1-3 ft, medium 2-6 ft, big 5-12 ft) and "ignore the wind
  limit". Changing them re-ranks the breaks.
- **No API call on page load:** the page reuses the latest A5 summary of each break (last 24 h). Where one
  is missing, a "Generate an AI summary" button runs the A5 pipeline and returns to a fresh recommendation.

### 7.2 Explaining the recommendation

Every recommendation answers the brief's three questions.

**Why was it recommended?** A sentence built from the factors, following slide 12's pattern:

> "Go at County Line. For it: 3.3 ft is inside your 2-6 ft range. 11 s is long enough for clean, powerful
> waves. 5 kt is light enough. No active alerts. The AI summary found the forecast agrees with
> observations. Based on 12 stored record(s) and AI summary #21. Confidence medium because the AI summary
> rated its confidence medium (top gap it names: No swell forecast (wave height, period or direction) to
> compare with the buoy)."

**Which retrieved information supports it?** Each factor row links to the stored reading it came from, the
forecast check links to the A5 summary, and the summary's key points link to their cited records. Opening
a record is recorded as "evidence viewed".

**Which factors influenced it?** The scoring rules, shown on the page under "How this works":

| Factor | Source | Rule | Points |
|---|---|---|---|
| Wave height | Open-Meteo marine forecast for the break | inside the chosen size range | +2, else −2 |
| Swell period | marine forecast | 10 s or more | +1, else −1 |
| Wind | Open-Meteo weather forecast | 12 kt or less | +2, else −2 (with "ignore the wind limit", over 12 kt scores 0) |
| NWS alerts | NWS alerts | none active | 0, else −3 |
| Forecast vs buoy | the A5 summary's `forecast_check` | agrees | +1 agrees, 0 mixed, −1 disagrees |
| Missing reading | — | none, or older than 48 h | 0, shown as "not in records" |

**Strategy:** the AI *describes* and transparent rules *decide*. A verdict can be checked by adding up the
points, and the AI still shapes it through its forecast check, its confidence and the evidence shown.

### 7.3 Alternatives and tradeoffs

![Alternatives](screenshots/a6-alternatives.png)
*Two alternatives, why each was chosen, and what each does better and worse than the recommendation.*

- **Runner-up:** the next-highest ranked break (by verdict, then score, then confidence).
- **Most certain:** of the remaining breaks, the one with the highest confidence, for a surfer who prefers
  a surer read over a higher score.
- Each card lists **Better** and **Worse**, for example "lighter wind (4 kt vs 5 kt); waves closer to your
  size (4.5 ft vs 3.3 ft)" against "shorter period (10 s vs 11 s); more alerts (1 vs 0); lower score (3 vs
  6)", plus "Why Go?" and a "Choose this instead" button.

### 7.4 Comparison view

![Comparison](screenshots/a6-comparison.png)
*All six breaks side by side, with the scoring and confidence rules underneath.*

Columns: rank, verdict, score, forecast waves, buoy observation (with its own observation time), period,
wind, alerts, the AI forecast check, confidence, number of supporting records, and data age. These are the
criteria a surfer actually weighs; score and confidence are never shown on their own.

### 7.5 Confidence and uncertainty

Confidence describes the **evidence**, not the surf, and is always shown with its reason in words.

| Level | When |
|---|---|
| **Unknown** | no wave or wind readings for the break: no verdict, never recommended |
| **Low** | any of: no A5 summary in the last 24 h; the summary rated itself low; forecast and buoy disagree; readings over 12 h old; 2 or more factors missing |
| **High** | all of: the A5 summary itself is high; forecast agrees; readings 3 h old or less; nothing missing; the summary passed the number check |
| **Medium** | everything else |

**The key rule:** a recommendation is never more confident than the AI summary behind it. A low-confidence
recommendation gets a warning box ("Treat this as a rough pointer, not an answer") with a button to
generate the missing summary.

![Low confidence](screenshots/a6-low-confidence.png)
*A low-confidence recommendation: the reason ("no AI summary of this break in the last 24 h") and the
button to fix it.*

**Limitations:** these are rules, not probabilities; the AI's own confidence is a model judgment; five
breaks share buoy data; and a reading saved today can contain a buoy row from days ago, which is why the
buoy time is shown.

### 7.6 Capturing decisions and feedback

![Feedback](screenshots/a6-feedback-form.png)
*The decision form: an optional usefulness rating and comment, then accept, reject, or choose another break.*

The user can **accept**, **reject**, or **choose another break**, give an optional **1-5 usefulness rating**
and **comment** (500 characters at most, no personal details, displayed escaped), **undo** the decision,
and later report the **outcome**: "Did you go? How was it?" All of these are POST requests with a CSRF
token, accepted only from the browser the recommendation was shown to.

### 7.7 Decision telemetry

Each recommendation shown creates one `decisions` row (slide 17's loop):

| Stage | Stored |
|---|---|
| Show | time, anonymous session id, criteria, recommended break, verdict, score, confidence, alternatives with tradeoffs, the full comparison as shown (factors and reading ids), the A5 summary ids |
| Observe | whether the user opened the evidence |
| Record | accepted / rejected / alternative, the chosen break and its rank, rating, comment, decision time |
| Outcome | went or not, surf rating, outcome time |

![Decision history](screenshots/a6-history.png)
*`/decide/history` after real use: decision #18 accepted (Go Oil Piers), 5/5 useful, went, surf 4/5.
Rows #1 to #16 are test, evaluation and screenshot runs (shown, never decided).*

**How this improves future recommendations:** re-score the wind and size thresholds against what surfers
accepted, using the exact values they saw (`options_json`); check calibration (high-confidence
recommendations should be accepted more often and rate better); find breaks where the generic rules fail;
judge prompt versions by the decisions they led to (`generation_ids`); and see whether Runner-up or Most
certain gets chosen more.

### 7.8 Workflow

```
User Request          opens /decide or changes the criteria
     ▼
Retrieve              newest stored reading per source, per break, last 48 h
     ▼
Generate Intelligence the A5 summary of each break (or a button to make one)
     ▼
Explain               factors → score → Go / Wait / Skip; confidence and reasons; explanation sentence
     ▼
Present Alternatives  ranking, Runner-up, Most certain, tradeoffs, comparison of all six
     ▼
Log "shown"           decisions row; redirect to /decide/<id> so a reload isn't logged twice
     ▼
User Decision         accept / reject / choose another, rating, comment, undo
     ▼
Record Feedback       decision saved; outcome later; /decide/history
```

---

## 8. Reliability and security

**Graceful failure (each case has an automated test):**

| Situation | Behavior |
|---|---|
| No recommendation available | "No recommendation available" and a link to save a snapshot |
| Low confidence | Warning box with reasons and a button to generate the missing summary |
| Missing evidence | Factor shown as "not in records", scores 0, lowers confidence |
| Only one break with data | Recommendation shown; "nothing to compare it with yet" |
| No feedback given | Every feedback field is optional |
| AI service unavailable or no key | Page still works from the measured readings with low confidence and a notice |
| Database down | Friendly 503 page; if only saving the telemetry fails, the recommendation is still shown |
| Invalid input or another browser's decision | Friendly message, nothing saved |
| A5 API errors (auth, rate limit, timeout, connection, refusal, cut-off) | Friendly message, stored as a failed attempt |

**Security:**
- The API key and database credentials come only from `.env` (gitignored).
- Every state change is a POST with CSRF.
- Model and user text is escaped (never `|safe`).
- Record text and break profiles are treated as data, not instructions (prompt-injection defense).
- The ORM is used for all queries.
- There are no accounts and no personal data; the session id is a random UUID.
- Full prompts are not logged.

---

## 9. Evaluation

Judgments were drafted by Claude from the stored outputs and **reviewed and approved by Brennen
(2026-12-05)**. Details: `docs/ai_eval_results.md` (A5) and `docs/decision_eval.md` (A6).

**A5, AI summaries (8 queries on real data):**
- Round 1 (prompt v2): 4 of 8 answers were rejected because the prompt never stated a list limit the
  validator enforced. Fixed in prompt v3.
- Round 2 (prompt v3): 5 ok, 2 flagged, 0 rejected. One flag was a false positive ("11-12 s" read as −12),
  which led to a fix in the number check.
- Consistency: the same search, run 3 times, gave the same records, labels and facts.
- Speed and cost: 5 to 12 s and about 2 to 3 cents per summary.

**A6, decision support (real data, 2026-12-05, 247 readings, six fresh prompt-v4 summaries, all `ok`):**

| Criteria | Recommendation | Judgment |
|---|---|---|
| medium (2-6 ft) | Go County Line, medium | Useful, understandable, appropriate trust, sensible: the only break with no alert, a current buoy reading and the longest period |
| small (1-3 ft) | Wait County Line | Useful: nothing fits 1-3 ft, and it says so instead of forcing a Go |
| big (5-12 ft) | Go Oil Piers, medium | Partial: sensible but on the range edge (5.0 ft), with 1 alert shown under "Against it" |
| medium, wind ignored | Go County Line | Correct: wind was light everywhere, so nothing changes |

User control and reliability passed (covered by tests).

**What the evaluation changed:**
1. "Ignore the wind limit" was lowering every score. Now it only stops strong wind from counting against
   a break.
2. Confidence overclaimed: it showed **high** while the AI summaries said **medium** and that the buoy wave
   reading was four days old. Confidence is now capped at the AI's own.
3. A four-day-old buoy value looked current, so its observation time is now shown.

**Real use (user test, 2026-12-05):** copied from the `decisions` table.

| # | Criteria | Recommended | What Brennen did | Usefulness | Outcome |
|---|---|---|---|---|---|
| 17 | medium | Go County Line (medium) | changed the size instead of deciding | — | — |
| 18 | big | Go Oil Piers (medium) | **accepted** | **5/5** | **went, surf 4/5** |

- **User control mattered:** the first recommendation didn't fit what Brennen wanted, so he changed the
  criteria rather than rejecting, and accepted the re-ranked result nine seconds later.
- **Decided from the page itself:** he didn't open the evidence links.
- **Usefulness 5/5 against a surf rating of 4/5:** the kind of gap the separate outcome field exists to
  capture.
- **Limits:** one user (the developer) and one decision, with the outcome entered right after deciding.
  The test shows the full loop works on real data, not that the recommendations are reliable in general,
  and calibration (accept rate by confidence) needs many more decisions.

**Testing:** 222 automated pytest tests use in-memory SQLite, mocked network calls and a mocked Claude, and
cover every route and every reliability case.

---

## 10. Trustworthy AI and ethics

Checked against the NIST AI RMF (slide 19) and the Google PAIR guidebook (slide 10):
- **Safe:** NWS alerts weigh heavily, Skip is stated plainly, and the page says "Check the water yourself;
  conditions change fast". Crowdsurf never claims a break is safe.
- **Explainable and transparent:** every verdict can be recomputed from the factor table, the rules are
  printed on the page, and the sources are one click away.
- **Accountable:** each recommendation is stored as it was shown, with its evidence and AI summary ids.
- **Valid and reliable:** confidence is calibrated, stale data is ignored or lowers confidence, and the app
  fails gracefully and is tested.
- **Privacy:** no accounts, names or locations, and comments never go into a prompt.
- **Fairness:** the same rules apply to every break, which also favors breaks whose "good" looks average;
  per-break rules are future work.
- **Human control:** criteria, reject, choose another break, undo. The AI never decides alone.

---

## 11. Limitations

- Thresholds are the same for every break; only the profile text is per break.
- Equal scores fall back to file order, and "Most certain" is weak when all options share one confidence.
- Wave and wind values are model forecasts at each break's coordinates; most breaks share one buoy, and
  the NDBC feed can lag by days.
- The A5 summary uses at most 10 records, so its "agrees" can rest on wind alone.
- Telemetry is stored and shown, but nothing adjusts the rules automatically yet.
- No rate limiting on AI generation; summaries take 10 to 15 s.
- The evaluation is small: one real user and one decision so far.

---

## 12. Future work

- **Learn from feedback:** re-fit thresholds per break from decisions and outcomes, and show calibration on
  the page.
- **Per-break rules:** preferred size, swell direction and tide for each break, used by both the scoring
  and the prompt.
- **Surfer reports:** a validated, no-PII survey (size, quality, wind, crowd) as the crowd-verified
  observations the app is named for.
- **Outcomes as AI context:** "the last 3 sessions at Rincon on similar readings were rated 4/5".
- **Trends and timing:** building or dropping swell, and recommendations for a chosen time of day.
- **After deployment:** scheduled data collection, refreshed summaries before dawn, rate limiting, and
  monitoring accept rate and calibration over time.

---

## 13. How to run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # DB_*, SECRET_KEY, NWS_USER_AGENT, ANTHROPIC_API_KEY
# open the SSH tunnel to CI-Keys MySQL (see README), then:
flask db upgrade                # readings, search_events, ai_generations, decisions
flask acquire-all               # store a fresh snapshot of every break
python app.py                   # http://127.0.0.1:5000 → Decide
python -m pytest tests/         # 222 tests, no network or database needed
python scripts/run_decision_eval.py --summarize   # reproduce the A6 evaluation (a few cents)
```

---

## 14. AI usage

Claude Code helped plan and implement the code, tests and migrations from A3 to A6, ran the evaluations
on real data, drafted the evaluation judgments, took the screenshots, and wrote the README and this
write-up. Brennen set the requirements and design direction, ran the database tunnel, reviewed the work,
approved the evaluation judgments, and owns the submission. Inside the app, Claude (`claude-opus-5-5`)
generates the per-break summaries; the recommendation itself comes from transparent rules.
