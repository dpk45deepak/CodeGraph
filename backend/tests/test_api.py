import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.auth import create_user_session
from app.services.repository import run_analysis


def _make_user_headers(store, github_id: str, username: str) -> tuple[str, dict[str, str]]:
    user = store.upsert_user(
        {
            "id": f"usr_{username}",
            "github_id": github_id,
            "username": username,
            "name": username,
            "email": f"{username}@example.com",
        }
    )
    token, _ = create_user_session(user["id"])
    return user["id"], {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from app.services import storage as storage_mod

    test_store = storage_mod.GraphStore(db_path=str(tmp_path / "test_codegraph.db"), database_url="")
    monkeypatch.setattr(storage_mod, "store", test_store)
    monkeypatch.setattr("app.main.store", test_store)
    monkeypatch.setattr("app.services.auth.store", test_store)
    monkeypatch.setattr("app.services.repository.store", test_store)
    monkeypatch.setattr("app.services.graph_rag.store", test_store)
    monkeypatch.setattr(settings, "verify_dns_ssrf", False)
    return TestClient(app), test_store


def test_health(client):
    test_client, _ = client
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "python" in data["supported_languages"]


def test_requires_authentication_for_repo_actions(client):
    test_client, _ = client
    assert test_client.get("/api/v1/repositories").status_code == 401
    assert (
        test_client.post(
            "/api/v1/analyses",
            json={"repository_url": "https://github.com/psf/requests", "ref": "main"},
        ).status_code
        == 401
    )


def test_rejects_non_github_url(client):
    test_client, store = client
    _, headers = _make_user_headers(store, "101", "alice")
    response = test_client.post(
        "/api/v1/analyses",
        headers=headers,
        json={"repository_url": "https://example.com/owner/repo", "ref": "main"},
    )
    assert response.status_code == 400


def test_rejects_invalid_ref(client):
    test_client, store = client
    _, headers = _make_user_headers(store, "102", "alice2")
    response = test_client.post(
        "/api/v1/analyses",
        headers=headers,
        json={"repository_url": "https://github.com/psf/requests", "ref": "--upload-pack=bad"},
    )
    assert response.status_code == 400


def test_end_to_end_authenticated_analysis_isolation_and_delete(client, tmp_path: Path):
    test_client, store = client
    alice_id, alice_headers = _make_user_headers(store, "201", "alice")
    _, bob_headers = _make_user_headers(store, "202", "bob")

    fixture_repo = tmp_path / "fixture_repo"
    (fixture_repo / "pkg").mkdir(parents=True)
    (fixture_repo / "tests").mkdir()
    (fixture_repo / "pkg" / "db.py").write_text(
        'def query_user(user_id: str) -> dict:\n    """Fetch user record."""\n    return {"id": user_id}\n',
        encoding="utf-8",
    )
    (fixture_repo / "pkg" / "auth.py").write_text(
        "from pkg.db import query_user\n\n"
        'def login(user_id: str) -> bool:\n    """Authenticate a user."""\n    return bool(query_user(user_id))\n',
        encoding="utf-8",
    )
    (fixture_repo / "pkg" / "routes.py").write_text(
        "from pkg.auth import login\n\n"
        "def handle_login(user_id: str) -> bool:\n    return login(user_id)\n",
        encoding="utf-8",
    )
    (fixture_repo / "tests" / "test_auth.py").write_text(
        "from pkg.auth import login\n\n"
        "def test_login_ok():\n    assert login('u1')\n",
        encoding="utf-8",
    )

    def fake_subprocess_run(cmd, *args, **kwargs):
        if cmd[:2] == ["git", "clone"]:
            target = Path(cmd[-1])
            shutil.copytree(fixture_repo, target)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if "rev-parse" in cmd and "HEAD" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123def456\n", stderr="")
        if "rev-parse" in cmd and "--abbrev-ref" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="main\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    with patch("app.services.repository.subprocess.run", side_effect=fake_subprocess_run):
        with patch("app.main.BackgroundTasks.add_task") as mock_bg:
            resp = test_client.post(
                "/api/v1/analyses",
                headers=alice_headers,
                json={"repository_url": "https://github.com/acme/demo-repo", "ref": "main"},
            )
            assert resp.status_code == 202
            created = resp.json()
            assert mock_bg.called

        run_analysis(
            created["job_id"],
            created["repository_id"],
            "https://github.com/acme/demo-repo",
            "main",
            user_id=alice_id,
        )

    repo_id = created["repository_id"]

    # Bob cannot see or access Alice's job or repository
    assert test_client.get(f"/api/v1/analyses/{created['job_id']}", headers=bob_headers).status_code == 404
    assert test_client.get("/api/v1/repositories", headers=bob_headers).json()["repositories"] == []
    assert test_client.get(f"/api/v1/repositories/{repo_id}/graph", headers=bob_headers).status_code == 404
    assert test_client.delete(f"/api/v1/repositories/{repo_id}", headers=bob_headers).status_code == 404

    # Alice sees job & repo
    job = test_client.get(f"/api/v1/analyses/{created['job_id']}", headers=alice_headers).json()
    assert job["status"] == "completed"
    assert job["summary"]["files_indexed"] == 4

    repos_resp = test_client.get("/api/v1/repositories", headers=alice_headers)
    assert any(r["repository_id"] == repo_id for r in repos_resp.json()["repositories"])

    graph_resp = test_client.get(f"/api/v1/repositories/{repo_id}/graph", headers=alice_headers)
    assert graph_resp.status_code == 200
    assert len(graph_resp.json()["nodes"]) >= 8

    sym_resp = test_client.get(f"/api/v1/repositories/{repo_id}/symbols?q=query_user", headers=alice_headers)
    query_user_id = sym_resp.json()[0]["id"]

    node_resp = test_client.get(f"/api/v1/repositories/{repo_id}/nodes/{query_user_id}", headers=alice_headers)
    assert "Fetch user record" in (node_resp.json()["source_snippet"] or "")

    impact_resp = test_client.get(
        f"/api/v1/repositories/{repo_id}/nodes/{query_user_id}/impact?depth=3",
        headers=alice_headers,
    )
    imp = impact_resp.json()
    assert "login" in {d["node"]["name"] for d in imp["direct"]}
    assert "handle_login" in {t["node"]["name"] for t in imp["transitive"]}
    assert "test_login_ok" in {t["node"]["name"] for t in imp["tests"]}

    ask_resp = test_client.post(
        f"/api/v1/repositories/{repo_id}/ask",
        headers=alice_headers,
        json={"question": "How does login authenticate a user?"},
    )
    assert any("auth.py" in c["file_path"] for c in ask_resp.json()["citations"])

    # Alice can delete her repository
    assert test_client.delete(f"/api/v1/repositories/{repo_id}", headers=alice_headers).status_code == 200
    assert test_client.get(f"/api/v1/repositories/{repo_id}/graph", headers=alice_headers).status_code == 404


def test_groq_llm_grounded_qa(client, monkeypatch: pytest.MonkeyPatch):
    test_client, store = client
    user_id, headers = _make_user_headers(store, "303", "groq_tester")
    repo_id = "repo_groq_demo"
    store.upsert_repository(
        {
            "id": repo_id,
            "user_id": user_id,
            "owner": "acme",
            "name": "groq-demo",
            "canonical_url": "https://github.com/acme/groq-demo",
            "status": "ready",
        }
    )
    store.save_graph(
        repo_id,
        {
            "nodes": [
                {
                    "id": "fn_auth",
                    "kind": "function",
                    "name": "verify_token",
                    "qualified_name": "auth.verify_token",
                    "file_path": "auth.py",
                    "start_line": 1,
                    "end_line": 5,
                    "language": "python",
                    "signature": "def verify_token(tok: str) -> bool",
                    "docstring": "Validate bearer token.",
                }
            ],
            "edges": [],
            "chunks": [
                {
                    "id": "ch_1",
                    "node_id": "fn_auth",
                    "file_path": "auth.py",
                    "start_line": 1,
                    "end_line": 5,
                    "symbol_name": "auth.verify_token",
                    "content": "def verify_token(tok: str) -> bool:\n    return bool(tok)",
                }
            ],
            "diagnostics": [],
        },
        user_id=user_id,
    )

    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_mock_key")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(settings, "llm_model", "llama-3.3-70b-versatile")

    mock_http = MagicMock()
    llm_resp = MagicMock(status_code=200)
    llm_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": '{"answer": "verify_token checks whether tok is truthy.", "citations": [{"file_path": "auth.py", "start_line": 1, "end_line": 5, "symbol_name": "auth.verify_token"}]}'
                }
            }
        ]
    }
    mock_http.__enter__.return_value.post.return_value = llm_resp

    with patch("app.services.graph_rag.httpx.Client", return_value=mock_http):
        resp = test_client.post(
            f"/api/v1/repositories/{repo_id}/ask",
            headers=headers,
            json={"question": "What does verify_token do?"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "groq:llama-3.3-70b-versatile"
    assert "truthy" in body["answer"]
    assert body["citations"][0]["file_path"] == "auth.py"
    called_url = mock_http.__enter__.return_value.post.call_args.args[0]
    assert called_url == "https://api.groq.com/openai/v1/chat/completions"
