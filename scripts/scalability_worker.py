from __future__ import annotations

import json
import logging
import os
import signal
import socket
import threading
import time
import uuid

from sqlalchemy import select

from app.auth.database import session_factory
from app.auth.models import User
from app.agent_cancellation import AgentExecutionCancelled
from app.devpilot import run_agent
from app.projects.execution_context import ProjectExecutionContext, use_execution_context
from app.projects.models import Project
from app.projects.workspaces import project_workspace
from app.scalability.coordination import distributed_conversation_lock
from app.scalability.jobs import (
    AgentJob,
    claim_next_job,
    complete_job_with_chat_turn,
    fail_job,
    renew_job_lease,
)

logger = logging.getLogger("inginitron.worker")
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "1.5"))
LEASE_SECONDS = int(os.getenv("WORKER_LEASE_SECONDS", "120"))
HEARTBEAT_SECONDS = float(
    os.getenv("WORKER_HEARTBEAT_SECONDS", str(max(1, min(30, LEASE_SECONDS / 3))))
)
SHUTDOWN = threading.Event()


class LeaseHeartbeat:
    """Renew a claimed job lease from a separate short-lived DB session."""

    def __init__(self, job_id: str, worker_id: str):
        self.job_id = job_id
        self.worker_id = worker_id
        self.stop_event = threading.Event()
        self.lease_lost = threading.Event()
        self.cancellation_event = threading.Event()
        self.thread = threading.Thread(
            target=self._run,
            name=f"job-lease-{job_id[:8]}",
            daemon=True,
        )

    def _run(self) -> None:
        while not self.stop_event.wait(HEARTBEAT_SECONDS):
            db = None
            try:
                db = session_factory()()
                if not renew_job_lease(db, self.job_id, self.worker_id, LEASE_SECONDS):
                    self.lease_lost.set()
                    self.cancellation_event.set()
                    logger.error("Lease ownership lost for job %s", self.job_id)
                    return
            except Exception:
                self.lease_lost.set()
                self.cancellation_event.set()
                logger.exception("Could not renew lease for job %s", self.job_id)
                return
            finally:
                if db is not None:
                    db.close()

    def __enter__(self) -> "LeaseHeartbeat":
        self.thread.start()
        return self

    def assert_owned(self) -> None:
        if self.lease_lost.is_set():
            self.cancellation_event.set()
            raise AgentExecutionCancelled("job_lease_lost")

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop_event.set()
        self.thread.join(timeout=5)


def _fail_claimed_job(job_id: str, error_code: str, retryable: bool) -> None:
    db = session_factory()()
    try:
        fail_job(db, job_id, WORKER_ID, error_code, retryable=retryable)
    finally:
        db.close()


def process_one() -> bool:
    if SHUTDOWN.is_set():
        return False
    factory = session_factory()
    db = factory()
    try:
        job = claim_next_job(db, WORKER_ID, lease_seconds=LEASE_SECONDS)
        if job is None:
            return False
        job_id = job.id
        job_type = job.job_type
        user_id = job.user_id
        project_id = job.project_id
        payload_text = job.payload
    finally:
        db.close()

    if job_type != "agent_chat":
        _fail_claimed_job(job_id, "unsupported_job_type", retryable=False)
        return True

    try:
        payload = json.loads(payload_text)
        message = payload["message"]
        session_id = payload["session_id"]
        if not isinstance(message, str) or not message.strip():
            raise ValueError("job_payload_invalid")
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("job_payload_invalid")
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        _fail_claimed_job(job_id, "job_payload_invalid", retryable=False)
        return True

    try:
        with LeaseHeartbeat(job_id, WORKER_ID) as heartbeat:
            conversation_key = f"{user_id}:{project_id}:{session_id}"
            with distributed_conversation_lock(
                conversation_key,
                timeout_seconds=LEASE_SECONDS,
            ):
                heartbeat.assert_owned()
                db = factory()
                try:
                    user = db.get(User, user_id)
                    project = db.scalar(select(Project).where(
                        Project.id == project_id,
                        Project.user_id == user_id,
                        Project.status == "active",
                    ))
                    if user is None or project is None:
                        raise ValueError("job_scope_invalid")
                    workspace = project_workspace(user_id, str(project.workspace_key))
                    workspace.mkdir(parents=True, exist_ok=True)
                    context = ProjectExecutionContext(
                        user_id=user_id,
                        project_id=project_id,
                        workspace_key=str(project.workspace_key),
                        workspace_root=workspace,
                    )
                    from app.conversations import load_persisted_history

                    history = load_persisted_history(
                        db, user_id, session_id, project_id=project_id
                    )
                finally:
                    db.close()

                history.append({"role": "user", "content": message})
                heartbeat.assert_owned()
                with use_execution_context(context):
                    reply = run_agent(
                        history,
                        execution_context=context,
                        cancellation_event=heartbeat.cancellation_event,
                    )
                if not isinstance(reply, str):
                    reply = str(reply)
                heartbeat.assert_owned()

                db = factory()
                try:
                    completed = complete_job_with_chat_turn(
                        db,
                        job_id,
                        WORKER_ID,
                        json.dumps({"reply": reply}, ensure_ascii=False),
                        user_id=user_id,
                        project_id=project_id,
                        session_id=session_id,
                        user_message=message,
                        assistant_reply=reply,
                    )
                    if not completed:
                        logger.warning("Job %s no longer owned by worker; result discarded", job_id)
                finally:
                    db.close()
    except AgentExecutionCancelled:
        # A lost lease means fail_job will safely no-op for a stale owner.
        # If ownership is still valid, retry the job with normal backoff.
        _fail_claimed_job(job_id, "agent_execution_cancelled", retryable=True)
        logger.warning("Agent execution cancelled for job %s", job_id)
    except ValueError as exc:
        error_code = "job_scope_invalid" if str(exc) == "job_scope_invalid" else "job_execution_invalid"
        _fail_claimed_job(job_id, error_code, retryable=False)
        logger.warning("Permanent failure for job %s: %s", job_id, error_code)
    except Exception:
        _fail_claimed_job(job_id, "agent_execution_failed", retryable=True)
        logger.exception("Agent execution failed for job %s", job_id)
    return True


def _request_shutdown(signum, frame) -> None:
    logger.info("Received signal %s; stopping after the current job", signum)
    SHUTDOWN.set()


def main() -> None:
    if POLL_SECONDS <= 0:
        raise RuntimeError("WORKER_POLL_SECONDS must be greater than zero.")
    if LEASE_SECONDS < 3:
        raise RuntimeError("WORKER_LEASE_SECONDS must be at least 3.")
    if HEARTBEAT_SECONDS <= 0 or HEARTBEAT_SECONDS >= LEASE_SECONDS:
        raise RuntimeError("WORKER_HEARTBEAT_SECONDS must be positive and shorter than the lease.")

    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)
    logger.info("INGINITRON worker started: %s", WORKER_ID)
    while not SHUTDOWN.is_set():
        try:
            worked = process_one()
        except Exception:
            logger.exception("Worker loop error")
            worked = False
        if not worked and not SHUTDOWN.is_set():
            SHUTDOWN.wait(POLL_SECONDS)
    logger.info("Worker stopped cleanly: %s", WORKER_ID)


if __name__ == "__main__":
    main()
