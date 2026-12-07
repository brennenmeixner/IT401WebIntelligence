import json

from models.ai_generation import AiGeneration
from models.reading import Reading
from services import ai_service
from services.reading_service import save_panel_snapshot
from tests.test_ai_service import answer, fake_response


def setup(app, db, south_jetty, fake_panel, monkeypatch, payload=None):
    save_panel_snapshot(south_jetty, fake_panel())
    first = db.session.query(Reading).order_by(Reading.id.desc()).first()  # newest = top-ranked
    app.config["ANTHROPIC_API_KEY"] = "sk-test"
    monkeypatch.setattr(ai_service, "_call_claude",
                        lambda *a: fake_response(payload if payload is not None else answer([first.id])))
    return first


def test_summarize_without_api_key_goes_back_to_search(client, db):
    response = client.post("/search/summarize", data={"q": "rincon"})
    assert response.status_code == 302 and "/search?q=rincon" in response.headers["Location"]
    page = client.get(response.headers["Location"]).data
    assert b"ANTHROPIC_API_KEY is not set" in page


def test_summarize_is_post_only(client):
    assert client.get("/search/summarize").status_code == 405


def test_summarize_shows_structured_result(app, client, db, south_jetty, fake_panel, monkeypatch):
    first = setup(app, db, south_jetty, fake_panel, monkeypatch)
    response = client.post("/search/summarize", data={"q": "south jetty"}, follow_redirects=True)
    html = response.data.decode()
    assert response.status_code == 200
    assert "AI summary saved." in html
    assert "Buoy and forecast both show small surf." in html
    assert f'/readings/{first.id}' in html                   # citation links to the record
    assert ai_service.PROMPT_VERSION in html and "Records sent to the model" in html
    assert "Was this summary helpful?" in html


def test_rejected_answer_shows_fallback(app, client, db, south_jetty, fake_panel, monkeypatch):
    setup(app, db, south_jetty, fake_panel, monkeypatch, payload="not json")
    html = client.post("/search/summarize", data={"q": "south jetty"}, follow_redirects=True).data.decode()
    assert "failed validation" in html and "No summary is shown" in html
    assert "Records sent to the model" in html               # the user can still read the records


def test_model_text_is_escaped(app, client, db, south_jetty, fake_panel, monkeypatch):
    first = setup(app, db, south_jetty, fake_panel, monkeypatch, payload=answer([1], summary="a & b"))
    first_id = first.id
    monkeypatch.setattr(ai_service, "_call_claude",
                        lambda *a: fake_response(answer([first_id], summary="Waves & wind")))
    html = client.post("/search/summarize", data={"q": "south jetty"}, follow_redirects=True).data.decode()
    assert "Waves &amp; wind" in html


def test_feedback_route(app, client, db, south_jetty, fake_panel, monkeypatch):
    setup(app, db, south_jetty, fake_panel, monkeypatch)
    client.post("/search/summarize", data={"q": "south jetty"})
    g = db.session.query(AiGeneration).one()
    response = client.post(f"/insights/{g.id}/feedback", data={"helpful": "yes"}, follow_redirects=True)
    assert b"feedback was saved" in response.data
    assert db.session.get(AiGeneration, g.id).helpful is True
    assert client.post(f"/insights/{g.id}/feedback", data={"helpful": "maybe"}).status_code == 400


def test_feedback_from_another_browser_is_ignored(app, client, db, south_jetty, fake_panel, monkeypatch):
    setup(app, db, south_jetty, fake_panel, monkeypatch)
    client.post("/search/summarize", data={"q": "south jetty"})
    g = db.session.query(AiGeneration).one()
    other = app.test_client()
    response = other.post(f"/insights/{g.id}/feedback", data={"helpful": "no"}, follow_redirects=True)
    assert b"be saved for this summary" in response.data
    assert db.session.get(AiGeneration, g.id).helpful is None


def test_history_page(app, client, db, south_jetty, fake_panel, monkeypatch):
    assert b"No AI summaries yet." in client.get("/insights").data
    setup(app, db, south_jetty, fake_panel, monkeypatch)
    client.post("/search/summarize", data={"q": "south jetty"})
    html = client.get("/insights").data.decode()
    assert "1 ok" in html and "south jetty" in html


def test_unknown_generation_is_404(client, db):
    assert client.get("/insights/999").status_code == 404


def test_break_page_button_and_latest_summary(app, client, db, south_jetty, fake_panel, monkeypatch):
    import routes.main as main_module
    setup(app, db, south_jetty, fake_panel, monkeypatch)
    monkeypatch.setattr(main_module, "build_break_panel", lambda *a, **k: fake_panel())
    client.post("/search/summarize", data={"break_id": "south-jetty", "sort": "newest"})
    html = client.get("/break/south-jetty").data.decode()
    assert 'action="/search/summarize"' in html
    assert "Buoy and forecast both show small surf." in html


def test_search_page_has_summarize_button(client, db, south_jetty, fake_panel):
    save_panel_snapshot(south_jetty, fake_panel())
    html = client.get("/search?q=south+jetty").data.decode()
    assert 'action="/search/summarize"' in html and 'name="q" value="south jetty"' in html
