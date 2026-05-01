from uuid import uuid4

from httpx import AsyncClient


def make_unique_identity() -> tuple[str, str, str, str]:
    suffix = uuid4().hex
    username = f"user_{suffix[:10]}"
    email = f"{username}@example.com"
    password = "Pass12345!"
    workspace_name = f"ws_{suffix[:10]}"
    return username, email, password, workspace_name


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def workspace_headers(token: str, workspace_id: str) -> dict[str, str]:
    return {**auth_headers(token), "X-Workspace-Id": workspace_id}


async def register_user(
    client: AsyncClient,
    username: str,
    email: str,
    password: str,
    workspace_name: str,
) -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "workspace_name": workspace_name,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def login_user(client: AsyncClient, email: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


async def get_workspace_id(client: AsyncClient, token: str) -> str:
    resp = await client.get(
        "/api/v1/auth/workspaces",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert isinstance(items, list) and items
    return items[0]["workspace"]["id"]


async def bootstrap_user(client: AsyncClient) -> tuple[str, str, str]:
    username, email, password, workspace_name = make_unique_identity()
    token = await register_user(client, username, email, password, workspace_name)
    workspace_id = await get_workspace_id(client, token)
    return token, workspace_id, email


async def get_current_user_id(client: AsyncClient, token: str) -> str:
    me = await client.get(
        "/api/v1/auth/me",
        headers=auth_headers(token),
    )
    assert me.status_code == 200, me.text
    return me.json()["id"]
