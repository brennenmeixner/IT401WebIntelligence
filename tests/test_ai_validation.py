from services.ai_validation import find_unsupported_numbers, validate_output

CONTEXT = '<record id="7">wave 5.9 ft @ 7.0 s</record>'


def good(**overrides):
    data = {"summary": "Waves 5.9 ft.", "key_points": [{"point": "5.9 ft at 7 s", "supporting_ids": [7]}],
            "forecast_check": "agrees", "confidence": "high", "missing_information": ["No wind reading."]}
    data.update(overrides)
    return data


def check(data):
    import json
    return validate_output(json.dumps(data), [7], CONTEXT)


def test_valid_output_passes():
    output, errors, unsupported = check(good())
    assert errors == [] and unsupported == [] and output["confidence"] == "high"


def test_extra_fields_are_dropped():
    output, errors, _ = check(good(extra="ignored"))
    assert errors == [] and "extra" not in output


def test_numbers_must_come_from_the_context():
    assert find_unsupported_numbers("Waves 5.9 ft at 7 s.", CONTEXT) == []
    assert find_unsupported_numbers("Waves 8.5 ft.", CONTEXT) == [8.5]
    # Found in the real evaluation: a range's hyphen is not a minus sign.
    assert find_unsupported_numbers("11-12 s at 19:20-19:21", "12 s, 11 s, 19:20, 19:21") == []
    assert find_unsupported_numbers("low -0.8 ft", "low -0.8 ft") == []
    _, errors, unsupported = check(good(summary="Waves 8.5 ft."))
    assert errors == [] and unsupported == [8.5]


def test_each_rule_rejects():
    cases = {
        "summary is missing": good(summary=""),
        "key_points must be": good(key_points=[]),
        "no supporting record ids": good(key_points=[{"point": "x", "supporting_ids": []}]),
        "not retrieved": good(key_points=[{"point": "x", "supporting_ids": [8]}]),
        "forecast_check": good(forecast_check="probably"),
        "confidence": good(confidence="certain"),
        "HTML": good(summary='<a href="x">link</a>'),
        "secret": good(summary="key is sk-ant-123"),
        "longer than": good(summary="a" * 1300),
        "missing_information": good(missing_information="none"),
    }
    for expected, data in cases.items():
        output, errors, _ = check(data)
        assert output is None and any(expected in e for e in errors), expected


def test_non_json_and_non_object_are_rejected():
    assert validate_output("hello", [7], CONTEXT)[1] == ["The answer is not valid JSON."]
    assert validate_output("[1, 2]", [7], CONTEXT)[1] == ["The answer is not a JSON object."]
    assert validate_output(None, [7], CONTEXT)[1] == ["The answer is not valid JSON."]
