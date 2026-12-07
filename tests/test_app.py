from config import Config
from services.breaks_service import filter_breaks, find_break, load_breaks

# The `client` fixture now lives in tests/conftest.py (TestConfig + in-memory DB).


def test_index(client):
    response = client.get("/")
    assert response.status_code == 200


def test_explore(client):
    response = client.get("/explore")
    assert response.status_code == 200


def test_explore_with_filters(client):
    response = client.get("/explore?q=rincon&region=Santa+Barbara+County&wind=Glassy")
    assert response.status_code == 200
    assert b"Rincon" in response.data


def test_explore_no_matches_shows_empty_state(client):
    response = client.get("/explore?q=nonexistent-break-xyz")
    assert response.status_code == 200
    assert b"Flat. Nothing here." in response.data


def test_rewards_page_was_removed(client):
    # The A1 rewards mock-up (hardcoded numbers) was removed in the final cleanup.
    assert client.get("/rewards").status_code == 404


def test_filter_breaks_no_match_returns_empty_list():
    breaks = load_breaks(Config.DATA_DIR)
    assert filter_breaks(breaks, q="not-a-real-break") == []


def test_find_break_returns_matching_record():
    breaks = load_breaks(Config.DATA_DIR)
    result = find_break(breaks, "rincon")
    assert result is not None
    assert result["name"] == "Rincon"


def test_find_break_returns_none_for_unknown_id():
    breaks = load_breaks(Config.DATA_DIR)
    assert find_break(breaks, "not-a-real-id") is None


def test_explore_has_view_details_link(client):
    response = client.get("/explore")
    assert b"/break/" in response.data


def test_break_detail_known_id(client, monkeypatch, fake_panel):
    import routes.main as main_module

    monkeypatch.setattr(main_module, "build_break_panel", lambda *a, **k: fake_panel())

    response = client.get("/break/south-jetty")
    assert response.status_code == 200
    assert b"South Jetty" in response.data
    assert b"Save this snapshot" in response.data


def test_break_detail_unknown_id(client):
    response = client.get("/break/not-a-real-id")
    assert response.status_code == 404
    assert b"not found" in response.data.lower()


def test_break_detail_survives_marine_data_with_missing_fields(client, monkeypatch, fake_panel):
    # A stored or live marine result without swell/wind-wave series must not
    # crash the chart (found while crawling every link for the final cleanup).
    import routes.main as main_module
    from services.external_common import live_result

    partial = live_result("Open-Meteo", {"hourly": {"time": ["2026-01-01T00:00"], "wave_height": [1.0],
                                                    "swell_wave_period": [11]}, "hourly_units": {}})
    monkeypatch.setattr(main_module, "build_break_panel", lambda *a, **k: fake_panel(marine=partial))
    response = client.get("/break/south-jetty")
    assert response.status_code == 200


def test_every_nav_link_works(client):
    html = client.get("/").get_data(as_text=True)
    for path in ("/", "/explore", "/readings", "/search", "/insights", "/decide", "/activity"):
        assert f'href="{path}"' in html
        assert client.get(path, follow_redirects=True).status_code in (200, 503), path
