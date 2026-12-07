# User evaluation (final project)

**Status: TO RUN.** Brennen runs these sessions with at least two test users and fills in the tables.
Claude drafted the protocol and the tasks; nothing below is a result until Brennen records it.

## Privacy rules (read before starting)

- **No names, emails, phone numbers, ages or locations.** Users are **P1**, **P2**, (P3…). The only
  description kept is surf experience (e.g. "surfs weekly", "beginner") because it explains the feedback.
- Ask the user, out loud, whether they agree to try the app and have their **comments** written down
  anonymously. If they say no, don't run the session.
- Don't record the screen or their voice. Don't photograph them.
- In the app, the comment box asks for no personal details; if a user types any anyway, delete that
  decision's comment afterwards (it's optional) and note "comment removed" here.
- The app itself stores only a random browser id (no login, no IP address) with each search, AI summary
  and decision.

## Setup

1. Open the SSH tunnel, then run `flask acquire-all` so the data is fresh, and `python app.py`.
2. Optional, a few minutes before the session: on `/decide`, click "Generate an AI summary" for any
   break that has none in the last 24 h, so the user sees medium/high confidence where the data allows.
3. Use a fresh browser window (or private window) per user, so each user gets their own random id and
   their own rows in the telemetry tables.
4. Say only: "This is a surf-planning app for Ventura and Santa Barbara breaks. Please think out loud.
   I can't help you during the task; there are no wrong answers, I'm testing the app, not you."
5. Write down what you **see** (where they hesitate, click the wrong thing, misread something), not
   what you think they meant.

## Tasks

Each user does **Task 1 and Task 2** (meaningful tasks across the whole lifecycle). Task 3 is a
follow-up if they actually go surfing.

| Task | What to say to the user | Done when | Lifecycle steps it covers |
|---|---|---|---|
| **1. Check a forecast** | "Find what Crowdsurf has saved about Rincon recently and find out whether the forecast and the buoy agree." | They reach an AI summary (search → "Summarize these results with AI", or the break page button) and say agree / disagree / mixed. | Retrieve, generate intelligence |
| **2. Pick a break** | "You want medium-size waves today. Use Crowdsurf to decide where to surf, check why it suggests that, and record what you decide." | They record accept / reject / choose another break on `/decide` (rating and comment optional). | Decide, evidence, alternatives, feedback |
| **3. Report back** (optional) | "After your session, open your recommendation again and say whether you went and how it was." | Outcome saved. | Outcome |

After the tasks, ask:
1. What was the recommendation, and why did the app suggest it? (checks the explanation was understood)
2. How sure was the app? Did that match how sure you felt? (checks uncertainty communication)
3. Did you look at the alternatives? Would you have picked one of them? (usefulness of alternatives)
4. Did you feel you made the decision, or the app did? (user control)
5. What was confusing or missing? What one change would help most?

## Results

### P1

| Item | Notes |
|---|---|
| Surf experience | TO FILL IN |
| Date, device | TO FILL IN (e.g. laptop, Chrome) |
| Recommendation # shown | TO FILL IN (from the `/decide/<id>` URL) |
| Task 1: completed? time? | TO FILL IN (yes / with help / no; about how many minutes) |
| Task 1: problems observed | TO FILL IN |
| Task 2: completed? decision recorded? | TO FILL IN (accepted / alternative / rejected; rating) |
| Task 2: problems observed | TO FILL IN |
| Answers to the 5 questions | TO FILL IN (short paraphrase, no identifying details) |
| Feedback received | TO FILL IN |
| Improvement made or proposed | TO FILL IN |

### P2

| Item | Notes |
|---|---|
| Surf experience | TO FILL IN |
| Date, device | TO FILL IN |
| Recommendation # shown | TO FILL IN |
| Task 1: completed? time? | TO FILL IN |
| Task 1: problems observed | TO FILL IN |
| Task 2: completed? decision recorded? | TO FILL IN |
| Task 2: problems observed | TO FILL IN |
| Answers to the 5 questions | TO FILL IN |
| Feedback received | TO FILL IN |
| Improvement made or proposed | TO FILL IN |

### Summary (for the README)

| User | Task | Problems observed | Feedback received | Improvement made or proposed |
|---|---|---|---|---|
| P1 | 1 and 2 | TO FILL IN | TO FILL IN | TO FILL IN |
| P2 | 1 and 2 | TO FILL IN | TO FILL IN | TO FILL IN |

**Telemetry check:** after the sessions, `/activity` and `/decide/history` should show the users'
searches, summaries and decisions (new rows with their random ids). Copy the decision numbers above so
the notes can be matched to the stored rows without storing who the user was.

**Limits:** two or three users, picked by the developer, using the app once, with the developer watching.
This finds usability problems; it can't show whether recommendations are reliable over many sessions.
