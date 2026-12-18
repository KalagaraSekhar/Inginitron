
import json

import pytest

from app.patch_proposals import apply_structured_edits


def make_response(old_text, new_text, reason="Fix reported issue"):
    return json.dumps({
        "edits": [{
            "old_text": old_text,
            "new_text": new_text,
            "reason": reason,
        }]
    })


def test_applies_exact_targeted_edit():
    original = "VALUE = 1\nOTHER = 10\n"

    result = apply_structured_edits(
        original,
        make_response("VALUE = 1", "VALUE = 2"),
    )

    assert result == "VALUE = 2\nOTHER = 10\n"


def test_rejects_missing_original_text():
    with pytest.raises(ValueError, match="could not find"):
        apply_structured_edits(
            "VALUE = 1\n",
            make_response("VALUE = 2", "VALUE = 3"),
        )


def test_rejects_ambiguous_original_text():
    original = "VALUE = 1\nVALUE = 1\n"

    with pytest.raises(ValueError, match="ambiguous"):
        apply_structured_edits(
            original,
            make_response("VALUE = 1", "VALUE = 2"),
        )


def test_rejects_invalid_json():
    with pytest.raises(ValueError, match="Invalid structured patch JSON"):
        apply_structured_edits("VALUE = 1\n", "{invalid}")


def test_rejects_empty_edits():
    with pytest.raises(ValueError, match="no edits"):
        apply_structured_edits(
            "VALUE = 1\n",
            json.dumps({"edits": []}),
        )


def test_rejects_overlapping_edits():
    response = json.dumps({
        "edits": [
            {
                "old_text": "VALUE = 1",
                "new_text": "VALUE = 2",
                "reason": "First edit",
            },
            {
                "old_text": "1\n",
                "new_text": "3\n",
                "reason": "Second edit",
            },
        ]
    })

    with pytest.raises(ValueError, match="Overlapping"):
        apply_structured_edits("VALUE = 1\n", response)


def test_rejects_empty_reason():
    with pytest.raises(ValueError, match="no explanation"):
        apply_structured_edits(
            "VALUE = 1\n",
            make_response("VALUE = 1", "VALUE = 2", ""),
        )


def test_preserves_unrelated_python_code():
    original = (
        "def first():\n"
        "    return 1\n\n"
        "def second():\n"
        "    return 2\n"
    )

    result = apply_structured_edits(
        original,
        make_response("    return 1", "    return 10"),
    )

    assert "def second():\n    return 2" in result
    compile(result, "test.py", "exec")
