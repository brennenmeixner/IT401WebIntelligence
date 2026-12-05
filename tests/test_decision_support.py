from datetime import datetime, timedelta

import pytest
from sqlalchemy.exc import SQLAlchemyError

from models.ai_generation import AiGeneration
from models.reading import Reading, utc_now
from services import decision_support as ds
from services.ai_prompts import PROMPT_VERSION, build_profiles
from services.external_common import live_result
from services.reading_service import hourly_at, save_panel_snapshot

MEDIUM = {"size": "medium", "ignore_wind": False}


def brk(south_jetty, break_id, name):
    return {**south_jetty, "id": break_id, "name": name, "factors": f"{name} profile."}


def weather(wind_kmh):
    return live_result("Open-Meteo", {"hourly": {"time": ["2026-01-01T00:00"], "wind_speed_10m": [wind_kmh]}, "hourly_units": {}})


def summary(db, break_id, check="agrees", confidence="medium", status="ok", age_h=0):
    g = AiGeneration(break_id=break_id, status=status, prompt_version=PROMPT_VERSION, input_reading_ids=[],
                     created_at=utc_now() - timedelta(hours=age_h),
                     output_json={"summary": "S.", "key_points": [], "forecast_check": check,
                                  "confidence": confidence, "missing_information": []})
    db.session.add(g)
    db.session.commit()
    return g


@pytest.fixture
def two_breaks(db, south_jetty, fake_panel):
    """South Jetty: good (score 5, Go). Rincon: strong wind (22 kt), Wait."""
    sj, rin = south_jetty, brk(south_jetty, "rincon", "Rincon")
    save_panel_snapshot(sj, fake_panel())
    save_panel_snapshot(rin, fake_panel(weather=weather(40.0)))
    return [sj, rin]


def test_hourly_at_picks_the_hour_of_retrieval_not_midnight():
    hourly = {"time": ["2026-11-28T00:00", "2026-11-28T11:00"], "wave_height": [1.0, 2.0]}
    assert hourly_at(hourly, "wave_height", datetime(2026, 11, 28, 19, 20)) == 2.0  # 19:20 UTC = 11:20 PST
    assert hourly_at(hourly, "wave_height") == 1.0            # no time: first value (old behavior)
    assert hourly_at(hourly, "missing") is None


def test_parse_criteria_whitelists():
    assert ds.parse_criteria({"size": "huge", "ignore_wind": "yes"}) == MEDIUM
    assert ds.parse_criteria({"size": "big", "ignore_wind": "1"}) == {"size": "big", "ignore_wind": True}


def test_ranks_breaks_and_explains_with_evidence(db, two_breaks):
    result = ds.build_decision(two_breaks, MEDIUM)
    assert result["state"] == "ok"
    p = result["primary"]
    assert (p["break_id"], p["verdict"], p["score"]) == ("south-jetty", "Go", 5)
    factors = {f["key"]: f for f in p["factors"]}
    assert factors["wave"]["value"] == 3.3 and factors["wave"]["status"] == "pass"
    assert factors["wind"]["value"] == 5 and factors["wind"]["reading_id"] is not None
    assert factors["forecast_check"]["status"] == "missing"
    assert "Go at South Jetty" in p["explanation"] and "3.3 ft is inside" in p["explanation"]

    rincon = result["options"][1]
    assert rincon["verdict"] == "Wait" and {f["key"]: f for f in rincon["factors"]}["wind"]["status"] == "fail"
    alt = result["alternatives"][0]
    assert alt["role"] == "Runner-up" and alt["break_id"] == "rincon"
    assert any("more wind" in c for c in alt["cons"])


def test_ignore_wind_only_stops_strong_wind_counting_against(db, two_breaks):
    result = ds.build_decision(two_breaks, {"size": "medium", "ignore_wind": True})
    by_id = {o["break_id"]: o for o in result["options"]}
    assert {f["key"]: f for f in by_id["rincon"]["factors"]}["wind"]["status"] == "ignored"
    assert by_id["rincon"]["score"] == 3                       # 22 kt no longer costs -2
    assert by_id["south-jetty"]["score"] == 5                  # light wind still counts +2


def test_alert_pulls_a_go_down(db, south_jetty, fake_panel):
    save_panel_snapshot(south_jetty, fake_panel(nws_alerts=live_result("NWS", [{"event": "Beach Hazards"}])))
    p = ds.build_decision([south_jetty], MEDIUM)["primary"]
    assert p["score"] == 2 and p["verdict"] == "Wait"


def test_size_preference_changes_the_wave_factor(db, two_breaks):
    p = ds.build_decision(two_breaks, {"size": "big", "ignore_wind": False})["primary"]
    wave = {f["key"]: f for f in p["factors"]}["wave"]
    assert wave["status"] == "fail" and "below" in wave["note"]


def test_confidence_low_without_ai_summary(db, two_breaks):
    p = ds.build_decision(two_breaks, MEDIUM)["primary"]
    assert p["confidence"] == "low"
    assert any("no AI summary" in r for r in p["confidence_reasons"])


def test_confidence_high_with_fresh_agreeing_summary(db, two_breaks):
    summary(db, "south-jetty", check="agrees", confidence="high")
    p = ds.build_decision(two_breaks, MEDIUM)["primary"]
    assert p["confidence"] == "high" and p["score"] == 6
    assert p["summary"]["forecast_check"] == "agrees"


@pytest.mark.parametrize("kwargs, reason", [
    ({"check": "disagrees"}, "disagree"),
    ({"confidence": "low"}, "rated its own confidence low"),
])
def test_confidence_low_rules(db, two_breaks, kwargs, reason):
    summary(db, "south-jetty", **kwargs)
    p = next(o for o in ds.build_decision(two_breaks, MEDIUM)["options"] if o["break_id"] == "south-jetty")
    assert p["confidence"] == "low" and any(reason in r for r in p["confidence_reasons"])


def test_confidence_never_exceeds_the_ai_summary(db, two_breaks):
    summary(db, "south-jetty", check="agrees", confidence="medium")
    p = ds.build_decision(two_breaks, MEDIUM)["primary"]
    assert p["confidence"] == "medium" and any("rated its confidence medium" in r for r in p["confidence_reasons"])


def test_confidence_medium_names_what_is_short(db, two_breaks):
    summary(db, "south-jetty", check="mixed")
    p = ds.build_decision(two_breaks, MEDIUM)["primary"]
    assert p["confidence"] == "medium" and any("mixed" in r for r in p["confidence_reasons"])


def test_stale_summary_is_ignored(db, two_breaks):
    summary(db, "south-jetty", age_h=30)
    assert ds.build_decision(two_breaks, MEDIUM)["primary"]["summary"] is None


def test_old_readings_lower_confidence_and_very_old_are_ignored(db, two_breaks):
    summary(db, "south-jetty", check="agrees", confidence="high")
    later = utc_now() + timedelta(hours=13)
    p = next(o for o in ds.build_decision(two_breaks, MEDIUM, now=later)["options"] if o["break_id"] == "south-jetty")
    assert p["confidence"] == "low" and any("h old" in r for r in p["confidence_reasons"])
    result = ds.build_decision(two_breaks, MEDIUM, now=utc_now() + timedelta(hours=49))
    assert result["state"] == "no_data" and result["primary"] is None


def test_no_data_gives_no_recommendation(db, south_jetty):
    result = ds.build_decision([south_jetty], MEDIUM)
    assert result["state"] == "no_data" and result["primary"] is None
    assert result["options"][0]["confidence"] == "unknown"


def test_single_break_has_no_comparison(db, south_jetty, fake_panel):
    save_panel_snapshot(south_jetty, fake_panel())
    result = ds.build_decision([south_jetty, brk(south_jetty, "rincon", "Rincon")], MEDIUM)
    assert result["state"] == "single" and result["alternatives"] == []


def test_three_breaks_give_two_alternatives(db, two_breaks, south_jetty, fake_panel):
    oxnard = brk(south_jetty, "oxnard-shores", "Oxnard Shores")
    save_panel_snapshot(oxnard, fake_panel(weather=weather(30.0)))
    summary(db, "oxnard-shores", check="mixed")
    result = ds.build_decision(two_breaks + [oxnard], MEDIUM)
    roles = [a["role"] for a in result["alternatives"]]
    assert roles == ["Runner-up", "Most certain"]


def test_database_error_is_handled(db, south_jetty, monkeypatch):
    def boom(*a, **k):
        raise SQLAlchemyError("down")
    monkeypatch.setattr(ds, "latest_readings_for_break", boom)
    assert ds.build_decision([south_jetty], MEDIUM)["state"] == "error"


def test_break_profile_goes_into_the_prompt(db, south_jetty, fake_panel):
    save_panel_snapshot(south_jetty, fake_panel())
    used = db.session.query(Reading).all()
    text = build_profiles(used, {"south-jetty": {**south_jetty, "factors": "Over 12kt & <b>gone</b>"}})
    assert text.count("<break_profile ") == 1                 # one per break, not per record
    assert 'faces="SW"' in text and "&lt;b&gt;" in text and "&amp;" in text
    assert build_profiles(used, {}) == ""
    assert PROMPT_VERSION == "search-summary-v4"


# --- telemetry -------------------------------------------------------------

def logged(db, two_breaks, sid="s1"):
    return ds.log_decision(ds.build_decision(two_breaks, MEDIUM), sid)


def test_log_decision_stores_what_was_shown(db, two_breaks):
    d = logged(db, two_breaks)
    assert (d.recommended_break_id, d.recommended_verdict, d.recommended_confidence) == ("south-jetty", "Go", "low")
    assert d.alternatives_json[0]["break_id"] == "rincon" and len(d.options_json) == 2
    assert d.action is None and d.viewed_evidence is False


@pytest.mark.parametrize("form, ok, selected, rank", [
    ({"action": "accepted", "rating": "4", "comment": " great  call "}, True, "south-jetty", 1),
    ({"action": "alternative", "selected_break_id": "rincon"}, True, "rincon", 2),
    ({"action": "rejected"}, True, None, None),
    ({"action": "alternative", "selected_break_id": "south-jetty"}, False, None, None),
    ({"action": "alternative", "selected_break_id": "nowhere"}, False, None, None),
    ({"action": "accepted", "rating": "9"}, False, None, None),
    ({"action": "accepted", "comment": "x" * 501}, False, None, None),
    ({"action": "maybe"}, False, None, None),
])
def test_record_decision_validates(db, two_breaks, form, ok, selected, rank):
    d = logged(db, two_breaks)
    result, message = ds.record_decision(d.id, "s1", form)
    assert result is ok, message
    if ok:
        assert (d.selected_break_id, d.selected_rank) == (selected, rank) and d.decided_at is not None
    else:
        assert d.action is None


def test_record_decision_keeps_feedback(db, two_breaks):
    d = logged(db, two_breaks)
    ds.record_decision(d.id, "s1", {"action": "accepted", "rating": "4", "comment": " great  call "})
    assert (d.rating, d.comment) == (4, "great call")


def test_other_browser_cannot_decide(db, two_breaks):
    d = logged(db, two_breaks)
    ok, _ = ds.record_decision(d.id, "someone-else", {"action": "accepted"})
    assert not ok and d.action is None


def test_undo_and_outcome(db, two_breaks):
    d = logged(db, two_breaks)
    assert not ds.record_outcome(d.id, "s1", {"went": "yes"})[0]  # decide first
    ds.record_decision(d.id, "s1", {"action": "accepted"})
    assert not ds.record_outcome(d.id, "s1", {"went": "maybe"})[0]
    assert ds.record_outcome(d.id, "s1", {"went": "yes", "outcome_rating": "5"})[0]
    assert (d.went, d.outcome_rating) == (True, 5)
    assert ds.undo_decision(d.id, "s1")
    assert d.action is None and d.went is None


def test_stats(db, two_breaks):
    d = logged(db, two_breaks)
    ds.record_decision(d.id, "s1", {"action": "accepted", "rating": "5"})
    logged(db, two_breaks)
    rows, totals = ds.decision_stats()
    assert len(rows) == 2 and totals["total"] == 2 and totals["accepted"] == 1 and totals["avg_rating"] == 5
    assert totals["by_confidence"] == [{"confidence": "low", "shown": 2, "decided": 1, "accepted": 1}]
