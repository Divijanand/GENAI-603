import json
from unittest.mock import patch

import httpx
from google.genai import errors

from ai.fallback_feedback import generate_fallback_feedback
from ai.llm_feedback import generate_feedback, validate_feedback

code = "print(score)"
analysis = {
    "issues": [
        {
            "source": "Ruff",
            "type": "F821",
            "category": "name",
            "line": 1,
            "message": "Undefined name `score`",
        }
    ]
}

expected = generate_fallback_feedback(analysis)
for failure in [
    httpx.ConnectError("offline"),
    httpx.ReadTimeout("timeout"),
    KeyError("GEMINI_API_KEY"),
    errors.ServerError(
        503, {"error": {"code": 503, "message": "Unavailable", "status": "UNAVAILABLE"}}
    ),
]:
    with patch("ai.llm_feedback.request_gemini", side_effect=failure):
        assert generate_feedback(code, analysis) == expected

for raw in [None, "", "  ", "not JSON", "{}", '{"feedback": []}']:
    with patch("ai.llm_feedback.request_gemini", return_value=raw):
        assert generate_feedback(code, analysis) == expected

valid = generate_fallback_feedback(analysis)
valid["feedback"][0]["explanation"] = "Simulated valid AI explanation"
with patch("ai.llm_feedback.request_gemini", return_value=json.dumps(valid)):
    result = generate_feedback(code, analysis)
    assert result == valid and result != expected
    assert validate_feedback(analysis, result)
print("Reliability tests passed")
