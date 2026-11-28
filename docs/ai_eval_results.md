# A5 evaluation of real AI summaries (DRAFT, awaiting Brennen's review)

**Status: draft.** Claude drafted these judgments by reading each stored output next
to the records it was given. Brennen reviews, changes anything he disagrees with,
and approves them before they go in the README.

- Data: the live MySQL database after `flask acquire-all` on 2026-11-28 (174 readings).
- Queries and the reason for each: `docs/ai_eval_queries.json`. Runner: `scripts/run_ai_eval.py`.
- Model `claude-opus-5-5`, effort `medium`, prompt `search-summary-v3`. Every run is a stored
  `ai_generations` row; open `/insights/<id>` to see the output, the records and the metadata.
- Scale: **Pass** / **Partial** / **Fail**.
  Grounded = every claim comes from the cited records. Accurate = the claims are correct readings of
  those records. Relevant = it answers the search. Complete = nothing important in the records is left
  out, and gaps are named. Useful = it helps a surfer more than reading the 10 records would.

## Round 1: prompt v2 (ids 1 to 8)

4 of 8 answers were **rejected** by validation, all for the same reason:
`missing_information` had more than 6 items. The validator had a limit the prompt never told the model about.
Fix: prompt v3 states "at most 5 short items". The validator was not loosened.
Also found: `offshore` was meant to return zero results, but example entry #40 says "light offshore",
so it returned 1 record; the empty-retrieval case now uses `glassy`.

## Round 2: prompt v3 (ids 9 to 15)

| Id | Query | Status | Grounded | Accurate | Relevant | Complete | Useful | Notes |
|---|---|---|---|---|---|---|---|---|
| 9 | `rincon` | ok | Pass | Pass | Pass | Pass | Pass | Buoy 6.9 ft @ 14.0 s vs forecast 6.2 ft @ 12 s, wind 7.8 kt observed vs 2 kt forecast, so `mixed`. Asks which buoy is used: Rincon and South Jetty show the same buoy reading (real data limitation). |
| 10 | break page, South Jetty | ok | Pass | Pass | Pass | Pass | Pass | Buoy 6.9 ft vs forecast 5.4 ft, so `disagrees`, `low` confidence (follows the prompt's rule for conflicts). |
| 11 | `wave` + observation | ok | Pass | Pass | Pass | Pass | Partial | Keeps 4 breaks and 3 dates apart; correctly `not_enough_data` (no forecasts). Mostly a list of readings; calling 17.5 to 21.4 kt "strong" is a small interpretation. |
| 12 | `swell` | flagged | Pass | Pass | Pass | Pass | Pass | Flag was a **false positive**: "11-12 s" and "19:20-19:21" were read as -12 and -19. Fixed in `ai_validation.py` (a hyphen after a digit is not a minus sign); re-check with the fix finds no unsupported numbers. Says there is no buoy data to confirm (the A4 vocabulary gap). |
| 13 | `tide` + Oil Piers | ok | Pass | Pass | Pass | Pass | Partial | All tide numbers copied exactly. Notes that tide times are local while "now" is UTC (real limitation). Tide-only results limit usefulness. |
| 14 | `alert` | ok | Pass | Pass | Pass | Pass | Partial | Only alert counts exist; it says the alert contents are missing instead of guessing. `low` confidence. |
| 15 | `rincon`, to 2026-11-02 | flagged | Pass | Pass | Pass | Pass | Pass | Flag is "26" ("about 26 days old"): correct arithmetic, not in the records, so the check is conservative by design. Says the data is too old to describe today, `disagrees` (forecast 1.9 ft vs buoy 6.2 ft), `low`. |
| — | `glassy` | not run | — | — | — | — | — | Zero records, so no API call and no cost; friendly message shown. |

**Consistency:** `rincon` was run 3 times (ids 9, 16, 17). All three used the same 10 records and gave
the same `forecast_check` (`mixed`), `confidence` (`medium`) and the same facts; only the wording changed.

**Latency and cost (ids 9 to 17):** 5.3 to 12.1 s (mean 8.7 s); 1,359 to 2,105 input tokens and
549 to 1,084 output tokens; about $0.016 to $0.030 per summary at Opus 5.5 prices ($4 / $20 per M tokens).

**What the evaluation changed:** prompt v2 → v3 (list limit), the number check's range bug, and the
empty-retrieval test query.
