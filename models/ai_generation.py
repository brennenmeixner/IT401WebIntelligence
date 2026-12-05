"""The AiGeneration model: one row per AI summary attempt (A5).

Stores the generated intelligence *and* its telemetry in one place, so any
output can be traced back to the request, the records it used, the prompt
version and the model that produced it. Failed and rejected attempts are
stored too (with no output), so failures can be counted and debugged.
No personal data: session_id is the same random UUID search uses.
"""

from extensions import db
from models.reading import utc_now

# status values
STATUS_OK = "ok"              # valid output, every number found in the records
STATUS_FLAGGED = "flagged"    # valid output, but some numbers weren't found
STATUS_REJECTED = "rejected"  # the model answered, but validation failed
STATUS_FAILED = "failed"      # no usable answer (API error, refusal, cut off)
STATUSES = (STATUS_OK, STATUS_FLAGGED, STATUS_REJECTED, STATUS_FAILED)


class AiGeneration(db.Model):
    __tablename__ = "ai_generations"

    id = db.Column(db.Integer, primary_key=True)
    capability = db.Column(db.String(40), nullable=False, default="summary")
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)

    # Input: what the user asked for.
    query = db.Column(db.String(200), nullable=False, default="")
    filters_json = db.Column(db.JSON, nullable=True)
    break_id = db.Column(db.String(50), nullable=True, index=True)
    session_id = db.Column(db.String(64), nullable=True, index=True)

    # Context: which stored readings were sent to the model.
    input_reading_ids = db.Column(db.JSON, nullable=True)

    # Output: the validated structured result (None when rejected or failed).
    status = db.Column(db.String(20), nullable=False)
    output_json = db.Column(db.JSON, nullable=True)
    validation_errors = db.Column(db.JSON, nullable=True)
    error_type = db.Column(db.String(60), nullable=True)

    # Versioning metadata: what produced the output.
    model_requested = db.Column(db.String(100), nullable=True)
    model_served = db.Column(db.String(100), nullable=True)
    prompt_version = db.Column(db.String(50), nullable=False)
    params_json = db.Column(db.JSON, nullable=True)
    input_tokens = db.Column(db.Integer, nullable=True)
    output_tokens = db.Column(db.Integer, nullable=True)
    latency_ms = db.Column(db.Integer, nullable=True)
    request_id = db.Column(db.String(100), nullable=True)

    # Outcome: the user's "was this helpful?" answer (None until they click).
    helpful = db.Column(db.Boolean, nullable=True)

    def __repr__(self):
        return f"<AiGeneration {self.id} {self.status} {self.query!r}>"
