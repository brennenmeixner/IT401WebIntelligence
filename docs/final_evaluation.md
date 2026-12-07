# Final evaluation of the integrated system

What was evaluated, how, and what changed because of it. Sections marked **TO FILL IN** need a run on
the real MySQL data (SSH tunnel open) or a real user; nothing in them is a result yet.
Earlier, approved evaluations are summarized here and kept in full in `docs/ai_eval_results.md` (A5),
`docs/decision_eval.md` (A6) and `docs/eval_queries.json` (A4).

## 1. Functional testing



### Link and page check (2026-12-07)

A headless-browser crawl started at `/` and followed every internal link (48 pages: home, explore, six
break pages, readings list/detail/edit/new, search and history, AI summaries, decide and history,
activity). It ran on a local SQLite copy with a few hand-made readings, because this check ran where the
external APIs and the CI-Keys database can't be reached. **Found and fixed:** the break page's chart
failed (500) when a marine result had no swell series; it now shows an empty line. Re-run: 48 pages,
0 errors, 0 tracebacks. With every external source unreachable, each break page showed "unavailable" or
the saved copy for every source, and `flask acquire-all` reported "Skipped (unavailable)" instead of failing.

### End-to-end run on real data (TO FILL IN, Brennen)

# Crowdsurf system check

## Persist (database and migrations)
- [x] Database reachable: mysql
- [x] Migrations at the latest version: database a7fb9da7b3bd, code a7fb9da7b3bd

## Acquire (stored readings by source)
| Source | Readings | Newest retrieved (UTC) |
|---|---|---|
| NOAA NWS Forecast | 22 | 2026-12-05 22:39 |
| NOAA CO-OPS Tide Curve | 22 | 2026-12-05 22:39 |
| NOAA NDBC Realtime Feed | 22 | 2026-12-05 22:39 |
| CA Beach Watch Advisories | 22 | 2026-12-05 22:39 |
| Open-Meteo Marine | 22 | 2026-12-05 22:39 |
| NOAA NWS Alerts | 22 | 2026-12-05 22:39 |
| NOAA SPC Convective Outlook | 22 | 2026-12-05 22:39 |
| Open-Meteo Weather | 22 | 2026-12-05 22:39 |
| NOAA CO-OPS Tide Predictions | 22 | 2026-12-05 22:39 |
| NOAA NDBC Buoy Page (scraped) | 22 | 2026-12-05 22:39 |
| WeatherAPI.com Marine (RapidAPI) | 10 | 2026-12-05 22:39 |
| USNO Sun & Moon | 10 | 2026-12-05 22:39 |
| NOAA CO-OPS Water Temperature | 3 | 2026-12-05 22:39 |
| Claude AI summary | 3 | 2026-11-02 05:15 |
| Crowdsurf user entry | 1 | 2026-11-02 00:30 |
- [x] Readings stored: 247
- [x] RapidAPI source stored
- [x] Scraped NDBC page stored

## Retrieve (representative searches)
| Query | Filters | Results | Top 5 ids | State |
|---|---|---|---|---|
| `rincon` | - | 46 | [251, 250, 249, 246, 242] | results |
| `swell` | - | 25 | [240, 228, 215, 203, 191] | results |
| `buoy` | - | 25 | [247, 235, 223, 210, 198] | results |
| `south jetty tide` | - | 11 | [184, 183, 123, 62, 47] | results |
| `(none)` | {'break_id': 'county-line', 'kind': 'observation'} | 15 | [227, 224, 223, 221, 218] | results |
| `tsunami` | - | 0 | [] | empty |

## Generate intelligence (ai_generations)
- [x] AI summaries stored: 23 attempts, by status {'flagged': 3, 'ok': 16, 'rejected': 4}
- prompt versions: search-summary-v2 (8), search-summary-v3 (9), search-summary-v4 (6)
- average time: 9.4 s; helpful: 0 of 0 rated

## Support a decision (built now from stored data, not saved)
- [x] Recommendation available: ok
- Go at County Line, score 5, confidence low
- alternatives: Runner-up: South Jetty, Most certain: Oxnard Shores

## Capture feedback and outcomes (decisions)
- shown 18, decided 1 {'accepted': 1}, evidence opened 0
- outcomes: went 1, average surf rating 4.0000
- searches 11, results opened 1, no-result searches 2
```text
```


### Failure cases to show (TO FILL IN, Brennen; each also has an automated test)

| Failure | How to cause it | Expected |
|---|---|---|
| Database down | Close the SSH tunnel, open `/search?q=rincon`, `/decide`, `/activity` | Friendly "temporarily unavailable" messages (503 for search/decide), no traceback |
| Missing AI key | Remove `ANTHROPIC_API_KEY` from `.env`, restart, click "Summarize" | "AI summaries are off…", no API call; `/decide` still works with low confidence |
| External source down | Any source that fails during a break page load | That card says unavailable or "Showing the saved copy from …" |
| Invalid input | `/search?page=abc&sort=bogus&kind=nope` | Page 1, default sort, notices; no error |
| Unknown record | `/readings/999999`, `/insights/999999`, `/decide/999999` | Friendly 404 page |
| Decision from another browser | Open a `/decide/<id>` URL in a private window and try to decide | Refused with a message |

## 2. Search evaluation (A4 method, real data)

Run 2026-11-24 on the real database (113 readings); relevant ids were chosen by reading every record
before running the queries, drafted by Claude and approved by Brennen (`docs/eval_queries.json`).

| Query (filters) | Relevant | Returned | P@10 | Recall | What it shows |
|---|---|---|---|---|---|
| `rincon` | 23 | 24 | 1.00 | 1.00 | Break names work; the newest come first |
| `swell` | 33 | 13 | 1.00 | 0.39 | **Missed results:** buoy readings say "waves", never "swell" |
| `buoy` | 23 | 13 | 1.00 | 0.57 | **Missed:** the realtime feed is titled "NDBC", not "buoy" |
| `south jetty tide` | 6 | 7 | 0.86 | 1.00 | **False positive:** an AI summary saying "tide data is missing" (ranked last, below all 6 real ones) |
| `offshore` | 4 | 1 | 0.00 | 0.00 | **Failure:** no reading says "offshore"; only a wind direction a surfer must interpret |
| `wave` (observation, Oxnard Shores) | 2 | 1 | 1.00 | 0.50 | **Missed:** the feed's text is "3.3 ft @ 12.0 s" |

- **Relevance and ranking:** precision is high; in every query with a relevant result, rank 1 was
  relevant. The title weighting (+3 per word) kept the false positive in query 4 below every real match.
- **False positives** were rare and explainable (a summary that mentions a missing topic; example entry
  #40, which is A3 test data still in the table).
- **Missed results** are the main weakness: keyword matching has no synonyms or stemming (vocabulary gap).
- **No-result behavior:** a zero-result search shows the message, chips to remove each filter and a
  "fewer words" suggestion, and is logged with `no_result = true` (counted on `/activity`).
- **Final check (TO FILL IN):** the system check above re-runs these queries on today's data (result
  counts only; the relevance judgments belong to the 113-reading snapshot, so precision/recall were not
  re-scored on the larger collection).
- **Proposed improvement (not built, to avoid changing search after evaluation):** a short synonym list
  (swell → wave, buoy → ndbc) and saving "waves"/"buoy" into descriptions at acquisition.

## 3. Intelligence evaluation (A5, real data, approved 2026-12-05)

Eight queries through the real pipeline (`scripts/run_ai_eval.py`); full table in
`docs/ai_eval_results.md`.

| Criterion | Result |
|---|---|
| **Groundedness** | All 7 v3 outputs Pass: every key point cites retrieved readings; cited ids are checked by code. |
| **Accuracy** | All Pass. The number check flagged 2: one false positive ("11-12 s" read as −12, fixed in the validator), one correct derived number ("about 26 days old"). |
| **Relevance** | All Pass: each summary answers the search it was made from. |
| **Completeness** | All Pass: gaps are named in `missing_information` (alert text, which buoy, no surfer report). |
| **Consistency** | `rincon` 3 times: same 10 readings, same forecast check and confidence, same facts; only wording changed. |
| **Usefulness** | Pass for break searches; Partial for observation-only, tide-only and alert-only searches, where the readings themselves are thin. |
| **Reliability** | Round 1 (prompt v2): 4 of 8 rejected by validation (the prompt never stated a limit the validator enforced). Prompt v3 fixed it without loosening validation: 5 ok, 2 flagged, 0 rejected. The empty search made no API call. |
| **Cost and time** | 5.3 to 12.1 s per summary (mean 8.7 s); about $0.016 to $0.030 each. |

A6 then added break profiles to the context (prompt v4); the six v4 summaries (ids 18 to 23) were all
`ok` (10 to 15 s) and read conditions against each break's needs.

**Known limitations:** the number check is a heuristic; summaries are only as complete as the search
(vocabulary gap); alert and water-quality readings hold counts, not text; five breaks share one buoy.

## 4. Decision-support evaluation (A6, real data, approved 2026-12-05)

Four criteria sets after a fresh `flask acquire-all` (247 readings) and fresh v4 summaries; full write-up
in `docs/decision_eval.md`.

| Criterion | Finding |
|---|---|
| **Explanation quality** | Every recommendation has a sentence (for, against, how many readings, why this confidence) and a factor table whose points add up to the score, each row linked to its reading or AI summary. |
| **Usefulness of alternatives** | Runner-up and Most certain give different kinds of choice; weak when all breaks share one confidence level (Most certain then adds little). |
| **Clarity of tradeoffs** | Better / Worse lists in plain units ("lighter wind (4 kt vs 5 kt)", "more alerts (1 vs 0)"). |
| **Communication of uncertainty** | Confidence with reasons on every option; a warning box when low. The evaluation found confidence **overclaimed** (high on top of a medium AI summary); it is now capped at the AI's own. |
| **User control** | Size and wind criteria re-rank; accept, reject, choose any break, undo. Brennen's real use: changed the size, got a different break, accepted it (5/5 useful), went (surf 4/5). |
| **Actionability** | Go / Wait / Skip names an action; "small" honestly gave Wait instead of forcing a Go. |

**What it changed:** "ignore the wind limit" lowered scores (fixed); confidence capped at the AI's; the buoy
observation time is shown because a four-day-old value looked current.

## 5. User evaluation (TO FILL IN, Brennen)

Protocol, tasks, privacy rules and the recording form: `docs/user_evaluation.md`. Copy its summary
table here and into the README once the sessions are done.

## 6. What the evaluations changed, across the project

| When | Found | Changed |
|---|---|---|
| A4 | Vocabulary gap ("swell", "buoy", "offshore") | Documented; synonym list proposed |
| A5 round 1 | 4 of 8 answers rejected for a limit the prompt didn't state | Prompt v3 states it |
| A5 round 2 | "11-12 s" read as −12 | Number check fixed |
| A5 feedback | Summaries didn't know what each break needs | Prompt v4 adds break profiles |
| A6 | "Ignore wind" lowered scores; confidence overclaimed; stale buoy looked current | Scoring fixed; confidence capped; observation time shown |
| Final | Break page 500 on partial marine data; rewards page with fake numbers; debugger on by default | Chart hardened; page removed; debugger opt-in |
| Final (user test) | TO FILL IN | TO FILL IN |
