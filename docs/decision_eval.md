# A6 evaluation of decision support (DRAFT, awaiting Brennen's review)

**Status: draft.** Claude ran the recommendations on real data and drafted these judgments by reading
each recommendation next to the stored readings and AI summaries behind it. Brennen reviews, changes
anything he disagrees with, and approves them. Part 2 (real use) is Brennen's to run.

- Data: the live MySQL database after `flask acquire-all` on 2026-12-05 ~22:39 UTC (247 readings).
- AI summaries: one fresh prompt-v4 summary per break (ids 18 to 23), made by
  `python scripts/run_decision_eval.py --summarize`. Each recommendation is a stored `decisions` row
  with session `eval`; open `/decide/<id>` to see exactly what was shown.
- Criteria (course slide 18): **Useful** (helps choose), **Understandable** (a surfer could explain
  why), **Appropriate trust** (confidence matches the evidence), **Decision quality** (the pick is a
  sensible break given the records), **User control** (the user can change criteria, reject or pick
  another), **Reliability** (fails gracefully). Scale: Pass / Partial / Fail.

## Part 1: recommendations on real data

### The AI summaries behind them (prompt v4, with break profiles)

| Id | Break | Status | Forecast check | AI confidence | Time | Notes |
|---|---|---|---|---|---|---|
| 18 | South Jetty | ok | agrees | medium | 13.2 s | Uses the profile: wind "well under the 12kt onshore limit the break profile names". Says the only wave reading is from 12-01. |
| 19 | Oxnard Shores | ok | agrees | medium | 10.1 s | "The profile notes this break is punchy on a low tide" next to the low tide at 13:56. |
| 20 | Emma Wood | ok | agrees | medium | 12.6 s | Links the profile's "needs a mid tide" to the evening tide. |
| 21 | County Line | ok | agrees | medium | 11.0 s | Only break with a current buoy reading (4.6 ft @ 13.0 s, 21:50Z). Its "agrees" is about wind; the marine wave forecast was not among its 10 records. |
| 22 | Oil Piers | ok | agrees | medium | 14.4 s | "This light WSW wind is not offshore" (profile: best with a light morning offshore). |
| 23 | Rincon | ok | mixed | low | 15.2 s | Says the 5.9 ft observation is days older than the forecast, so it can't confirm it. |

All 6 passed validation with no number-check flags; 2,235 to 2,303 input and 1,025 to 1,534 output
tokens. The break profiles (the instructor's A5 suggestion) visibly changed the summaries: every one
reads the conditions against what that break needs.

### Recommendations (after the fixes below; decisions #11 to #14)

| # | Criteria | Recommended | Alternatives | Useful | Understandable | Appropriate trust | Decision quality | Notes |
|---|---|---|---|---|---|---|---|---|
| 11 | medium (2-6 ft) | **Go County Line**, medium | South Jetty, Oxnard Shores | Pass | Pass | Pass | Pass | Only break with no NWS alert, a current buoy reading and the longest period (11 s). Confidence names the AI's top gap. |
| 12 | small (1-3 ft) | **Wait County Line**, medium | South Jetty, Oxnard Shores | Pass | Pass | Pass | Pass | Nothing fits 1-3 ft; it says so ("3.3 ft is above your 1-3 ft range") instead of forcing a Go. |
| 13 | big (5-12 ft) | **Go Oil Piers**, medium | County Line, South Jetty | Partial | Pass | Pass | Partial | 5.0 ft sits exactly on the range edge, and it has 1 active alert (shown under "Against it"). A sensible pick, but a 0.1 ft change would flip it. |
| 14 | medium, ignore wind | **Go County Line**, medium | South Jetty, Oxnard Shores | Pass | Pass | Pass | Pass | Same as #11: wind is light everywhere, so ignoring it changes nothing (correct after fix 1). |

**User control:** Pass. Size and wind criteria re-rank; accept, reject, choose any other break, undo,
and an optional rating and comment all work (covered by tests).
**Reliability:** Pass. No data, a single break, the AI being off, a database error and a failed
telemetry save each show a message instead of an error (covered by tests; #1 shows the no-AI-summary
case on real data: County Line, confidence low, with a "Generate an AI summary" button).

### What the evaluation changed

1. **"Ignore the wind limit" lowered every score** (#6: South Jetty dropped from Go to Wait) because
   ignored wind scored 0 even when it was light. Now ignoring wind only stops wind *over* 12 kt counting
   against a break (#10 and #14).
2. **Confidence overclaimed.** #3 to #10 showed **high** for five breaks while their AI summaries said
   **medium** and pointed out that the only buoy wave reading was 4 days old. Rule changed: the
   recommendation is never more confident than its AI summary, and the reason quotes the AI's top gap.
3. **A stale buoy value looked current.** The comparison showed "5.9 ft observed" for five breaks with no
   time; the NDBC feed's latest wave row was from 2026-12-01. The observation time is now shown next to it.

### Observed limitations

- **Ties:** four breaks scored 3 in #11, so their order is just the `breaks.json` order, and "Most
  certain" is weak when every option has the same confidence.
- **The AI's "agrees" can rest on wind alone** (#21) when the 10-record cap leaves out the wave forecast.
- **Shared buoy data:** five breaks show the same buoy value, so "observed" rarely separates them.
- **Thresholds are generic** (10 s, 12 kt, size ranges for every break); only the text profile is per break.

## Part 2: real use (Brennen)

Small user test (slide 18): Brennen (and one or two other surfers, if possible) use `/decide` for real
sessions: accept, reject or pick another break, rate usefulness, and later report whether they went and
how it was. `/decide/history` then shows the accept rate by confidence level, average usefulness,
evidence opened and outcomes. **Results go here once they exist; none are invented.**

| Date | Who (no names) | Recommended | Decision | Usefulness | Went / surf rating | Comment |
|---|---|---|---|---|---|---|
| | | | | | | |
