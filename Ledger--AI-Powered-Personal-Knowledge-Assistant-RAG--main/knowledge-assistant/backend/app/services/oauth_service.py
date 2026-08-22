"""
OAuth2 authorization-code flow helpers for Google (Gmail + Drive share the
same Google OAuth client) and Notion.

Kept separate from the sources router so the router stays thin and this logic
is unit-testable in isolation (mock httpx calls, no FastAPI needed).
"""
import secrets
from urllib.parse import urlencode

import httpx

from app.core.config import settings

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "openid",
    "email",
]

NOTION_AUTH_URL = "https://api.notion.com/v1/oauth/authorize"
NOTION_TOKEN_URL = "https://api.notion.com/v1/oauth/token"


def build_google_authorize_url() -> tuple[str, str]:
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",  # required to receive a refresh_token
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", state


async def exchange_google_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return resp.json()  # {access_token, refresh_token, expires_in, id_token, ...}


async def get_google_user_email(access_token: str) -> str:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo", headers={"Authorization": f"Bearer {access_token}"}
        )
        resp.raise_for_status()
        return resp.json().get("email", "unknown")


def build_notion_authorize_url() -> tuple[str, str]:
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": settings.NOTION_CLIENT_ID,
        "redirect_uri": settings.NOTION_REDIRECT_URI,
        "response_type": "code",
        "owner": "user",
        "state": state,
    }
    return f"{NOTION_AUTH_URL}?{urlencode(params)}", state


async def exchange_notion_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            NOTION_TOKEN_URL,
            json={"grant_type": "authorization_code", "code": code, "redirect_uri": settings.NOTION_REDIRECT_URI},
            auth=(settings.NOTION_CLIENT_ID, settings.NOTION_CLIENT_SECRET),
        )
        resp.raise_for_status()
        return resp.json()  # {access_token, workspace_id, workspace_name, ...} (Notion tokens don't expire/rotate)
