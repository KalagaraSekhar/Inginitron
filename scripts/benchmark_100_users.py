from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import statistics
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import traceback
import httpx


@dataclass
class VirtualUser:
    email: str
    token: str
    project_id: str
    conversation_id: str
    session_id: str
    job_id: str | None = None


class BenchmarkError(RuntimeError):
    pass


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((p / 100) * (len(ordered) - 1))))
    return ordered[index]


def require_status(response: httpx.Response, expected: int | tuple[int, ...], label: str) -> Any:
    allowed = (expected,) if isinstance(expected, int) else expected
    if response.status_code not in allowed:
        detail = response.text[:1000]
        raise BenchmarkError(f"{label}: expected HTTP {allowed}, got {response.status_code}: {detail}")
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


async def timed(label: str, timings: dict[str, list[float]], operation):
    started = time.perf_counter()
    try:
        result = await operation
    except Exception as exc:
        print(
            f"\nFAILED OPERATION: {label} | "
            f"{type(exc).__name__}: {exc!r}",
            file=sys.stderr,
            flush=True,
        )
        raise

    timings.setdefault(label, []).append(
        (time.perf_counter() - started) * 1000
    )
    return result


async def register_and_login(
    client: httpx.AsyncClient,
    index: int,
    run_id: str,
    domain: str,
    password: str,
    timings: dict[str, list[float]],
) -> tuple[str, str]:
    email = f"inginitron{run_id}u{index:03d}@{domain}"
    registration = {
        "email": email,
        "password": password,
        "username": f"iu{run_id[:8]}{index:03d}",
        "full_name": f"INGINITRON Load User {index:03d}",
    }
    response = await timed(
    "register",
    timings,
    client.post("/api/auth/register", json=registration),
)

    if response.status_code == 409:
        raise BenchmarkError(
            f"Benchmark identity already exists: {email}. "
            "Refusing to reuse an account with an unknown password. "
            "Choose a fresh --run-id."
        )

    require_status(response, 201, f"register user {index}")
    response = await timed("login", timings, client.post(
            "/api/auth/login", json={"email": email, "password": password}
        ))
    payload = require_status(response, 200, f"login user {index}")
    if payload.get("mfa_required"):
        raise BenchmarkError(
            f"User {email} unexpectedly requires MFA. Use fresh benchmark identities with MFA disabled; "
            "do not bypass MFA for existing accounts."
        )
    token = payload.get("access_token")
    if not token:
        raise BenchmarkError(f"Login for {email} returned no access token.")
    return email, token


async def create_user_resources(
    client: httpx.AsyncClient,
    email: str,
    token: str,
    index: int,
    run_id: str,
    timings: dict[str, list[float]],
    enqueue_jobs: bool,
) -> VirtualUser:
    headers = {"Authorization": f"Bearer {token}"}
    response = await timed("create_project", timings, client.post(
        "/api/projects", headers=headers,
        json={"name": f"INGINITRON 100-user benchmark {run_id}-{index:03d}",
              "description": "Disposable load-test project; safe to archive after the benchmark."},
    ))
    project = require_status(response, 201, f"create project for {email}")

    response = await timed("create_conversation", timings, client.post(
        "/api/conversations", headers=headers,
        json={"title": f"100-user benchmark {index:03d}", "project_id": project["id"]},
    ))
    conversation = require_status(response, 201, f"create conversation for {email}")

    user = VirtualUser(
        email=email,
        token=token,
        project_id=project["id"],
        conversation_id=conversation["id"],
        session_id=conversation["session_id"],
    )
    if enqueue_jobs:
        response = await timed("enqueue_job", timings, client.post(
            "/api/agent-jobs", headers=headers,
            json={
                "message": "Return exactly: INGINITRON QUEUE LOAD TEST ACCEPTED",
                "session_id": user.session_id,
                "project_id": user.project_id,
            },
        ))
        job = require_status(response, 202, f"enqueue job for {email}")
        user.job_id = job["job_id"]
    return user


async def assert_isolation(client: httpx.AsyncClient, users: list[VirtualUser]) -> dict[str, int]:
    if len(users) < 2:
        raise BenchmarkError("At least two users are required for isolation checks.")
    owner, other = users[0], users[-1]
    headers = {"Authorization": f"Bearer {owner.token}"}
    checks = {
        "other_user_project": await client.get(f"/api/projects/{other.project_id}", headers=headers),
        "other_user_conversation": await client.get(
            f"/api/conversations/{other.conversation_id}?project_id={other.project_id}", headers=headers
        ),
    }
    if other.job_id:
        checks["other_user_job"] = await client.get(f"/api/agent-jobs/{other.job_id}", headers=headers)
    statuses = {name: response.status_code for name, response in checks.items()}
    failures = {name: code for name, code in statuses.items() if code != 404}
    if failures:
        raise BenchmarkError(f"Cross-user isolation failed; expected 404 for every foreign resource: {failures}")
    return statuses


async def run(args: argparse.Namespace) -> int:
    if not args.confirm_nonproduction:
        raise BenchmarkError("Refusing to run without --confirm-nonproduction. Use a staging/test deployment only.")
    if args.users != 100:
        raise BenchmarkError("This release is intentionally fixed to exactly 100 distinct test identities.")
    if args.enqueue_jobs and not args.worker_paused:
        raise BenchmarkError(
            "Refusing to enqueue 100 jobs while the worker may be active. Stop every scalability worker first, "
            "then pass --worker-paused. This prevents unintended paid model calls."
        )

    password = os.getenv("INGINITRON_BENCHMARK_PASSWORD", "")
    if len(password) < 12:
        raise BenchmarkError("Set INGINITRON_BENCHMARK_PASSWORD to a strong password of at least 12 characters.")
    domain = args.email_domain.lower().strip()
    if not domain or "." not in domain or domain in {"gmail.com", "yahoo.com", "outlook.com"}:
        raise BenchmarkError("Use a dedicated test email domain (for example, example.test), not a personal mailbox domain.")

    run_id = args.run_id or datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    if not run_id.isalnum() or len(run_id) > 16:
        raise BenchmarkError("--run-id must be 1-16 alphanumeric characters.")

    limits = httpx.Limits(max_connections=220, max_keepalive_connections=120)
    timeout = httpx.Timeout(args.timeout)
    timings: dict[str, list[float]] = {}
    started = time.perf_counter()

    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"),
        timeout=timeout,
        limits=limits,
        follow_redirects=False,
    ) as client:
        health = require_status(await client.get("/health"), 200, "API health")
        print(f"API health: {health}")

        semaphore = asyncio.Semaphore(args.provision_concurrency)

        async def provision(index: int):
            async with semaphore:
                return await register_and_login(client, index, run_id, domain, password, timings)

        identities = await asyncio.gather(*(provision(i) for i in range(1, args.users + 1)))
        print(f"Authenticated distinct accounts: {len(identities)}")

        # All 100 already-authenticated identities start resource creation together.
        barrier = asyncio.Event()

        async def activate(index: int, identity: tuple[str, str]):
            email, token = identity
            await barrier.wait()
            return await create_user_resources(client, email, token, index, run_id, timings, args.enqueue_jobs)

        tasks = [asyncio.create_task(activate(i, identity)) for i, identity in enumerate(identities, 1)]
        await asyncio.sleep(0.1)
        barrier.set()
        users = await asyncio.gather(*tasks)

        isolation = await assert_isolation(client, users)

        # Verify each identity can list only its own project and conversation.
        async def verify_own_data(user: VirtualUser):
            headers = {"Authorization": f"Bearer {user.token}"}
            projects = require_status(await client.get("/api/projects", headers=headers), 200, "list own projects")
            conversations = require_status(await client.get(
                f"/api/conversations?project_id={user.project_id}", headers=headers
            ), 200, "list own conversations")
            if not any(p.get("id") == user.project_id for p in projects):
                raise BenchmarkError(f"{user.email} cannot see their own project.")
            if not any(c.get("id") == user.conversation_id for c in conversations):
                raise BenchmarkError(f"{user.email} cannot see their own conversation.")

        await asyncio.gather(*(verify_own_data(user) for user in users))

    elapsed = time.perf_counter() - started
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["email", "project_id", "conversation_id", "session_id", "job_id"])
        writer.writeheader()
        for user in users:
            writer.writerow({
                "email": user.email,
                "project_id": user.project_id,
                "conversation_id": user.conversation_id,
                "session_id": user.session_id,
                "job_id": user.job_id or "",
            })

    summary = {
        "run_id": run_id,
        "distinct_users_authenticated": len(users),
        "projects_created": len(users),
        "conversations_created": len(users),
        "jobs_enqueued": sum(bool(user.job_id) for user in users),
        "cross_user_isolation_http_status": isolation,
        "elapsed_seconds": round(elapsed, 3),
        "latency_ms": {
            name: {
                "count": len(values),
                "p50": round(percentile(values, 50), 2),
                "p95": round(percentile(values, 95), 2),
                "p99": round(percentile(values, 99), 2),
                "max": round(max(values), 2),
            }
            for name, values in timings.items()
        },
        "credentials_written": False,
        "identity_manifest": str(output),
    }
    print(json.dumps(summary, indent=2))
    print("\nPASS: 100 distinct authenticated users completed the multi-tenant API and isolation checks.")
    if args.enqueue_jobs:
        print("NOTE: Jobs remain queued because workers were required to be paused. No model calls were made by this script.")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exercise INGINITRON with 100 distinct test accounts.")
    parser.add_argument("--base-url", default=os.getenv("INGINITRON_BASE_URL", "http://127.0.0.1:8765"))
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--email-domain", default=os.getenv("INGINITRON_BENCHMARK_EMAIL_DOMAIN", "example.test"))
    parser.add_argument("--provision-concurrency", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--run-id", default="")
    parser.add_argument("--output", default="artifacts/benchmark_100_users.csv")
    parser.add_argument("--enqueue-jobs", action="store_true", help="Queue one real agent job per user; requires all workers stopped.")
    parser.add_argument("--worker-paused", action="store_true", help="Confirm all workers are stopped before queuing jobs.")
    parser.add_argument("--confirm-nonproduction", action="store_true", help="Confirm this is a staging/test environment.")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run(parse_args())))
    except (BenchmarkError, httpx.HTTPError, json.JSONDecodeError) as exc:
        print(
            f"\nBENCHMARK FAILED: {type(exc).__name__}: {exc!r}",
            file=sys.stderr,
            flush=True,
        )
        traceback.print_exc()
        raise SystemExit(1)
