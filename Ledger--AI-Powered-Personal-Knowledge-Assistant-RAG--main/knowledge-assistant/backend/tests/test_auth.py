import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_register_creates_user(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/register", json={"email": "new@example.com", "password": "password123", "full_name": "New User"}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "new@example.com"
    assert "hashed_password" not in body  # never leak the hash


async def test_register_duplicate_email_rejected(client: AsyncClient, registered_user: dict):
    resp = await client.post("/api/v1/auth/register", json=registered_user)
    assert resp.status_code == 409


async def test_login_success_returns_token_pair(client: AsyncClient, registered_user: dict):
    resp = await client.post("/api/v1/auth/login", json={"email": registered_user["email"], "password": registered_user["password"]})
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body and "refresh_token" in body
    assert body["token_type"] == "bearer"


async def test_login_wrong_password_rejected(client: AsyncClient, registered_user: dict):
    resp = await client.post("/api/v1/auth/login", json={"email": registered_user["email"], "password": "wrongpassword"})
    assert resp.status_code == 401


async def test_me_requires_valid_token(client: AsyncClient):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code in (401, 403)  # HTTPBearer returns 403 if header is missing entirely


async def test_me_returns_current_user(client: AsyncClient, auth_headers: dict, registered_user: dict):
    resp = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == registered_user["email"]


async def test_refresh_rotates_token(client: AsyncClient, registered_user: dict):
    login_resp = await client.post("/api/v1/auth/login", json={"email": registered_user["email"], "password": registered_user["password"]})
    refresh_token = login_resp.json()["refresh_token"]

    refresh_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert new_tokens["refresh_token"] != refresh_token  # rotation: old token is revoked

    # old refresh token must no longer work
    reuse_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert reuse_resp.status_code == 401


async def test_logout_revokes_refresh_token(client: AsyncClient, registered_user: dict):
    login_resp = await client.post("/api/v1/auth/login", json={"email": registered_user["email"], "password": registered_user["password"]})
    refresh_token = login_resp.json()["refresh_token"]

    logout_resp = await client.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})
    assert logout_resp.status_code == 204

    refresh_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_resp.status_code == 401
