from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


@pytest.fixture()
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.services import storage as storage_mod

    test_store = storage_mod.GraphStore(db_path=str(tmp_path / "test_auth.db"), database_url="")
    monkeypatch.setattr(storage_mod, "store", test_store)
    monkeypatch.setattr("app.main.store", test_store)
    monkeypatch.setattr("app.services.auth.store", test_store)
    monkeypatch.setattr("app.services.repository.store", test_store)
    monkeypatch.setattr("app.services.graph_rag.store", test_store)
    monkeypatch.setattr(settings, "github_client_id", "test_client_id")
    monkeypatch.setattr(settings, "github_client_secret", "test_client_secret")
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:3000")
    return TestClient(app), test_store


def test_github_oauth_login_callback_exchange_and_logout(auth_client):
    client, _ = auth_client

    # 1. Login redirects to GitHub authorize with signed state
    login_resp = client.get("/api/v1/auth/github/login", follow_redirects=False)
    assert login_resp.status_code == 302
    loc = login_resp.headers["location"]
    assert loc.startswith("https://github.com/login/oauth/authorize?")
    assert "client_id=test_client_id" in loc

    # Extract state from redirect URL
    from urllib.parse import parse_qs, urlparse

    state = parse_qs(urlparse(loc).query)["state"][0]

    # 2. Mock GitHub token & user endpoints for callback
    mock_http = MagicMock()
    token_res = MagicMock(status_code=200)
    token_res.json.return_value = {"access_token": "gho_mock_token"}
    user_res = MagicMock(status_code=200)
    user_res.json.return_value = {
        "id": 424242,
        "login": "octocat",
        "name": "The Octocat",
        "email": "octocat@github.com",
        "avatar_url": "https://avatars.githubusercontent.com/u/583231",
        "html_url": "https://github.com/octocat",
    }
    mock_http.__enter__.return_value.post.return_value = token_res
    mock_http.__enter__.return_value.get.return_value = user_res

    with patch("app.services.auth.httpx.Client", return_value=mock_http):
        cb_resp = client.get(f"/api/v1/auth/github/callback?code=gh_code_123&state={state}", follow_redirects=False)

    assert cb_resp.status_code == 302
    cb_loc = cb_resp.headers["location"]
    assert "auth_code=" in cb_loc
    auth_code = parse_qs(urlparse(cb_loc).query)["auth_code"][0]

    # 3. Exchange one-time code for session token
    ex_resp = client.post("/api/v1/auth/exchange", json={"auth_code": auth_code})
    assert ex_resp.status_code == 200
    data = ex_resp.json()
    assert data["user"]["username"] == "octocat"
    token = data["access_token"]

    # Reusing the one-time code must fail
    reuse_resp = client.post("/api/v1/auth/exchange", json={"auth_code": auth_code})
    assert reuse_resp.status_code == 400

    # 4. Authenticated /me works
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["username"] == "octocat"

    # 5. Logout invalidates session
    out_resp = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out_resp.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
