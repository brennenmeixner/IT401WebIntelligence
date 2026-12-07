import re

import pytest

from models.decision import Decision
from routes import decide as decide_routes
from services.reading_service import save_panel_snapshot
from tests.test_decision_support import brk, weather


@pytest.fixture
def data(db, south_jetty, fake_panel):
    save_panel_snapshot(south_jetty, fake_panel())
    save_panel_snapshot(brk(south_jetty, "rincon", "Rincon"), fake_panel(weather=weather(40.0)))


def show(client, query=""):
    response = client.get("/decide" + query)
    assert response.status_code == 302
    location = response.headers["Location"]
    return int(re.search(r"/decide/(\d+)", location).group(1)), client.get(location)


def test_decide_shows_recommendation_alternatives_and_comparison(client, db, data):
    decision_id, page = show(client)
    html = page.data.decode()
    assert page.status_code == 200
    assert "South Jetty" in html and "verdict-go" in html
    assert "Why this was recommended" in html and "3.3 ft is inside your 2-6 ft range" in html
    assert "Runner-up" in html and "more wind (22 kt vs 5 kt)" in html
    assert "Compare all breaks" in html and "confidence: low" in html
    assert "at 2026-01-01T00:20Z" in html                     # buoy value shows its own observation time
    assert "AI summaries are off" in html                      # TestConfig has no API key
    assert f"/decide/{decision_id}/evidence/" in html           # evidence links are tracked
    assert "Accept: surf South Jetty" in html
    assert db.session.get(Decision, decision_id).recommended_break_id == "south-jetty"


def test_reload_does_not_log_twice(client, db, data):
    decision_id, _ = show(client)
    client.get(f"/decide/{decision_id}")
    assert db.session.query(Decision).count() == 1


def test_criteria_are_stored(client, db, data):
    decision_id, page = show(client, "?size=big&ignore_wind=1")
    assert db.session.get(Decision, decision_id).criteria_json == {"size": "big", "ignore_wind": True}
    assert b'name="ignore_wind" value="1" checked' in page.data


def test_no_data_page(client, db):
    _, page = show(client)
    assert b"No recommendation available" in page.data


def test_database_error_page(client, db, monkeypatch):
    monkeypatch.setattr(decide_routes, "build_decision",
                        lambda *a: {"state": "error", "criteria": {}, "options": [], "primary": None, "alternatives": []})
    response = client.get("/decide")
    assert response.status_code == 503 and b"temporarily unavailable" in response.data


def test_telemetry_save_failure_still_shows_page(client, db, data, monkeypatch):
    monkeypatch.setattr(decide_routes, "log_decision", lambda *a: None)
    response = client.get("/decide")
    assert response.status_code == 200
    assert b"South Jetty" in response.data and b"feedback is off" in response.data
    assert b"Accept: surf" not in response.data


def test_accept_then_outcome_then_undo(client, db, data):
    decision_id, _ = show(client)
    html = client.post(f"/decide/{decision_id}/decision", data={"action": "accepted", "rating": "4"},
                       follow_redirects=True).data.decode()
    assert "Decision saved" in html and "accepted the recommendation" in html and "After your session" in html
    html = client.post(f"/decide/{decision_id}/outcome", data={"went": "yes", "outcome_rating": "3"},
                       follow_redirects=True).data.decode()
    assert "Outcome saved" in html
    d = db.session.get(Decision, decision_id)
    assert (d.action, d.rating, d.went, d.outcome_rating) == ("accepted", 4, True, 3)
    client.post(f"/decide/{decision_id}/undo")
    assert db.session.get(Decision, decision_id).action is None


def test_choose_alternative(client, db, data):
    decision_id, _ = show(client)
    client.post(f"/decide/{decision_id}/decision", data={"action": "alternative", "selected_break_id": "rincon"})
    d = db.session.get(Decision, decision_id)
    assert (d.action, d.selected_break_id, d.selected_rank) == ("alternative", "rincon", 2)


def test_invalid_decision_shows_message(client, db, data):
    decision_id, _ = show(client)
    html = client.post(f"/decide/{decision_id}/decision", data={"action": "accepted", "rating": "abc"},
                       follow_redirects=True).data.decode()
    assert "Rating must be a number" in html


def test_other_browser_cannot_decide(app, client, db, data):
    decision_id, _ = show(client)
    other = app.test_client()
    html = other.post(f"/decide/{decision_id}/decision", data={"action": "accepted"},
                      follow_redirects=True).data.decode()
    assert "belongs to another browser" in html and "Accept: surf" not in html
    assert db.session.get(Decision, decision_id).action is None


def test_evidence_click_is_recorded(client, db, data):
    decision_id, _ = show(client)
    response = client.get(f"/decide/{decision_id}/evidence/1")
    assert response.status_code == 302 and "/readings/1" in response.headers["Location"]
    assert db.session.get(Decision, decision_id).viewed_evidence is True


def test_decision_actions_are_post_only(client, db, data):
    decision_id, _ = show(client)
    for path in ("decision", "undo", "outcome"):
        assert client.get(f"/decide/{decision_id}/{path}").status_code == 405


def test_history_page(client, db, data):
    decision_id, _ = show(client)
    client.post(f"/decide/{decision_id}/decision", data={"action": "rejected", "comment": "<b>too windy</b>"})
    html = client.get("/decide/history").data.decode()
    assert "Accept rate by confidence shown" in html and "rejected" in html
    assert "&lt;b&gt;too windy&lt;/b&gt;" in html                # comments are escaped


def test_history_empty_and_unknown_id(client, db):
    assert b"No recommendations shown yet" in client.get("/decide/history").data
    assert client.get("/decide/999").status_code == 404


def test_summarize_from_decide_returns_to_decide(client, db):
    response = client.post("/search/summarize", data={"break_id": "south-jetty", "sort": "newest",
                                                       "next": "decide", "size": "big"})
    assert response.status_code == 302 and response.headers["Location"].endswith("/decide?size=big")
