import hashlib
import hmac
import secrets
import time
from typing import Any
from urllib.parse import urlencode

SESSION_COOKIE_NAME = "cg_session"


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def sign_oauth_state_with_secret(auth_secret: str, ttl_seconds: int = 600) -> str:
    nonce = secrets.token_urlsafe(16)
    expires = int(time.time()) + ttl_seconds
    payload = f"{nonce}.{expires}"
    sig = hmac.new(auth_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_oauth_state_with_secret(state: str, auth_secret: str) -> bool:
    parts = state.split(".")
    if len(parts) != 3:
        return False
    nonce, exp_str, sig = parts
    try:
        expires = int(exp_str)
    except ValueError:
        return False
    if expires < int(time.time()):
        return False
    payload = f"{nonce}.{exp_str}"
    expected = hmac.new(auth_secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def build_github_authorize_url_for(
    client_id: str | None,
    client_secret: str | None,
    redirect_uri: str,
    auth_secret: str,
) -> str:
    if not client_id or not client_secret:
        raise ValueError(
            "GitHub OAuth is not configured. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET."
        )
    state = sign_oauth_state_with_secret(auth_secret)
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
    )
    return f"https://github.com/login/oauth/authorize?{params}"


def serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "github_id": user["github_id"],
        "username": user["username"],
        "name": user.get("name"),
        "email": user.get("email"),
        "avatar_url": user.get("avatar_url"),
        "github_profile_url": user.get("github_profile_url"),
        "last_login_at": user.get("last_login_at"),
    }


def extract_bearer_or_cookie(auth_header: str | None, cookie_header: str | None) -> str | None:
    header = auth_header or ""
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        if token:
            return token
    if cookie_header:
        for part in cookie_header.split(";"):
            name, _, val = part.strip().partition("=")
            if name == SESSION_COOKIE_NAME and val.strip():
                return val.strip()
    return None
