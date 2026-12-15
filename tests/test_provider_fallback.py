from app.devpilot import _gemini_failure_response


def test_fallback_blocked_after_tool_execution():
    response = _gemini_failure_response(True)

    assert response is not None
    assert "fallback was blocked" in response.lower()
    assert "duplicate operations" in response.lower()


def test_fallback_allowed_before_tool_execution():
    response = _gemini_failure_response(False)

    assert response is None