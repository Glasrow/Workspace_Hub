import argparse
import json
import os
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import requests


def load_env_file(path: str) -> None:
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key and key not in os.environ:
                os.environ[key] = value


def _detect_base_url() -> str:
    override = os.environ.get("API_BASE_URL")
    if override:
        return override
    if Path("/.dockerenv").exists():
        return "http://api:8000"
    return "http://localhost:8000"


def request_json(
    session: requests.Session,
    method: str,
    url: str,
    *,
    expected: set[int],
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> Any:
    resp = session.request(method=method, url=url, headers=headers, params=params, json=payload, timeout=30)
    print(f"{method:6} {url} -> {resp.status_code}")
    if resp.status_code not in expected:
        raise RuntimeError(f"unexpected status={resp.status_code}, body={resp.text}")
    if not resp.text:
        return None
    ctype = resp.headers.get("content-type", "")
    if "application/json" in ctype:
        return resp.json()
    return resp.text


def main() -> None:
    parser = argparse.ArgumentParser(description="Productivity Hub smoke scenario")
    parser.add_argument("--env-file", default="scripts/.env", help="Path to env file for smoke script")
    args = parser.parse_args()

    load_env_file(args.env_file)

    base_url = _detect_base_url().rstrip("/")
    email = os.environ.get("EMAIL")
    password = os.environ.get("PASS")
    username = os.environ.get("USERNAME", "demo")
    workspace_name = os.environ.get("WORKSPACE_NAME", "Demo Workspace")

    if not email or not password:
        raise RuntimeError("EMAIL and PASS must be set in env or env-file")

    api = f"{base_url}/api/v1"
    s = requests.Session()

    # 1
    request_json(s, "GET", f"{api}/health", expected={200})

    # 2 register (or fallback to login if already exists)
    reg_payload = {
        "username": username,
        "email": email,
        "password": password,
        "workspace_name": workspace_name,
    }
    reg = request_json(s, "POST", f"{api}/auth/register", expected={200, 409, 422}, payload=reg_payload)

    # 3 login
    login = request_json(
        s,
        "POST",
        f"{api}/auth/login",
        expected={200},
        payload={"email": email, "password": password},
    )
    access_token = login["access_token"] if isinstance(login, dict) else reg["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    # 4
    me = request_json(s, "GET", f"{api}/auth/me", expected={200}, headers=auth_headers)
    print(f"user={me.get('email')}")

    # 5
    workspaces = request_json(s, "GET", f"{api}/auth/workspaces", expected={200}, headers=auth_headers)
    if not workspaces:
        raise RuntimeError("no workspaces returned")
    workspace_id = workspaces[0]["workspace"]["id"]
    ws_headers = {**auth_headers, "X-Workspace-Id": workspace_id}
    print(f"workspace_id={workspace_id}")

    # 6-8 tags
    for tag_name in ("work", "urgent", "home"):
        request_json(s, "POST", f"{api}/tags", expected={200, 409}, headers=ws_headers, payload={"name": tag_name})
    tags = request_json(s, "GET", f"{api}/tags", expected={200}, headers=ws_headers)
    print(f"tags={len(tags)}")

    # 9-10 projects
    request_json(s, "POST", f"{api}/projects", expected={200, 409}, headers=ws_headers, payload={"name": "Inbox"})
    projects = request_json(s, "GET", f"{api}/projects", expected={200}, headers=ws_headers)
    project_id = projects[0]["id"] if projects else None
    print(f"project_id={project_id}")

    # 11-12 tasks create
    due_at = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    request_json(
        s,
        "POST",
        f"{api}/tasks",
        expected={200},
        headers=ws_headers,
        payload={
            "title": "Prepare weekly review",
            "description": "Collect highlights and blockers",
            "priority": 3,
            "tags": ["work"],
        },
    )
    task2 = request_json(
        s,
        "POST",
        f"{api}/tasks",
        expected={200},
        headers=ws_headers,
        payload={
            "title": "Ship planner polish",
            "description": "Docs + examples",
            "priority": 4,
            "project_id": project_id,
            "due_at": due_at,
            "tags": ["work", "urgent"],
        },
    )

    # 13-15 tasks list + patch
    request_json(
        s,
        "GET",
        f"{api}/tasks",
        expected={200},
        headers=ws_headers,
        params={"status": "todo", "limit": 20, "offset": 0},
    )
    request_json(
        s,
        "GET",
        f"{api}/tasks",
        expected={200},
        headers=ws_headers,
        params={"tag": "work", "limit": 20, "offset": 0},
    )
    request_json(
        s,
        "PATCH",
        f"{api}/tasks/{task2['id']}",
        expected={200},
        headers=ws_headers,
        payload={"status": "in_progress", "tags": ["work"]},
    )

    # 16-17 notes
    note = request_json(
        s,
        "POST",
        f"{api}/notes",
        expected={200},
        headers=ws_headers,
        payload={
            "title": "Iteration notes",
            "body": "Need to finalize outbox visibility in docs.",
            "tags": ["work"],
            "links": [{"url": "https://example.com", "title": "reference"}],
        },
    )
    request_json(
        s,
        "GET",
        f"{api}/notes",
        expected={200},
        headers=ws_headers,
        params={"q": "outbox", "limit": 20, "offset": 0},
    )
    request_json(
        s,
        "PATCH",
        f"{api}/notes/{note['id']}",
        expected={200},
        headers=ws_headers,
        payload={"tags": ["work", "urgent"]},
    )

    # 18-20 planner
    today_date = date.today()
    today = today_date.isoformat()
    week_start_date = today_date - timedelta(days=today_date.weekday())  # Monday
    week_start = week_start_date.isoformat()

    starts_at = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    ends_at = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()

    request_json(
        s,
        "POST",
        f"{api}/planner",
        expected={200},
        headers=ws_headers,
        payload={
            "kind": "event",
            "title": "Deep work block",
            "description": "Architecture write-up",
            "starts_at": starts_at,
            "ends_at": ends_at,
            "is_all_day": False,
        },
    )
    request_json(
        s,
        "GET",
        f"{api}/planner",
        expected={200},
        headers=ws_headers,
        params={"day": today, "limit": 50, "offset": 0},
    )
    request_json(
        s,
        "GET",
        f"{api}/planner",
        expected={200},
        headers=ws_headers,
        params={"week_start": week_start, "limit": 50, "offset": 0},
    )

    # Extra health ping: useful as final check in scripted runs.
    request_json(s, "GET", f"{api}/health", expected={200})

    print("\nSmoke scenario completed.")
    print("Outbox smoke hint:")
    print("  docker compose logs -f beat worker")
    print(
        "  docker compose exec -T postgres sh -lc "
        "'psql -U \"$POSTGRES_USER\" -d \"${POSTGRES_DB:-$POSTGRES_USER}\" -c "
        "\"select event_id,type,published_at,attempts,last_error from outbox order by created_at desc limit 20;\"'"
    )

    print("\nWorkspace header to reuse:")
    print(json.dumps({"Authorization": f"Bearer {access_token}", "X-Workspace-Id": workspace_id}, indent=2))


if __name__ == "__main__":
    main()
