import json

from app.scalability.jobs import AgentJob


def test_job_payload_is_json_and_status_is_explicit():
    job = AgentJob(
        user_id="user-id",
        project_id="project-id",
        job_type="agent_chat",
        status="queued",
        payload=json.dumps({"message": "hello", "session_id": "session"}),
    )
    payload = json.loads(job.payload)
    assert payload == {"message": "hello", "session_id": "session"}
    assert job.status == "queued"
    assert job.job_type == "agent_chat"
