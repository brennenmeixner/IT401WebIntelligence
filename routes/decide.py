"""Decision support pages (A6). Routes only parse the request, call decision_support, render."""

from flask import current_app, flash, redirect, render_template, request, url_for

from extensions import db
from models.decision import Decision
from routes.search import search_session_id
from services.breaks_service import load_breaks
from services.decision_support import (
    SIZES, build_decision, decision_stats, log_decision, mark_evidence_viewed, parse_criteria,
    record_decision, record_outcome, undo_decision,
)


def _page(decision_row, result, status=200):
    return render_template(
        "decide.html",
        d=decision_row,
        result=result,
        sizes=SIZES,
        own=decision_row is not None and decision_row.session_id == search_session_id(),
        ai_enabled=bool(current_app.config.get("ANTHROPIC_API_KEY")),
    ), status


def register_decide_routes(app):
    @app.route("/decide")
    def decide():
        """Build a fresh recommendation, store what is shown, then show it at its own URL."""
        criteria = parse_criteria(request.args)
        result = build_decision(load_breaks(current_app.config["DATA_DIR"]), criteria)
        if result["state"] == "error":
            return _page(None, result, 503)
        row = log_decision(result, search_session_id())
        if row is None:  # DB down while saving telemetry: still show the page, without feedback
            flash("Recommendation shown, but it couldn't be saved, so feedback is off for it.", "alert")
            return _page(None, result)
        # Redirect so a reload doesn't count as a second "shown" event.
        return redirect(url_for("decision_detail", decision_id=row.id))

    @app.route("/decide/<int:decision_id>")
    def decision_detail(decision_id):
        row = db.get_or_404(Decision, decision_id)
        options = row.options_json or []
        result = {
            "state": ("ok" if sum(1 for o in options if o.get("verdict")) > 1 else
                      "single" if row.recommended_break_id else "no_data"),
            "criteria": row.criteria_json or {},
            "options": options,
            "primary": next((o for o in options if o["break_id"] == row.recommended_break_id), None),
            "alternatives": row.alternatives_json or [],
        }
        return _page(row, result)

    @app.route("/decide/<int:decision_id>/decision", methods=["POST"])
    def decision_record(decision_id):
        ok, message = record_decision(decision_id, search_session_id(), request.form)
        flash(message, "success" if ok else "alert")
        return redirect(url_for("decision_detail", decision_id=decision_id))

    @app.route("/decide/<int:decision_id>/undo", methods=["POST"])
    def decision_undo(decision_id):
        if undo_decision(decision_id, search_session_id()):
            flash("Decision cleared. Choose again whenever you like.", "success")
        else:
            flash("That decision couldn't be changed.", "alert")
        return redirect(url_for("decision_detail", decision_id=decision_id))

    @app.route("/decide/<int:decision_id>/outcome", methods=["POST"])
    def decision_outcome(decision_id):
        ok, message = record_outcome(decision_id, search_session_id(), request.form)
        flash(message, "success" if ok else "alert")
        return redirect(url_for("decision_detail", decision_id=decision_id))

    @app.route("/decide/<int:decision_id>/evidence/<int:reading_id>")
    def decision_evidence(decision_id, reading_id):
        # Telemetry on a GET, the same documented exception as A4's result clicks:
        # it only sets a flag on this browser's own decision, then opens the record.
        mark_evidence_viewed(decision_id, search_session_id())
        return redirect(url_for("reading_detail", reading_id=reading_id))

    @app.route("/decide/history")
    def decision_history():
        rows, totals = decision_stats()
        breaks = {b["id"]: b for b in load_breaks(current_app.config["DATA_DIR"])}
        if rows is None:
            return render_template("decide_history.html", rows=None, totals=None, breaks=breaks), 503
        return render_template("decide_history.html", rows=rows, totals=totals, breaks=breaks)
