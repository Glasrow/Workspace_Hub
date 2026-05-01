from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from ph.core.db import get_sessionmaker
from tests.helpers import (
    auth_headers,
    bootstrap_user,
    login_user,
    make_unique_identity,
    register_user,
    workspace_headers,
)


@pytest.mark.asyncio
async def test_health_and_ready(client: AsyncClient) -> None:
    health = await client.get("/api/v1/health")
    ready = await client.get("/api/v1/ready")

    assert health.status_code == 200
    health_payload = health.json()
    assert health_payload["status"] == "ok"
    assert health_payload["service"] == "productivity-hub"
    assert "version" in health_payload
    assert "X-Request-ID" in health.headers

    assert ready.status_code == 200
    ready_payload = ready.json()
    assert ready_payload["status"] == "ready"
    assert ready_payload["service"] == "productivity-hub"
    assert "version" in ready_payload
    assert ready_payload["checks"]["db"] == "ok"
    assert isinstance(ready_payload["db_ping_ms"], int)
    assert "X-Request-ID" in ready.headers


@pytest.mark.asyncio
async def test_auth_register_login_me(client: AsyncClient) -> None:
    username, email, password, workspace_name = make_unique_identity()
    _ = await register_user(client, username, email, password, workspace_name)
    login_token = await login_user(client, email, password)

    me = await client.get(
        "/api/v1/auth/me",
        headers=auth_headers(login_token),
    )
    assert me.status_code == 200
    assert me.json()["email"] == email


@pytest.mark.asyncio
async def test_workspaces_shape(client: AsyncClient) -> None:
    username, email, password, workspace_name = make_unique_identity()
    token = await register_user(client, username, email, password, workspace_name)

    resp = await client.get(
        "/api/v1/auth/workspaces",
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert isinstance(payload, list) and payload
    assert "workspace" in payload[0]
    assert "id" in payload[0]["workspace"]
    assert "name" in payload[0]["workspace"]
    assert "role" in payload[0]


@pytest.mark.asyncio
async def test_tags_create_and_duplicate(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post("/api/v1/tags", headers=headers, json={"name": "work"})
    duplicated = await client.post("/api/v1/tags", headers=headers, json={"name": "work"})

    assert created.status_code == 200
    assert duplicated.status_code == 409


@pytest.mark.asyncio
async def test_tasks_create_and_list_by_tag(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)
    title = f"task-{uuid4().hex[:8]}"

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": title, "priority": 3, "tags": ["work"]},
    )
    assert created.status_code == 200, created.text
    task = created.json()

    listed = await client.get("/api/v1/tasks", headers=headers, params={"tag": "work"})
    assert listed.status_code == 200, listed.text
    items = listed.json()

    assert any(x["id"] == task["id"] for x in items)


@pytest.mark.asyncio
async def test_tasks_create_project_not_found_domain_error_contract(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": f"task-{uuid4().hex[:8]}",
            "priority": 3,
            "project_id": str(uuid4()),
            "tags": [],
        },
    )

    assert created.status_code == 404
    payload = created.json()
    assert payload["code"] == "project_not_found"
    assert payload["message"] == "Project not found"


@pytest.mark.asyncio
async def test_tasks_patch_semantics_keep_tags(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": f"task-{uuid4().hex[:8]}", "priority": 3, "tags": ["work"]},
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"title": "updated title"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["tags"] == ["work"]


@pytest.mark.asyncio
async def test_tasks_patch_tags_null_422(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": f"task-{uuid4().hex[:8]}", "priority": 3, "tags": ["work"]},
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"tags": None},
    )
    assert patched.status_code == 422


@pytest.mark.asyncio
async def test_tasks_patch_tags_replace_set(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": f"task-{uuid4().hex[:8]}", "priority": 3, "tags": ["work"]},
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["id"]

    set_two = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"tags": ["work", "urgent"]},
    )
    assert set_two.status_code == 200, set_two.text
    assert sorted(set_two.json()["tags"]) == ["urgent", "work"]

    set_one = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"tags": ["work"]},
    )
    assert set_one.status_code == 200, set_one.text
    assert set_one.json()["tags"] == ["work"]


@pytest.mark.asyncio
async def test_tasks_patch_not_found_domain_error_contract(client: AsyncClient) -> None:
    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    patched = await client.patch(
        f"/api/v1/tasks/{uuid4()}",
        headers=headers,
        json={"title": "updated title"},
    )

    assert patched.status_code == 404
    payload = patched.json()
    assert payload["code"] == "task_not_found"
    assert payload["message"] == "Task not found"


@pytest.mark.asyncio
async def test_outbox_row_created_for_task_update(client: AsyncClient, test_database_url: str) -> None:
    pytest.importorskip("psycopg2")

    token, workspace_id, _ = await bootstrap_user(client)
    headers = workspace_headers(token, workspace_id)

    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": f"task-{uuid4().hex[:8]}", "priority": 3, "tags": ["work"]},
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["id"]

    patched = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers,
        json={"title": "outbox-update-check"},
    )
    assert patched.status_code == 200, patched.text

    session_factory = get_sessionmaker()
    async with session_factory() as db:
        res = await db.execute(text("select type from outbox order by created_at desc limit 1;"))
        row = res.first()

    assert row is not None
    assert row[0] == "task.updated"


@pytest.mark.asyncio
async def test_error_contract_for_validation_422(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "ab",
            "email": "not-an-email",
            "password": "short",
            "workspace_name": "x",
        },
    )

    assert resp.status_code == 422
    assert "X-Request-ID" in resp.headers
    payload = resp.json()
    assert payload["code"] == "validation_error"
    assert "message" in payload
    assert isinstance(payload["details"], list)


@pytest.mark.asyncio
async def test_error_contract_for_404_not_found(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/does-not-exist")

    assert resp.status_code == 404
    assert "X-Request-ID" in resp.headers
    payload = resp.json()
    assert payload["code"] == "http_404"
    assert "message" in payload


@pytest.mark.asyncio
async def test_error_contract_for_http_exception_401(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/refresh")

    assert resp.status_code == 401
    assert "X-Request-ID" in resp.headers
    payload = resp.json()
    assert payload["code"] == "http_401"
    assert payload["message"] == "missing refresh cookie"
