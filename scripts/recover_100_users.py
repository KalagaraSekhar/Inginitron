from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import time
from pathlib import Path

import httpx

RUN_ID = "u191226a"
DOMAIN = "example.com"
CONCURRENCY = 5


def check(response, expected, label):
    if response.status_code != expected:
        raise RuntimeError(
            f"{label}: HTTP {response.status_code}: {response.text[:500]}"
        )
    return response.json() if response.content else None


async def recover_user(client, index, password, semaphore):
    email = f"inginitron{RUN_ID}u{index:03d}@{DOMAIN}"
    project_name = f"INGINITRON 100-user benchmark {RUN_ID}-{index:03d}"
    conversation_title = f"100-user benchmark {index:03d}"

    result = {
        "index": index,
        "email": email,
        "login": "FAILED",
        "project_id": "",
        "project_action": "",
        "conversation_id": "",
        "conversation_action": "",
        "error": "",
    }

    async with semaphore:
        try:
            login = await client.post(
                "/api/auth/login",
                json={"email": email, "password": password},
            )
            payload = check(login, 200, f"Login {email}")

            if payload.get("mfa_required"):
                raise RuntimeError("MFA required; recovery will not bypass MFA.")

            token = payload.get("access_token")
            if not token:
                raise RuntimeError("Login returned no access token.")

            headers = {"Authorization": f"Bearer {token}"}
            result["login"] = "SUCCESS"

            # Reuse an existing benchmark project if present.
            response = await client.get("/api/projects", headers=headers)
            projects = check(response, 200, "List projects")

            project = next(
                (p for p in projects if p.get("name") == project_name),
                None,
            )

            if project:
                result["project_action"] = "REUSED"
            else:
                response = await client.post(
                    "/api/projects",
                    headers=headers,
                    json={
                        "name": project_name,
                        "description": (
                            "INGINITRON benchmark recovery project."
                        ),
                    },
                )
                project = check(response, 201, "Create project")
                result["project_action"] = "CREATED"

            project_id = project["id"]
            result["project_id"] = project_id

            # List conversations scoped to this exact project.
            response = await client.get(
                "/api/conversations",
                params={"project_id": project_id},
                headers=headers,
            )
            conversations = check(response, 200, "List conversations")

            conversation = next(
                (
                    c for c in conversations
                    if c.get("title") == conversation_title
                ),
                None,
            )

            if conversation:
                result["conversation_action"] = "REUSED"
            else:
                response = await client.post(
                    "/api/conversations",
                    headers=headers,
                    json={
                        "title": conversation_title,
                        "project_id": project_id,
                    },
                )
                conversation = check(
                    response, 201, "Create conversation"
                )
                result["conversation_action"] = "CREATED"

            result["conversation_id"] = conversation["id"]

            # Verify the user's own project and conversation.
            response = await client.get(
                "/api/projects",
                headers=headers,
            )
            own_projects = check(response, 200, "Verify own projects")

            if not any(p.get("id") == project_id for p in own_projects):
                raise RuntimeError("Own project not visible after recovery.")

            response = await client.get(
                "/api/conversations",
                params={"project_id": project_id},
                headers=headers,
            )
            own_conversations = check(
                response, 200, "Verify own conversations"
            )

            if not any(
                c.get("id") == result["conversation_id"]
                for c in own_conversations
            ):
                raise RuntimeError(
                    "Own conversation not visible after recovery."
                )

            result["verification"] = "PASSED"

        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
            result["verification"] = "FAILED"

    return result


async def main(args):
    password = os.getenv("INGINITRON_BENCHMARK_PASSWORD", "")
    if len(password) < 12:
        raise RuntimeError(
            "Set INGINITRON_BENCHMARK_PASSWORD before running."
        )

    semaphore = asyncio.Semaphore(CONCURRENCY)
    limits = httpx.Limits(
        max_connections=20,
        max_keepalive_connections=10,
    )
    timeout = httpx.Timeout(60.0)

    started = time.perf_counter()

    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"),
        timeout=timeout,
        limits=limits,
    ) as client:

        health = check(await client.get("/health"), 200, "API health")
        print(f"API health: {health}")

        print(f"Recovering existing batch: {RUN_ID}")
        print(f"Existing identities: 100")
        print(f"Bounded concurrency: {CONCURRENCY}")

        results = await asyncio.gather(
            *(
                recover_user(client, i, password, semaphore)
                for i in range(1, 101)
            )
        )

        successful = [
            r for r in results
            if r.get("verification") == "PASSED"
        ]

        # Cross-user isolation: user 1 must not access user 100's resources.
        isolation = {}

        if len(successful) == 100:
            first = results[0]
            last = results[-1]

            login_first = await client.post(
                "/api/auth/login",
                json={"email": first["email"], "password": password},
            )
            first_payload = check(login_first, 200, "Isolation login")
            first_token = first_payload.get("access_token")

            if not first_token:
                raise RuntimeError("Isolation login returned no token.")

            headers = {
                "Authorization": f"Bearer {first_token}"
            }

            project_response = await client.get(
                f"/api/projects/{last['project_id']}",
                headers=headers,
            )

            conversation_response = await client.get(
                f"/api/conversations/{last['conversation_id']}",
                params={"project_id": last["project_id"]},
                headers=headers,
            )

            isolation = {
                "foreign_project_http": project_response.status_code,
                "foreign_conversation_http": conversation_response.status_code,
                "passed": (
                    project_response.status_code == 404
                    and conversation_response.status_code == 404
                ),
            }
        else:
            isolation = {
                "passed": False,
                "reason": "Skipped because not all 100 users recovered.",
            }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    fields = [
        "index", "email", "login", "project_id",
        "project_action", "conversation_id",
        "conversation_action", "verification", "error",
    ]

    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    summary = {
        "run_id": RUN_ID,
        "existing_accounts_used": 100,
        "verified_users": len(successful),
        "projects_created": sum(
            r.get("project_action") == "CREATED" for r in results
        ),
        "projects_reused": sum(
            r.get("project_action") == "REUSED" for r in results
        ),
        "conversations_created": sum(
            r.get("conversation_action") == "CREATED" for r in results
        ),
        "conversations_reused": sum(
            r.get("conversation_action") == "REUSED" for r in results
        ),
        "failed_users": [
            {"email": r["email"], "error": r["error"]}
            for r in results if r.get("verification") != "PASSED"
        ],
        "cross_user_isolation": isolation,
        "elapsed_seconds": round(time.perf_counter() - started, 2),
        "credentials_written": False,
        "csv_report": str(output),
    }

    summary_path = output.with_suffix(".json")
    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\n========== RECOVERY SUMMARY ==========")
    print(json.dumps(summary, indent=2))
    print("======================================")

    if len(successful) == 100 and isolation.get("passed"):
        print("\nPASS: 100 existing users recovered and verified.")
    else:
        print("\nINCOMPLETE: Review the CSV and JSON reports.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8765",
    )
    parser.add_argument(
        "--output",
        default="artifacts/recovery_u191226a.csv",
    )
    asyncio.run(main(parser.parse_args()))
