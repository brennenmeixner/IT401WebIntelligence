"""Final project: the Activity page and the homepage lifecycle counts."""

from datetime import datetime

from sqlalchemy.exc import OperationalError

from models.ai_generation import AiGeneration
from models.decision import Decision
from models.reading import Reading
from models.search_event import SearchEvent
from services import activity_service


def _seed(db):
    db.session.add_all([
        Reading(title="Marine", source="open-meteo-marine", external_id="a", break_id="rincon",
                retrieved_at=datetime(2026, 12, 1, 10, 0)),
        Reading(title="Buoy", source="noaa-ndbc-scrape", external_id="b", break_id="rincon",
                retrieved_at=datetime(2026, 12, 2, 10, 0)),
        SearchEvent(query_raw="rincon", query_normalized="rincon", sort="relevance", result_count=2,
                    selected_reading_id=None),
        SearchEvent(query_raw="zzz", query_normalized="zzz", sort="relevance", result_count=0, no_result=True),
        AiGeneration(capability="summary", prompt_version="v4", status="ok", helpful=True, latency_ms=8000),
        AiGeneration(capability="summary", prompt_version="v4", status="rejected"),
        Decision(recommended_break_id="rincon", action="accepted", rating=5, went=True, outcome_rating=4),
        Decision(recommended_break_id="rincon"),
    ])
    db.session.commit()


def test_overview_separates_each_lifecycle_step(db):
    _seed(db)
    overview = activity_service.activity_overview()
    assert overview["readings"]["total"] == 2
    assert overview["readings"]["newest"] == datetime(2026, 12, 2, 10, 0)
    assert overview["searches"]["searches"] == 2 and overview["searches"]["no_result"] == 1
    assert overview["ai"]["attempts"] == 2 and overview["ai"]["shown"] == 1 and overview["ai"]["not_shown"] == 1
    assert overview["decisions"]["total"] == 2 and overview["decisions"]["went"] == 1


def test_activity_page_shows_interactions_and_outcomes(client, db):
    _seed(db)
    page = client.get("/activity")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert "interaction" in html and "outcome" in html
    assert "Open-Meteo Marine" in html  # source label, not the slug
    assert "<strong>1</strong> went surfing" in html


def test_activity_page_with_empty_database(client):
    page = client.get("/activity")
    assert page.status_code == 200
    assert "Nothing saved yet" in page.get_data(as_text=True)


def test_activity_page_survives_database_outage(client, monkeypatch):
    def down(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("db down"))

    monkeypatch.setattr(activity_service.db.session, "execute", down)
    page = client.get("/activity")
    assert page.status_code == 200
    assert "temporarily unavailable" in page.get_data(as_text=True)


def test_homepage_walks_through_the_lifecycle(client, db):
    _seed(db)
    html = client.get("/").get_data(as_text=True)
    for step in ("Acquire", "Retrieve", "Generate intelligence", "Support a decision", "Feedback"):
        assert step in html
    assert "READINGS SAVED" in html
    for path in ("/explore", "/search", "/insights", "/decide", "/activity"):
        assert f'href="{path}"' in html
