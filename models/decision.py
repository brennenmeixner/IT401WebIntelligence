"""The Decision model: one row per decision-support recommendation shown (A6).

Covers the slide 17 telemetry loop in one row:
- Show: what was recommended (break, verdict, score, confidence), the
  alternatives and the full comparison snapshot, the user's criteria and the
  A5 summaries (ai_generations ids) it was built from.
- Observe: whether the user opened the evidence behind it.
- Record: accept / reject / pick an alternative, rating, comment, and later
  the outcome (did they go, how was it).
No personal data: session_id is the same random UUID search and A5 use, and
the comment is optional free text capped at 500 characters.
"""

from extensions import db
from models.reading import utc_now

ACTION_ACCEPTED = "accepted"
ACTION_REJECTED = "rejected"
ACTION_ALTERNATIVE = "alternative"
ACTIONS = (ACTION_ACCEPTED, ACTION_REJECTED, ACTION_ALTERNATIVE)


class Decision(db.Model):
    __tablename__ = "decisions"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)  # when it was shown
    session_id = db.Column(db.String(64), nullable=True, index=True)

    # Show: what the user saw.
    criteria_json = db.Column(db.JSON, nullable=True)
    recommended_break_id = db.Column(db.String(50), nullable=True, index=True)  # None = no recommendation possible
    recommended_verdict = db.Column(db.String(10), nullable=True)
    recommended_score = db.Column(db.Integer, nullable=True)
    recommended_confidence = db.Column(db.String(10), nullable=True)
    alternatives_json = db.Column(db.JSON, nullable=True)
    options_json = db.Column(db.JSON, nullable=True)
    generation_ids = db.Column(db.JSON, nullable=True)

    # Observe.
    viewed_evidence = db.Column(db.Boolean, nullable=False, default=False)

    # Record: the user's decision (all optional until they act).
    action = db.Column(db.String(20), nullable=True)
    selected_break_id = db.Column(db.String(50), nullable=True)
    selected_rank = db.Column(db.Integer, nullable=True)  # 1 = the recommendation
    rating = db.Column(db.Integer, nullable=True)  # 1-5, how useful the recommendation was
    comment = db.Column(db.String(500), nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)

    # Outcome, reported after the session.
    went = db.Column(db.Boolean, nullable=True)
    outcome_rating = db.Column(db.Integer, nullable=True)  # 1-5, how the surf actually was
    outcome_at = db.Column(db.DateTime, nullable=True)

    def __repr__(self):
        return f"<Decision {self.id} {self.recommended_break_id} {self.action}>"
