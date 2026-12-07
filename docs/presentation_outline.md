# Recorded presentation: outline and talking points (target 12 minutes)

The brief asks for a story about a user need, not a page-by-page tour. The story here is one surfer's
morning: *"I have one session before work. Is the forecast right, and where should I go?"* Every part of
the system shows up because that question needs it.

Record in Zoom with screen share. Before recording: open the SSH tunnel, run `flask acquire-all`, generate
fresh AI summaries for the six breaks (`/decide` buttons or `python scripts/run_decision_eval.py --summarize`),
start `python app.py`, close every terminal that shows `.env`, usernames or hosts, and keep one browser
window with the tabs below. Use your own words; the lines in quotes are prompts, not a script.

| # | Time | Section | Show | Say (key points) |
|---|---|---|---|---|
| 1 | 0:00–1:00 | **Problem and intended users** | Homepage hero | "Surf forecasts are model output. The buoy says four feet; the beach can say otherwise." Users: local regular surfers choosing among six Ventura/Santa Barbara breaks; newer surfers who want plain language. Getting it wrong costs a drive and a session. |
| 2 | 1:00–1:45 | **Project goal** | Homepage "How Crowdsurf works" | Goal: help a surfer decide Go / Wait / Skip, with evidence and honest uncertainty, while the surfer stays in charge. The six steps on the homepage are the course lifecycle: acquire → validate → persist → retrieve → generate intelligence → decide → feedback → evaluate. |
| 3 | 1:45–3:00 | **Architecture** | README architecture + information-flow diagrams | Flask app factory; thin routes → services → SQLAlchemy models → cloud MySQL. One service per source. Search, AI and decision support are separate services that build on each other. Keys only in `.env`. |
| 4 | 3:00–4:15 | **Information acquisition** | `/break/rincon`: live tabs, the scraped NDBC buoy card, the RapidAPI "second opinion", a "saved copy" chip if a source is down | 13 API calls per break plus one scraped NOAA page (responsible scraping: robots.txt checked, public page, identified User-Agent, a 10 s timeout, results cached for 5 minutes). RapidAPI free plan: wind instead of swell, documented. Source down → last saved copy. |
| 5 | 4:15–5:15 | **Persistence and data model** | Click "Save this snapshot", then `/readings` and one reading detail (provenance) | Validation, duplicate rule `(source, external_id)`, provenance (source, URL, retrieved time). Four tables: readings, search_events, ai_generations, decisions. Migrations through Flask-Migrate. Show the ER diagram from the README. |
| 6 | 5:15–6:30 | **Search and retrieval** | `/search?q=rincon`, add kind filter, sort, page 2; then `tsunami` (no results) | Keyword over title, description and break name; filters; relevance score in SQL; 10 per page; no-result help; every search logged. Evaluation: precision high, recall low for "swell"/"buoy" (vocabulary gap). |
| 7 | 6:30–8:00 | **Intelligent capability** | "Summarize these results with AI" → `/insights/<id>`: forecast check, confidence, cited readings, metadata, JSON | Retrieval-augmented summary: the top 10 search results only (bounded), quoted as data, JSON schema output, validated (citations, numbers, labels) before it's shown; every attempt stored with model, prompt version, tokens, time. Evaluation: grounded and consistent; the v2→v3 and v4 prompt changes. |
| 8 | 8:00–9:45 | **Decision support** | `/decide`: recommendation, explanation, factor table with evidence links, alternatives with tradeoffs, comparison, confidence chip | Rules decide, AI describes: every verdict can be added up by hand. Two alternatives with different purposes. Confidence never above the AI's own. Change size → different break (user control). |
| 9 | 9:45–10:45 | **End-to-end demonstration** | Accept or choose an alternative, rate, report the outcome; then `/activity` | Close the loop on screen: the decision and outcome appear on Activity. Point out interaction vs. outcome. |
| 10 | 10:45–11:45 | **Evaluation results** | README "Testing and Evaluation Summary" | 229 automated tests; search P@10/recall; AI groundedness table; decision evaluation; the two user tests (what they struggled with, what you changed). Evaluations changed the system each time. |
| 11 | 11:45–12:30 | **Lessons learned** | — | Evaluate on real data (tests passed while confidence overclaimed); confidence follows the weakest link; show where and when every number came from; persistence was the decision that made everything else possible. |
| 12 | 12:30–13:15 | **Limitations and future work** | README Known Limitations / A7 | Generic thresholds, shared buoys, keyword vocabulary gap, small evaluation, no crowd reports yet. A7: surfer reports, per-break rules learned from outcomes, synonyms, scheduled acquisition, deployment with rate limiting. |

**Backup if something fails live:** a source being down is a feature to show (saved copy). If the AI is slow,
open an existing `/insights/<id>`. If the tunnel drops, show the friendly "temporarily unavailable" page,
then reopen it, which demonstrates reliability.

**Checklist before uploading:** 7 to 15 minutes; your face/voice introduction with name and course; no
`.env`, keys, cPanel username or server host visible; every rubric area appears at least once.
