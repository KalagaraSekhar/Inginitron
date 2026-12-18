from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from app.auth.dependencies import get_patch_auth_context
from app import desktop_api
from app import patch_proposals as patches
from app.auth.dependencies import get_current_user
from app.projects.execution_context import ProjectExecutionContext

@pytest.fixture
def patch_workspace(tmp_path, monkeypatch):
    """Use a temporary project file and deterministic generated patch."""
    monkeypatch.setattr(patches, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        patches,
        "generate_proposed_content",
        lambda original, issue: original.replace("VALUE = 1", "VALUE = 2"),
    )
    with patches._PENDING_PATCHES_LOCK:
        patches._PENDING_PATCHES.clear()

    target = tmp_path / "demo.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    yield target

    with patches._PENDING_PATCHES_LOCK:
        patches._PENDING_PATCHES.clear()


def test_other_user_cannot_cancel_proposal(patch_workspace):
    proposal = patches.prepare_patch_data(
        "demo.py", "Update the value", "session-a", user_id="user-a"
    )

    assert patches.cancel_patch_data(
        proposal["proposal_id"], "session-a", user_id="user-b"
    ) is False
    # Failed cross-user attempt must not consume the owner's proposal.
    assert patches.cancel_patch_data(
        proposal["proposal_id"], "session-a", user_id="user-a"
    ) is True


def test_other_user_cannot_approve_proposal(patch_workspace, monkeypatch):
    applied = []
    monkeypatch.setattr(
        patches,
        "_apply_validated_patch",
       lambda target, original, proposed, **kwargs:
    applied.append(proposed) or "applied"
    )
    proposal = patches.prepare_patch_data(
        "demo.py", "Update the value", "session-a", user_id="user-a"
    )

    with pytest.raises(ValueError, match="not found or not authorized"):
        patches.apply_approved_patch_data(
            proposal["proposal_id"], "session-a", user_id="user-b"
        )

    assert patch_workspace.read_text(encoding="utf-8") == "VALUE = 1\n"
    assert applied == []

    # The rightful owner can still approve after the rejected attempt.
    result = patches.apply_approved_patch_data(
        proposal["proposal_id"], "session-a", user_id="user-a"
    )
    assert result == "applied"
    assert applied == ["VALUE = 2\n"]


def test_same_user_wrong_session_cannot_cancel(patch_workspace):
    proposal = patches.prepare_patch_data(
        "demo.py", "Update the value", "session-a", user_id="user-a"
    )

    assert patches.cancel_patch_data(
        proposal["proposal_id"], "session-b", user_id="user-a"
    ) is False
    assert patches.cancel_patch_data(
        proposal["proposal_id"], "session-a", user_id="user-a"
    ) is True



def test_patch_api_passes_authenticated_owner_to_proposal_functions(
    patch_workspace, monkeypatch
):
    # Use a controlled project context pointing to the temporary test workspace.
    project_id = "project-test"
    workspace_key = "workspace-test"

    def mock_execution_context(db, user, requested_project_id):
        assert requested_project_id == project_id

        return ProjectExecutionContext(
            user_id=str(user.id),
            project_id=project_id,
            workspace_key=workspace_key,
            workspace_root=patch_workspace.parent,
        )

    monkeypatch.setattr(
        desktop_api,
        "_execution_context",
        mock_execution_context,
    )

    monkeypatch.setattr(
        patches,
        "_apply_validated_patch",
        lambda target, original, proposed, **kwargs: "patch applied",
    )

    current_user = {"id": "user-a"}

    desktop_api.app.dependency_overrides[get_patch_auth_context] = (
    lambda: (
        None,
        SimpleNamespace(id=current_user["id"]),
    )
)

    desktop_api.app.dependency_overrides[get_patch_auth_context] = (
    lambda: (
        None,
        SimpleNamespace(id=current_user["id"]),
    )
)

    client = TestClient(desktop_api.app)

    try:
        # User A creates a proposal.
        created = client.post(
            "/api/patch/propose",
            json={
                "project_id": project_id,
                "file_path": "demo.py",
                "issue": "Update the value",
                "session_id": "session-a",
            },
        )

        assert created.status_code == 200, created.text
        proposal_id = created.json()["proposal_id"]

        # User B must not approve User A's proposal.
        current_user["id"] = "user-b"

        denied = client.post(
            "/api/patch/approve",
            json={
                "project_id": project_id,
                "proposal_id": proposal_id,
                "session_id": "session-a",
            },
        )

        assert denied.status_code == 400

        # User B must not cancel User A's proposal either.
        denied_cancel = client.post(
            "/api/patch/cancel",
            json={
                "project_id": project_id,
                "proposal_id": proposal_id,
                "session_id": "session-a",
            },
        )

        assert denied_cancel.status_code == 404

        # User A can still approve their own proposal.
        current_user["id"] = "user-a"

        approved = client.post(
            "/api/patch/approve",
            json={
                "project_id": project_id,
                "proposal_id": proposal_id,
                "session_id": "session-a",
            },
        )

        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "completed"

    finally:
        desktop_api.app.dependency_overrides.pop(
        get_patch_auth_context, None
        )
        desktop_api.app.dependency_overrides.pop(
            desktop_api.get_db, None
        )

@pytest.mark.parametrize(
    ("path", "payload"),
    [
        (
            "/api/patch/propose",
            {
                "project_id": "test-project",
                "file_path": "demo.py",
                "issue": "fix",
                "session_id": "s",
            },
        ),
        (
            "/api/patch/approve",
            {
                "project_id": "test-project",
                "proposal_id": "x" * 24,
                "session_id": "s",
            },
        ),
        (
            "/api/patch/cancel",
            {
                "project_id": "test-project",
                "proposal_id": "x" * 24,
                "session_id": "s",
            },
        ),
    ],
)

def test_patch_api_rejects_missing_authentication(path, payload):
    client = TestClient(desktop_api.app)
    response = client.post(path, json=payload)
    assert response.status_code == 401
