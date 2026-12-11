import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import HTTPException, Request, status

from app.core.config import settings
from app.services.auth_utils import (
    SESSION_COOKIE_NAME,
    build_github_authorize_url_for,
    hash_token,
    serialize_user,
    sign_oauth_state_with_secret,
    verify_oauth_state_with_secret,
)
from app.services.storage import store, utc_now_iso


def _hash_token(raw: str) -> str:
    return hash_token(raw)


def sign_oauth_state(ttl_seconds: int = 600) -> str:
    return sign_oauth_state_with_secret(settings.auth_secret, ttl_seconds=ttl_seconds)


def verify_oauth_state(state: str) -> bool:
    return verify_oauth_state_with_secret(state, settings.auth_secret)


def build_github_authorize_url() -> str:
    return build_github_authorize_url_for(
        client_id=settings.github_client_id,
        client_secret=settings.github_client_secret,
        redirect_uri=settings.github_oauth_redirect_uri,
        auth_secret=settings.auth_secret,
    )


def exchange_github_code_for_user(code: str) -> dict[str, Any]:
    if not settings.github_oauth_configured:
        raise ValueError("GitHub OAuth is not configured on the server.")

    with httpx.Client(timeout=15.0) as client:
        token_resp = client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": settings.github_oauth_redirect_uri,
            },
        )
        token_resp.raise_for_status()
        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        if not access_token:
            detail = token_data.get("error_description") or token_data.get("error") or "OAuth token exchange failed."
            raise ValueError(detail)

        gh_headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "CodeGraph-AI",
        }
        user_resp = client.get("https://api.github.com/user", headers=gh_headers)
        user_resp.raise_for_status()
        gh_user = user_resp.json()

        email = gh_user.get("email")
        if not email:
            emails_resp = client.get("https://api.github.com/user/emails", headers=gh_headers)
            if emails_resp.status_code == 200:
                emails = emails_resp.json()
                primary = next((e for e in emails if e.get("primary") and e.get("verified")), None)
                fallback = next((e for e in emails if e.get("verified")), None)
                chosen = primary or fallback
                if chosen:
                    email = chosen.get("email")

    user_record = store.upsert_user(
        {
            "id": f"usr_{uuid.uuid4().hex[:12]}",
            "github_id": str(gh_user["id"]),
            "username": gh_user["login"],
            "name": gh_user.get("name") or gh_user["login"],
            "email": email,
            "avatar_url": gh_user.get("avatar_url"),
            "github_profile_url": gh_user.get("html_url"),
            "created_at": utc_now_iso(),
        }
    )
    return user_record


def create_one_time_auth_code(user_id: str) -> str:
    raw_code = secrets.token_urlsafe(24)
    expires_at = (datetime.now(UTC) + timedelta(seconds=120)).isoformat()
    store.save_oauth_code(_hash_token(raw_code), user_id, expires_at)
    return raw_code


def create_user_session(user_id: str) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(UTC) + timedelta(hours=settings.session_ttl_hours)).isoformat()
    store.create_session(_hash_token(raw_token), user_id, expires_at)
    return raw_token, expires_at


def exchange_one_time_code_for_session(auth_code: str) -> dict[str, Any]:
    user_id = store.consume_oauth_code(_hash_token(auth_code))
    if not user_id:
        raise ValueError("Invalid or expired login exchange code.")
    user = store.get_user(user_id)
    if not user:
        raise ValueError("User account not found.")
    token, expires_at = create_user_session(user_id)
    return {"access_token": token, "expires_at": expires_at, "user": serialize_user(user)}


def extract_session_token(request: Request) -> str | None:
    auth_header = request.headers.get("authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_optional_user(request: Request) -> dict[str, Any] | None:
    token = extract_session_token(request)
    if not token:
        return None
    return store.get_session_user(_hash_token(token))


def require_current_user(request: Request) -> dict[str, Any]:
    user = get_optional_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in with GitHub to analyze and manage repositories.",
        )
    return user


def revoke_request_session(request: Request) -> None:
    token = extract_session_token(request)
    if token:
        store.delete_session(_hash_token(token))
