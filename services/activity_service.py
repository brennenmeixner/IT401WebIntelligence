"""One overview of everything the app records (final project).

The lifecycle Acquire -> Persist -> Retrieve -> Generate -> Decide -> Outcome
leaves a trail in four tables. This service reads simple totals from each,
reusing the history functions the Search, AI summaries and Decide pages
already use, and sorts them into:

- interactions: things a person did in the app (searched, opened a result,
  asked for a summary, saw a recommendation, accepted or rejected it), and
- outcomes: what happened because of it (was the summary helpful, did the
  surfer go, how good was the surf).

No new queries on telemetry rows: only the existing service functions plus a
count of stored readings per source. Every part returns None if the database
is down, so the page can say which part is unavailable instead of failing.
"""

import logging

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models.reading import Reading
from services.ai_service import recent_generations
from services.decision_support import decision_stats
from services.search_service import recent_events

log = logging.getLogger(__name__)


def stored_reading_stats():
    """Readings per source plus the newest retrieval time, or None if the DB is down."""
    try:
        rows = db.session.execute(
            select(Reading.source, func.count(Reading.id), func.max(Reading.retrieved_at))
            .group_by(Reading.source)
            .order_by(func.count(Reading.id).desc())
        ).all()
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not load reading counts")
        return None
    return {
        "total": sum(n for _, n, _ in rows),
        "by_source": [{"source": s, "count": n, "newest": newest} for s, n, newest in rows],
        "newest": max((newest for _, _, newest in rows if newest), default=None),
    }


def activity_overview():
    """Totals for the Activity page and the homepage, each part None if unavailable."""
    _, searches = recent_events(limit=1)
    _, ai = recent_generations(limit=1)
    _, decisions = decision_stats(limit=1)
    return {
        "readings": stored_reading_stats(),
        "searches": searches,
        "ai": _ai_totals(ai),
        "decisions": decisions,
    }


def _ai_totals(totals):
    """Add the counts the Activity page shows to recent_generations()' totals."""
    if totals is None:
        return None
    by_status = totals["by_status"]
    return {
        **totals,
        "attempts": sum(by_status.values()),
        "shown": by_status.get("ok", 0) + by_status.get("flagged", 0),
        "not_shown": by_status.get("rejected", 0) + by_status.get("failed", 0),
    }
