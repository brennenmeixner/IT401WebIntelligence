"""AI summary of search results, using the Claude API (A5).

Retrieval-augmented flow:
  user request (search words + filters)
  -> retrieve: search_service.run_search() (the A4 search, top-ranked records)
  -> build context: ai_prompts.build_context() (bounded, quoted records)
  -> generate: _call_claude() with a JSON schema for the answer
  -> validate: ai_validation.validate_output() (fail closed)
  -> store: one AiGeneration row per attempt, with model / prompt metadata
The break page's "Summarize" button uses the same flow, as a search
filtered to that break and sorted newest first.

Graceful failure: a missing key, no records, any API error, an invalid
answer or a database error returns a friendly message; nothing crashes.
"""

import logging
import time
from collections import namedtuple

import anthropic
from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models.ai_generation import (
    STATUS_FAILED, STATUS_FLAGGED, STATUS_OK, STATUS_REJECTED, AiGeneration,
)
from models.reading import Reading, utc_now
from services.ai_prompts import (
    MAX_RECORDS, OUTPUT_SCHEMA, PROMPT_VERSION, SYSTEM_PROMPT, build_context, build_profiles, build_user_prompt,
)
from services.ai_validation import validate_output
from services.search_service import describe_filters, run_search

log = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 4000  # thinking counts toward this; the answer itself is short
EFFORT = "medium"
REQUEST_PARAMS = {"max_tokens": MAX_OUTPUT_TOKENS, "effort": EFFORT, "fallbacks": "default",
                  "output_format": "json_schema", "timeout_s": 60, "max_retries": 2}

# ok: the attempt produced something to show; status: HTTP status for the route;
# generation: the stored AiGeneration row (None if nothing was stored).
GenerationResult = namedtuple("GenerationResult", "ok message generation status")

# API error class -> (error_type stored in telemetry, message for the user, HTTP status)
API_ERRORS = (
    (anthropic.AuthenticationError, "auth", "The Claude API key was rejected. Check ANTHROPIC_API_KEY.", 502),
    (anthropic.RateLimitError, "rate_limit", "Claude API rate limit reached. Try again in a minute.", 503),
    (anthropic.APIStatusError, "api_status", "The Claude API returned an error. Try again later.", 502),
    (anthropic.APITimeoutError, "timeout", "Claude took too long to answer. Try again in a minute.", 504),
    (anthropic.APIConnectionError, "connection", "Couldn't reach the Claude API. Check the internet connection.", 503),
)


def _call_claude(api_key, model, user_prompt):
    """Send one request to the Claude Messages API and return the response."""
    client = anthropic.Anthropic(api_key=api_key, timeout=60.0, max_retries=2)
    # fallbacks="default": if a safety classifier declines this request,
    # the API re-runs it on a suitable fallback model inside the same call.
    return client.beta.messages.create(
        model=model,
        max_tokens=MAX_OUTPUT_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )


def _save(generation, message, ok, status):
    """Store the attempt. A database error rolls back and says so."""
    db.session.add(generation)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not save an AI generation")
        return GenerationResult(False, "The database is unavailable right now, so the summary wasn't saved.", None, 500)
    return GenerationResult(ok, message, generation, status)


def generate_search_summary(args, breaks, api_key, model, session_id=None):
    """Retrieve, summarize and store. `args` holds the search form values."""
    if not api_key:
        return GenerationResult(False, "AI summaries are off: ANTHROPIC_API_KEY is not set in .env.", None, 503)

    # 1. Retrieve: the same search the user sees, top results only.
    result = run_search(args, breaks, per_page=MAX_RECORDS * 2)  # extra rows, in case summaries/repeats get skipped
    if result["state"] == "before":
        return GenerationResult(False, "Search for something first, then summarize the results.", None, 400)
    if result["state"] == "error":
        return GenerationResult(False, "Search is temporarily unavailable, so there is nothing to summarize.", None, 503)

    # 2. Build bounded context.
    breaks_by_id = {b["id"]: b for b in breaks}
    readings = result["pagination"].items if result["pagination"] else []
    context, used = build_context(readings, breaks_by_id)
    if not used:
        return GenerationResult(False, "No saved records matched this search, so there is nothing to summarize.", None, 400)

    now = utc_now()
    user_prompt = build_user_prompt(result["query"]["raw"], describe_filters(result["filters"], breaks_by_id), context, now,
                                    build_profiles(used, breaks_by_id))
    generation = AiGeneration(
        query=result["query"]["raw"][:200],
        filters_json={**result["filters"], "sort": result["sort"]},
        break_id=result["filters"].get("break_id"),
        session_id=session_id,
        input_reading_ids=[r.id for r in used],
        model_requested=model,
        prompt_version=PROMPT_VERSION,
        params_json=REQUEST_PARAMS,
        created_at=now,
    )

    # 3. Generate.
    started = time.monotonic()
    try:
        response = _call_claude(api_key, model, user_prompt)
    except tuple(e[0] for e in API_ERRORS) as exc:
        error_type, message, status = next((t, m, s) for cls, t, m, s in API_ERRORS if isinstance(exc, cls))
        log.warning("Claude API error: %s %s", error_type, getattr(exc, "status_code", ""))
        generation.status, generation.error_type = STATUS_FAILED, error_type
        generation.latency_ms = int((time.monotonic() - started) * 1000)
        return _save(generation, message, False, status)

    generation.latency_ms = int((time.monotonic() - started) * 1000)
    generation.model_served = response.model
    generation.input_tokens = response.usage.input_tokens
    generation.output_tokens = response.usage.output_tokens
    generation.request_id = getattr(response, "_request_id", None)

    if response.stop_reason in ("refusal", "max_tokens"):
        generation.status, generation.error_type = STATUS_FAILED, response.stop_reason
        message = ("Claude declined to summarize these records." if response.stop_reason == "refusal"
                   else "Claude's answer was cut off before it finished.")
        return _save(generation, message + " The matching records are listed below instead.", False, 502)

    # 4. Validate (fail closed).
    raw_text = "".join(block.text for block in response.content if block.type == "text")
    output, errors, unsupported = validate_output(raw_text, generation.input_reading_ids, user_prompt)
    if errors:
        generation.status, generation.validation_errors = STATUS_REJECTED, errors
        return _save(generation, "Claude's answer failed validation, so it isn't shown. "
                                 "The matching records are listed below instead.", False, 502)

    # 5. Store the accepted answer.
    generation.output_json = output
    if unsupported:
        generation.status = STATUS_FLAGGED
        generation.validation_errors = [f"Numbers not found in the records: {', '.join(f'{n:g}' for n in unsupported)}"]
        return _save(generation, "AI summary saved. Warning: some numbers in it weren't found in the records.", True, 200)
    generation.status = STATUS_OK
    return _save(generation, "AI summary saved.", True, 200)


# ---------------------------------------------------------------------------
# Reading stored generations (detail page, history page, break page)
# ---------------------------------------------------------------------------

def input_readings(generation):
    """The stored readings that were sent to the model, in context order."""
    ids = generation.input_reading_ids or []
    found = {r.id: r for r in db.session.execute(select(Reading).where(Reading.id.in_(ids))).scalars()}
    return [found.get(i) for i in ids]  # None = that reading was deleted later


def record_feedback(generation_id, helpful, session_id):
    """Save the user's "was this helpful?" answer. Only the session that made it may answer."""
    try:
        generation = db.session.get(AiGeneration, generation_id)
        if generation is None or not session_id or generation.session_id != session_id:
            return False
        generation.helpful = helpful
        db.session.commit()
        return True
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not record AI feedback")
        return False


def recent_generations(limit=50):
    """Newest generations plus totals per status, or (None, None) if the DB is down."""
    try:
        rows = list(db.session.execute(
            select(AiGeneration).order_by(AiGeneration.created_at.desc(), AiGeneration.id.desc()).limit(limit)
        ).scalars())
        by_status = dict(db.session.execute(
            select(AiGeneration.status, func.count(AiGeneration.id)).group_by(AiGeneration.status)
        ).all())
        stats = db.session.execute(select(
            func.avg(AiGeneration.latency_ms),
            func.count(AiGeneration.helpful),
            func.count(case((AiGeneration.helpful.is_(True), 1))),
        )).one()
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not load AI history")
        return None, None
    return rows, {"by_status": by_status, "avg_latency_ms": stats[0], "rated": stats[1], "helpful": stats[2]}


def latest_generation(break_id):
    """Newest successful generation for a break, or None (also None if the DB is down)."""
    try:
        return db.session.execute(
            select(AiGeneration)
            .filter(AiGeneration.break_id == break_id, AiGeneration.status.in_((STATUS_OK, STATUS_FLAGGED)))
            .order_by(AiGeneration.created_at.desc(), AiGeneration.id.desc())
            .limit(1)
        ).scalar_one_or_none()
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not load the latest AI summary")
        return None
