# Testing

## Rules
- Every new route gets at least one test. A route is not done until it has a
  passing test.
- Run `python -m pytest tests/` before every commit and before submitting.
- Tests never touch the real cloud MySQL. Use `TestConfig` with an in-memory
  SQLite database (`sqlite:///:memory:`), created and dropped per test or fixture.
- Tests never call the network. Mock `requests.get` (see `tests/fake_response.py`)
  and use saved HTML fixtures for the NDBC scraper.

## What to test for A3
- Models: required fields enforced; defaults (`created_at`) set; the
  uniqueness rule (`source` + `external_id`) rejects duplicates.
- Persistence service: maps an API/scrape result to a model; missing values are
  handled; invalid input is rejected; a duplicate updates or is rejected cleanly.
- CRUD routes: list, detail, create (valid and invalid), update (valid and
  invalid), delete, 404 for unknown id.
- Failure paths: DB error rolls back and returns a friendly message; external
  source down does not break the page.
- Existing A1 and A2 tests must keep passing.

## What to test for A4
- Search tests use the in-memory SQLite `TestConfig` with a few hand-made
  `Reading` rows created inside the test. Every error-handling case in the
  README's Error Handling table has a test.
- Evaluation scripts (`scripts/run_search_eval.py`) use the real database and
  are never part of pytest.

## What to test for A5 (intelligence)
- Never call the real Claude API in tests: monkeypatch `ai_service._call_claude` (see
  `tests/test_ai_service.py`). Same for any new model call.
- Test: no data means no API call; output saved with model / prompt / metadata; output that
  fails validation (e.g. made-up numbers) is flagged; every API error class shows a
  friendly message and saves no output (a `failed` telemetry row is fine); the context stays bounded (size cap).
- An evaluation of real outputs (groundedness, accuracy, usefulness) is a script or a
  documented manual check on real data, never part of pytest.

## What to test for A6 (decision support)
- `tests/test_decision_support.py` (scoring, confidence rules, alternatives, tradeoffs, telemetry
  validation) and `tests/test_decide_routes.py` (pages, POST-only actions, same-session rule, every
  reliability case: no data, single break, DB error, telemetry save failure, AI off).
- Real-data evaluation (`scripts/run_decision_eval.py`) uses the real DB and is never part of pytest.

## When a test fails
Read the failure first. Identify the failing line. Change one thing. Re-run.

## Final project
- `tests/test_activity.py` (Activity page: data, empty, DB down; homepage lifecycle links) and
  `test_every_nav_link_works` in `tests/test_app.py`.
- `scripts/system_check.py` is a read-only lifecycle check on the real DB; never part of pytest.
