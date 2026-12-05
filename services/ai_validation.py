"""Validate Claude's structured answer before it is shown or stored (A5).

Fail closed: the output is accepted only if every rule passes. The JSON
schema in the API request makes a well-formed answer very likely, but this
module still checks everything, because the app must never assume a model
response is correct (refusals, truncation and schema drift all happen).

validate_output() returns (output, errors, unsupported_numbers):
- errors non-empty  -> rejected: nothing is shown as an answer.
- unsupported_numbers non-empty -> flagged: shown with a warning, since the
  number check can also catch harmless things like dates written differently.
"""

import json
import re

from services.ai_prompts import CONFIDENCES, FORECAST_CHECKS

MAX_SUMMARY_CHARS = 1200
MAX_POINT_CHARS = 300
MAX_POINTS = 5
MAX_MISSING = 6

# A "-" is a minus sign only when no digit comes right before it, so ranges
# like "11-12 s" or "19:20-19:21" read as 12 and 19, not -12 and -19.
NUMBER_RE = re.compile(r"(?<!\d)-?\d+(?:\.\d+)?")
# Tags like <b> or <script, or a javascript: link. Model text is always
# escaped by Jinja too; this rejects it before it is even stored.
MARKUP_RE = re.compile(r"<\s*/?\s*[a-z!]|javascript:", re.IGNORECASE)
SECRET_RE = re.compile(r"sk-ant-|ANTHROPIC_API_KEY|DB_PASSWORD")


def _numbers(text):
    return [float(n) for n in NUMBER_RE.findall(text)]


def find_unsupported_numbers(answer, context):
    """Return numbers in the answer that don't appear in the context.

    A number counts as supported if some context number is within 0.05 of
    it, so "5.9" matches "5.9" but "8" doesn't match "5.9". Small whole
    numbers (0-3) are ignored because they are usually counts like "two
    sources" written as digits.
    """
    available = _numbers(context)
    unsupported = []
    for n in _numbers(answer):
        if n.is_integer() and 0 <= n <= 3:
            continue
        if not any(abs(n - a) <= 0.05 for a in available):
            unsupported.append(n)
    return unsupported


def _text_ok(value, name, limit, errors):
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{name} is missing or empty.")
        return False
    if len(value) > limit:
        errors.append(f"{name} is longer than {limit} characters.")
    if MARKUP_RE.search(value):
        errors.append(f"{name} contains HTML or a script link.")
    if SECRET_RE.search(value):
        errors.append(f"{name} mentions a secret or credential.")
    return True


def validate_output(raw_text, allowed_ids, context):
    """Parse and check one answer. See the module docstring for the result."""
    try:
        data = json.loads(raw_text)
    except (TypeError, ValueError):
        return None, ["The answer is not valid JSON."], []
    if not isinstance(data, dict):
        return None, ["The answer is not a JSON object."], []

    errors = []
    _text_ok(data.get("summary"), "summary", MAX_SUMMARY_CHARS, errors)

    points = data.get("key_points")
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
        errors.append(f"key_points must be a list of 1 to {MAX_POINTS} items.")
        points = []
    for i, item in enumerate(points, start=1):
        if not isinstance(item, dict):
            errors.append(f"key point {i} is not an object.")
            continue
        _text_ok(item.get("point"), f"key point {i}", MAX_POINT_CHARS, errors)
        ids = item.get("supporting_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(x, int) for x in ids):
            errors.append(f"key point {i} has no supporting record ids.")
        elif not set(ids) <= set(allowed_ids):
            errors.append(f"key point {i} cites records that were not retrieved: {sorted(set(ids) - set(allowed_ids))}.")

    if data.get("forecast_check") not in FORECAST_CHECKS:
        errors.append("forecast_check is not an allowed value.")
    if data.get("confidence") not in CONFIDENCES:
        errors.append("confidence is not an allowed value.")

    missing = data.get("missing_information")
    if not isinstance(missing, list) or len(missing) > MAX_MISSING:
        errors.append(f"missing_information must be a list of at most {MAX_MISSING} items.")
        missing = []
    for i, item in enumerate(missing, start=1):
        _text_ok(item, f"missing item {i}", MAX_POINT_CHARS, errors)

    if errors:
        return None, errors, []

    output = {key: data[key] for key in ("summary", "key_points", "forecast_check", "confidence", "missing_information")}
    all_text = " ".join([output["summary"], *(p["point"] for p in output["key_points"]), *output["missing_information"]])
    return output, [], find_unsupported_numbers(all_text, context)
