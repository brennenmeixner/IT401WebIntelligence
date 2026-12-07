"""Decision support: which break to surf, and Go / Wait / Skip (A6).

Builds on A5, never replaces it:
  retrieve   reading_service.latest_readings_for_break() (stored readings only)
  intelligence  ai_service.latest_generation() (the A5 summary of each break:
             forecast_check, confidence, cited key points, missing info)
  decide     this module: score each break with stated rules, rate confidence
             with stated rules, pick a recommendation and two alternatives,
             explain each with the readings it used, and compare them.
  record     log_decision() / record_decision() / record_outcome() store what
             was shown and what the user did (the Decision model).

Every rule and threshold is a constant below, so the README, the page and
the code say the same thing. No API calls happen here, so the page is free
and fast; when AI summaries are missing, the rules still work and the
confidence drops to low and says why.
"""

import logging
from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models.decision import ACTION_ACCEPTED, ACTION_ALTERNATIVE, ACTIONS, Decision
from models.reading import utc_now
from services.ai_service import latest_generation
from services.reading_service import hourly_at, latest_readings_for_break

log = logging.getLogger(__name__)

# --- User criteria (the "what matters to me" controls) ---------------------
SIZES = {"small": (1.0, 3.0), "medium": (2.0, 6.0), "big": (5.0, 12.0)}  # wave height range, ft
DEFAULT_SIZE = "medium"

# --- Scoring rules ---------------------------------------------------------
MIN_PERIOD_S = 10    # longer-period swell has more power and shape
MAX_WIND_KT = 12     # South Jetty's own profile: "anything over 12kt onshore and it's gone"
POINTS = {"wave": 2, "period": 1, "wind": 2, "forecast_check": 1}
ALERT_PENALTY = -3   # an NWS alert (e.g. Beach Hazards) pulls a Go down to Wait or Skip
GO_SCORE = 3         # score >= 3 -> Go; 0..2 -> Wait; below 0 -> Skip
VERDICT_RANK = {"Go": 2, "Wait": 1, "Skip": 0}

# --- Confidence rules -------------------------------------------------------
MAX_DATA_AGE_H = 48      # older readings are ignored (treated as missing)
HIGH_MAX_AGE_H = 3       # high confidence needs readings at most 3 h old
LOW_AGE_H = 12           # readings older than 12 h -> low confidence
AI_MAX_AGE_H = 24        # an A5 summary older than this doesn't count
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1, "unknown": 0}

KM_H_TO_KT = 0.539957
M_TO_FT = 3.28084

# Stored sources each factor is read from.
MARINE, WEATHER, ALERTS = "open-meteo-marine", "open-meteo-weather", "noaa-nws-alerts"
BUOY = "noaa-ndbc-realtime"


def parse_criteria(args):
    """The user's criteria from the query string, whitelisted."""
    size = args.get("size") if args.get("size") in SIZES else DEFAULT_SIZE
    return {"size": size, "ignore_wind": args.get("ignore_wind") == "1"}


def _newest_by_source(readings):
    newest = {}
    for r in readings:  # already newest first
        newest.setdefault(r.source, r)
    return newest


def _round(value, digits=1):
    return round(float(value), digits) if value is not None else None


def _factor(key, label, value, unit, rule, status, points, reading, note):
    return {
        "key": key, "label": label, "value": value, "unit": unit, "rule": rule,
        "status": status, "points": points, "note": note,
        "reading_id": reading.id if reading is not None else None,
    }


def _measurements(newest):
    """Plain values pulled from the newest stored readings (None when missing)."""
    marine, weather, alerts, buoy = (newest.get(s) for s in (MARINE, WEATHER, ALERTS, BUOY))
    m_hourly = (marine.data_json or {}).get("hourly") if marine else None
    w_hourly = (weather.data_json or {}).get("hourly") if weather else None
    wave_m = hourly_at(m_hourly, "wave_height", marine.retrieved_at) if marine else None
    period = hourly_at(m_hourly, "swell_wave_period", marine.retrieved_at) if marine else None
    wind_kmh = hourly_at(w_hourly, "wind_speed_10m", weather.retrieved_at) if weather else None
    latest = (buoy.data_json or {}).get("latest") if buoy and isinstance(buoy.data_json, dict) else None
    return {
        "wave_ft": (_round(wave_m * M_TO_FT), marine) if wave_m is not None else (None, None),
        "period_s": (_round(period, 0), marine) if period is not None else (None, None),
        "wind_kt": (_round(wind_kmh * KM_H_TO_KT, 0), weather) if wind_kmh is not None else (None, None),
        "alerts": ((len(alerts.data_json) if isinstance(alerts.data_json, list) else 0), alerts) if alerts else (None, None),
        "buoy_ft": (latest.get("wave_height_ft"), buoy) if latest else (None, None),
        "buoy_time": latest.get("time_utc") if latest else None,
    }


def _score_factors(values, summary, criteria):
    """One factor row per rule: value, rule, pass/fail/missing, points, source reading."""
    lo, hi = SIZES[criteria["size"]]
    factors = []

    wave, src = values["wave_ft"]
    if wave is None:
        factors.append(_factor("wave", "Wave height", None, "ft", f"{lo:g}-{hi:g} ft ({criteria['size']})", "missing", 0, None,
                               "No stored wave forecast for this break."))
    else:
        ok = lo <= wave <= hi
        factors.append(_factor("wave", "Wave height", wave, "ft", f"{lo:g}-{hi:g} ft ({criteria['size']})",
                               "pass" if ok else "fail", POINTS["wave"] if ok else -POINTS["wave"], src,
                               f"{wave:g} ft is {'inside' if ok else ('below' if wave < lo else 'above')} your {lo:g}-{hi:g} ft range."))

    period, src = values["period_s"]
    if period is None:
        factors.append(_factor("period", "Swell period", None, "s", f">= {MIN_PERIOD_S} s", "missing", 0, None,
                               "No stored swell period for this break."))
    else:
        ok = period >= MIN_PERIOD_S
        factors.append(_factor("period", "Swell period", period, "s", f">= {MIN_PERIOD_S} s", "pass" if ok else "fail",
                               POINTS["period"] if ok else -POINTS["period"], src,
                               f"{period:g} s is {'long enough for' if ok else 'too short for'} clean, powerful waves."))

    wind, src = values["wind_kt"]
    # Ignoring wind only stops strong wind counting against a break; light wind still helps
    # (the first version scored ignored wind as 0, which made "ignore wind" lower every score).
    if criteria["ignore_wind"] and wind is not None and wind > MAX_WIND_KT:
        factors.append(_factor("wind", "Wind", wind, "kt", f"<= {MAX_WIND_KT} kt (ignored: your choice)", "ignored", 0, src,
                               f"{wind:g} kt is over {MAX_WIND_KT} kt, but you chose to ignore wind."))
    elif wind is None:
        factors.append(_factor("wind", "Wind", None, "kt", f"<= {MAX_WIND_KT} kt", "missing", 0, None,
                               "No stored wind forecast for this break."))
    else:
        ok = wind <= MAX_WIND_KT
        factors.append(_factor("wind", "Wind", wind, "kt", f"<= {MAX_WIND_KT} kt", "pass" if ok else "fail",
                               POINTS["wind"] if ok else -POINTS["wind"], src,
                               f"{wind:g} kt is {'light enough' if ok else 'strong enough to blow it out'}."))

    alerts, src = values["alerts"]
    if alerts is None:
        factors.append(_factor("alerts", "NWS alerts", None, "", "none active", "missing", 0, None,
                               "No stored NWS alert check for this break."))
    else:
        ok = alerts == 0
        factors.append(_factor("alerts", "NWS alerts", alerts, "", "none active", "pass" if ok else "fail",
                               0 if ok else ALERT_PENALTY, src,
                               "No active alerts." if ok else f"{alerts} active alert(s), e.g. hazardous beach conditions."))

    check = (summary or {}).get("forecast_check")
    if check in ("agrees", "disagrees", "mixed"):
        pts = {"agrees": POINTS["forecast_check"], "mixed": 0, "disagrees": -POINTS["forecast_check"]}[check]
        status = {"agrees": "pass", "mixed": "mixed", "disagrees": "fail"}[check]
        factors.append(_factor("forecast_check", "Forecast vs buoy (AI)", check, "", "agrees", status, pts, None,
                               f"The AI summary found the forecast {check} with observations."))
        factors[-1]["generation_id"] = summary["generation_id"]
    else:
        factors.append(_factor("forecast_check", "Forecast vs buoy (AI)", None, "", "agrees", "missing", 0, None,
                               "No recent AI summary compared the forecast with observations."
                               if summary is None else "The AI summary had no forecast/observation pair to compare."))
        if summary is not None:
            factors[-1]["generation_id"] = summary["generation_id"]
    return factors


def _verdict(factors):
    by_key = {f["key"]: f for f in factors}
    if by_key["wave"]["status"] == "missing" and by_key["wind"]["value"] is None:
        return None, None  # nothing measured: no verdict (confidence "unknown")
    score = sum(f["points"] for f in factors)
    verdict = "Go" if score >= GO_SCORE else ("Wait" if score >= 0 else "Skip")
    return verdict, score


def _confidence(verdict, factors, summary, age_h):
    """Confidence level + the reasons for it. Rules (also in the README):
    unknown: no wave or wind data, so no verdict.
    low:     no A5 summary in the last 24 h, the summary's own confidence is
             low, forecast and buoy disagree, readings older than 12 h, or 2+
             factors missing.
    high:    the summary's own confidence is high, forecast agrees, readings
             <= 3 h old, nothing missing, and the summary passed the number check.
    medium:  everything else.
    """
    if verdict is None:
        return "unknown", ["No recent wave or wind readings for this break, so there is no verdict."]
    missing = [f["label"].lower() for f in factors if f["status"] == "missing"]
    low = []
    if summary is None:
        low.append(f"no AI summary of this break in the last {AI_MAX_AGE_H} h")
    elif summary["confidence"] == "low":
        low.append("the AI summary rated its own confidence low")
    if summary and summary["forecast_check"] == "disagrees":
        low.append("the forecast and the buoy disagree")
    if age_h is not None and age_h > LOW_AGE_H:
        low.append(f"the readings are {age_h:.0f} h old")
    if len(missing) >= 2:
        low.append(f"{len(missing)} factors are missing ({', '.join(missing)})")
    if low:
        return "low", low

    short = []  # summary exists and its confidence is medium/high here (else low above)
    # Never more sure than the AI summary itself (the first version allowed high on an AI
    # "medium", while the AI was pointing out that the buoy wave reading was days old).
    if summary["confidence"] != "high":
        gap = summary["missing_information"][0] if summary["missing_information"] else None
        short.append(f"the AI summary rated its confidence {summary['confidence']}"
                     + (f" (top gap it names: {gap})" if gap else ""))
    if summary["forecast_check"] != "agrees":
        short.append(f"the forecast check is {summary['forecast_check'].replace('_', ' ')}")
    if age_h is None or age_h > HIGH_MAX_AGE_H:
        short.append(f"the readings are {age_h:.0f} h old (high needs {HIGH_MAX_AGE_H} h or less)" if age_h is not None
                     else "the age of the readings is unknown")
    if missing:
        short.append(f"{missing[0]} is missing")
    if summary["status"] == "flagged":
        short.append("the AI summary has a number-check warning")
    if short:
        return "medium", short
    return "high", ["recent forecast and buoy agree, every factor is present, and the readings are fresh"]


def _summary_of(generation, now):
    """The parts of an A5 generation decision support uses (None if missing or stale)."""
    if generation is None or not generation.output_json:
        return None
    if now - generation.created_at > timedelta(hours=AI_MAX_AGE_H):
        return None
    out = generation.output_json
    return {
        "generation_id": generation.id,
        "status": generation.status,
        "created_at": generation.created_at.strftime("%Y-%m-%d %H:%M"),
        "summary": out["summary"],
        "key_points": out["key_points"],
        "forecast_check": out["forecast_check"],
        "confidence": out["confidence"],
        "missing_information": out["missing_information"],
        "input_reading_ids": generation.input_reading_ids or [],
    }


def _explain(option):
    """A plain sentence: what, why, what's against it, how much evidence, how sure."""
    pro = [f["note"] for f in option["factors"] if f["status"] == "pass"]
    con = [f["note"] for f in option["factors"] if f["status"] in ("fail", "mixed")]
    parts = [f"{option['verdict']} at {option['name']}."]
    if pro:
        parts.append("For it: " + " ".join(pro))
    if con:
        parts.append("Against it: " + " ".join(con))
    parts.append(f"Based on {option['evidence_count']} saved reading(s)"
                 + (f" and AI summary #{option['summary']['generation_id']}." if option["summary"] else ", with no recent AI summary."))
    parts.append(f"Confidence {option['confidence']} because {'; '.join(option['confidence_reasons'])}.")
    return " ".join(parts)


def build_option(break_record, criteria, now):
    """Everything known about one break as a plain dict (stored as JSON in Decision)."""
    newest = {s: r for s, r in _newest_by_source(latest_readings_for_break(break_record["id"])).items()
              if now - r.retrieved_at <= timedelta(hours=MAX_DATA_AGE_H)}
    values = _measurements(newest)
    summary = _summary_of(latest_generation(break_record["id"]), now)
    factors = _score_factors(values, summary, criteria)
    verdict, score = _verdict(factors)

    used = [r for r in (values[k][1] for k in ("wave_ft", "period_s", "wind_kt", "alerts")) if r is not None]
    age_h = round(max((now - r.retrieved_at).total_seconds() for r in used) / 3600, 1) if used else None
    confidence, reasons = _confidence(verdict, factors, summary, age_h)
    evidence = {r.id for r in used} | set(summary["input_reading_ids"] if summary else [])

    option = {
        "break_id": break_record["id"],
        "name": break_record["name"],
        "orientation": break_record.get("orientation"),
        "profile": break_record.get("factors"),
        "verdict": verdict,
        "score": score,
        "confidence": confidence,
        "confidence_reasons": reasons,
        "factors": factors,
        "buoy_ft": values["buoy_ft"][0],
        "buoy_reading_id": values["buoy_ft"][1].id if values["buoy_ft"][1] else None,
        "buoy_time": values["buoy_time"],  # the observation's own time; the feed can lag by days
        "summary": summary,
        "data_age_h": age_h,
        "evidence_count": len(evidence),
    }
    option["explanation"] = _explain(option) if verdict else reasons[0]
    return option


def _rank_key(option):
    return (VERDICT_RANK[option["verdict"]], option["score"], CONFIDENCE_RANK[option["confidence"]])


def _value(option, key):
    return next((f["value"] for f in option["factors"] if f["key"] == key and f["status"] != "ignored"), None)


def tradeoffs(primary, alt, criteria):
    """What the alternative does better and worse than the recommendation."""
    pros, cons = [], []
    lo, hi = SIZES[criteria["size"]]
    mid = (lo + hi) / 2

    def compare(better, text):
        if better is None:
            return
        (pros if better else cons).append(text)

    a, p = _value(alt, "wind"), _value(primary, "wind")
    if a is not None and p is not None and a != p:
        compare(a < p, f"{'lighter' if a < p else 'more'} wind ({a:g} kt vs {p:g} kt)")
    a, p = _value(alt, "wave"), _value(primary, "wave")
    if a is not None and p is not None and abs(a - mid) != abs(p - mid):
        compare(abs(a - mid) < abs(p - mid), f"waves {'closer to' if abs(a - mid) < abs(p - mid) else 'further from'} "
                                             f"your size ({a:g} ft vs {p:g} ft)")
    a, p = _value(alt, "period"), _value(primary, "period")
    if a is not None and p is not None and a != p:
        compare(a > p, f"{'longer' if a > p else 'shorter'} period ({a:g} s vs {p:g} s)")
    a, p = _value(alt, "alerts"), _value(primary, "alerts")
    if a is not None and p is not None and a != p:
        compare(a < p, f"{'fewer' if a < p else 'more'} alerts ({a} vs {p})")
    a, p = CONFIDENCE_RANK[alt["confidence"]], CONFIDENCE_RANK[primary["confidence"]]
    if a != p:
        compare(a > p, f"{'higher' if a > p else 'lower'} confidence ({alt['confidence']} vs {primary['confidence']})")
    if alt["score"] < primary["score"]:
        cons.append(f"lower score ({alt['score']} vs {primary['score']})")
    return pros, cons


def build_decision(breaks, criteria, now=None):
    """Score every break, pick the recommendation and alternatives.

    Returns {"state", "criteria", "options", "primary", "alternatives"}.
    state: "ok" (2+ breaks with data), "single" (only one: no comparison),
    "no_data" (nothing to recommend), "error" (database unavailable).
    """
    now = now or utc_now()
    try:
        options = [build_option(b, criteria, now) for b in breaks]
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Decision support could not read stored readings")
        return {"state": "error", "criteria": criteria, "options": [], "primary": None, "alternatives": []}

    ranked = sorted((o for o in options if o["verdict"]), key=_rank_key, reverse=True)
    unknown = [o for o in options if not o["verdict"]]
    for i, o in enumerate(ranked, start=1):
        o["rank"] = i
    result = {"criteria": criteria, "options": ranked + unknown, "alternatives": [],
              "primary": ranked[0] if ranked else None}
    if not ranked:
        result["state"] = "no_data"
        return result
    result["state"] = "ok" if len(ranked) > 1 else "single"

    primary, rest = ranked[0], ranked[1:]
    picks = []
    if rest:
        picks.append((rest[0], "Runner-up", f"Next-highest ranked break (verdict {rest[0]['verdict']}, score {rest[0]['score']})."))
        others = rest[1:]
        if others:
            certain = max(others, key=lambda o: (CONFIDENCE_RANK[o["confidence"]], o["score"]))
            picks.append((certain, "Most certain", f"Highest confidence ({certain['confidence']}) of the remaining breaks."))
    for option, role, why in picks:
        pros, cons = tradeoffs(primary, option, criteria)
        result["alternatives"].append({"break_id": option["break_id"], "role": role, "why": why, "pros": pros, "cons": cons})
    return result


# ---------------------------------------------------------------------------
# Telemetry: storing what was shown and what the user did
# ---------------------------------------------------------------------------

def _commit():
    try:
        db.session.commit()
        return True
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not save decision telemetry")
        return False


def log_decision(result, session_id):
    """Store what was shown (slide 17 "Show"). Returns the Decision, or None if the DB is down."""
    primary = result["primary"]
    gen_ids = sorted({o["summary"]["generation_id"] for o in result["options"] if o.get("summary")})
    decision = Decision(
        session_id=session_id,
        criteria_json=result["criteria"],
        recommended_break_id=primary["break_id"] if primary else None,
        recommended_verdict=primary["verdict"] if primary else None,
        recommended_score=primary["score"] if primary else None,
        recommended_confidence=primary["confidence"] if primary else None,
        alternatives_json=result["alternatives"],
        options_json=result["options"],
        generation_ids=gen_ids,
    )
    db.session.add(decision)
    return decision if _commit() else None


def _own(decision_id, session_id):
    decision = db.session.get(Decision, decision_id)
    if decision is None or not session_id or decision.session_id != session_id:
        return None
    return decision


def _rating(value):
    """Optional 1-5 rating from a form: (number or None, error or None)."""
    if value in (None, ""):
        return None, None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None, "Rating must be a number from 1 to 5."
    return (number, None) if 1 <= number <= 5 else (None, "Rating must be from 1 to 5.")


MAX_COMMENT = 500


def record_decision(decision_id, session_id, form):
    """Accept / reject / pick an alternative, with optional rating and comment.

    Returns (ok, message). Only the browser that was shown the recommendation
    may answer it. Rating and comment are optional (missing feedback is fine).
    """
    try:
        decision = _own(decision_id, session_id)
        if decision is None:
            return False, "This recommendation belongs to another browser, so the decision wasn't saved."
        action = form.get("action")
        if action not in ACTIONS:
            return False, "Choose accept, reject or an alternative."
        ranks = {o["break_id"]: o.get("rank") for o in decision.options_json or [] if o.get("verdict")}
        if action == ACTION_ACCEPTED:
            if not decision.recommended_break_id:
                return False, "There was no recommendation to accept."
            selected = decision.recommended_break_id
        elif action == ACTION_ALTERNATIVE:
            selected = form.get("selected_break_id")
            if selected not in ranks or selected == decision.recommended_break_id:
                return False, "Pick one of the other breaks in the comparison."
        else:
            selected = None
        rating, error = _rating(form.get("rating"))
        if error:
            return False, error
        comment = " ".join((form.get("comment") or "").split())
        if len(comment) > MAX_COMMENT:
            return False, f"Keep the comment under {MAX_COMMENT} characters."

        decision.action = action
        decision.selected_break_id = selected
        decision.selected_rank = ranks.get(selected)
        decision.rating = rating
        decision.comment = comment or None
        decision.decided_at = utc_now()
        if not _commit():
            return False, "The database is unavailable right now, so your decision wasn't saved."
        return True, "Decision saved. Thanks, this helps tune the recommendations."
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not record a decision")
        return False, "The database is unavailable right now, so your decision wasn't saved."


def undo_decision(decision_id, session_id):
    """Clear the user's decision so they can choose again (human control)."""
    try:
        decision = _own(decision_id, session_id)
        if decision is None:
            return False
        decision.action = decision.selected_break_id = decision.selected_rank = None
        decision.rating = decision.comment = decision.decided_at = None
        decision.went = decision.outcome_rating = decision.outcome_at = None
        return _commit()
    except SQLAlchemyError:
        db.session.rollback()
        return False


def record_outcome(decision_id, session_id, form):
    """After the session: did you go, and how was it (1-5, only if you went)."""
    try:
        decision = _own(decision_id, session_id)
        if decision is None or decision.action is None:
            return False, "Make a decision first, then report how it went."
        went = form.get("went")
        if went not in ("yes", "no"):
            return False, "Say whether you went."
        rating, error = _rating(form.get("outcome_rating"))
        if error:
            return False, error
        decision.went = went == "yes"
        decision.outcome_rating = rating if decision.went else None
        decision.outcome_at = utc_now()
        if not _commit():
            return False, "The database is unavailable right now, so the outcome wasn't saved."
        return True, "Outcome saved."
    except SQLAlchemyError:
        db.session.rollback()
        return False, "The database is unavailable right now, so the outcome wasn't saved."


def mark_evidence_viewed(decision_id, session_id):
    """Telemetry (slide 17 "Observe"): the user opened a record behind a recommendation."""
    try:
        decision = _own(decision_id, session_id)
        if decision is not None and not decision.viewed_evidence:
            decision.viewed_evidence = True
            _commit()
    except SQLAlchemyError:
        db.session.rollback()


def decision_stats(limit=50):
    """Recent decisions + totals for the history page, or (None, None) if the DB is down."""
    try:
        rows = list(db.session.execute(
            select(Decision).order_by(Decision.created_at.desc(), Decision.id.desc()).limit(limit)
        ).scalars())
        total, decided, accepted, rated, avg_rating, viewed, went, avg_outcome = db.session.execute(select(
            func.count(Decision.id),
            func.count(Decision.action),
            func.count(case((Decision.action == ACTION_ACCEPTED, 1))),
            func.count(Decision.rating),
            func.avg(Decision.rating),
            func.count(case((Decision.viewed_evidence.is_(True), 1))),
            func.count(case((Decision.went.is_(True), 1))),
            func.avg(Decision.outcome_rating),
        )).one()
        by_action = dict(db.session.execute(
            select(Decision.action, func.count(Decision.id)).where(Decision.action.is_not(None)).group_by(Decision.action)
        ).all())
        by_confidence = [
            {"confidence": c, "shown": n, "decided": d, "accepted": a}
            for c, n, d, a in db.session.execute(select(
                Decision.recommended_confidence,
                func.count(Decision.id),
                func.count(Decision.action),
                func.count(case((Decision.action == ACTION_ACCEPTED, 1))),
            ).group_by(Decision.recommended_confidence)).all()
        ]
    except SQLAlchemyError:
        db.session.rollback()
        log.exception("Could not load decision history")
        return None, None
    return rows, {
        "total": total, "decided": decided, "accepted": accepted, "by_action": by_action,
        "rated": rated, "avg_rating": avg_rating, "viewed": viewed, "went": went,
        "avg_outcome": avg_outcome, "by_confidence": by_confidence,
    }
