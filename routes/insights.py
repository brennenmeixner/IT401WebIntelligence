"""AI summary pages (A5). Routes only parse the request, call ai_service, render."""

from flask import abort, current_app, flash, redirect, render_template, request, url_for

from extensions import db
from models.ai_generation import AiGeneration
from routes.search import search_params_from, search_session_id
from services.ai_prompts import MAX_RECORDS
from services.ai_service import generate_search_summary, input_readings, recent_generations, record_feedback
from services.breaks_service import load_breaks
from services.source_registry import SOURCE_LABELS


def register_insight_routes(app):
    @app.route("/search/summarize", methods=["POST"])
    def summarize_search():
        # Costs money and stores a row, so POST + CSRF (never a GET link).
        breaks = load_breaks(current_app.config["DATA_DIR"])
        outcome = generate_search_summary(
            request.form,
            breaks,
            api_key=current_app.config.get("ANTHROPIC_API_KEY"),
            model=current_app.config["ANTHROPIC_MODEL"],
            session_id=search_session_id(),
        )
        flash(outcome.message, "success" if outcome.ok else "alert")
        if request.form.get("next") == "decide":  # from the decision page: back to a fresh recommendation
            return redirect(url_for("decide", **{k: request.form[k] for k in ("size", "ignore_wind") if request.form.get(k)}))
        if outcome.generation is not None:
            return redirect(url_for("insight_detail", generation_id=outcome.generation.id))
        return redirect(url_for("search", **search_params_from(request.form)))

    @app.route("/insights")
    def insights():
        rows, totals = recent_generations()
        return render_template(
            "insights.html",
            rows=rows,
            totals=totals,
            breaks={b["id"]: b for b in load_breaks(current_app.config["DATA_DIR"])},
        )

    @app.route("/insights/<int:generation_id>")
    def insight_detail(generation_id):
        generation = db.get_or_404(AiGeneration, generation_id)
        return render_template(
            "insight_detail.html",
            g=generation,
            records=input_readings(generation),
            breaks={b["id"]: b for b in load_breaks(current_app.config["DATA_DIR"])},
            source_labels=SOURCE_LABELS,
            max_records=MAX_RECORDS,
            own=generation.session_id == search_session_id(),
        )

    @app.route("/insights/<int:generation_id>/feedback", methods=["POST"])
    def insight_feedback(generation_id):
        answer = request.form.get("helpful")
        if answer not in ("yes", "no"):
            abort(400)
        if record_feedback(generation_id, answer == "yes", search_session_id()):
            flash("Thanks, your feedback was saved.", "success")
        else:
            flash("Feedback couldn't be saved for this summary.", "alert")
        return redirect(url_for("insight_detail", generation_id=generation_id))
