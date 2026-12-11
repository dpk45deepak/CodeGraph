import asyncio
import io
import json
import tarfile
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.services.parsers.indexer import index_tar_gz_bytes
from app.services.worker_store import MemorySQLiteAsyncStore, NeonHTTPGraphStore
from app.worker_app import WorkerAPI


def _build_tar_gz(files: dict[str, bytes | str], symlinks: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for rel_path, content in files.items():
            raw = content.encode("utf-8") if isinstance(content, str) else content
            info = tarfile.TarInfo(name=f"acme-demo-abc1234/{rel_path}")
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
        for rel_path, target in (symlinks or {}).items():
            info = tarfile.TarInfo(name=f"acme-demo-abc1234/{rel_path}")
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tf.addfile(info)
    return buf.getvalue()


class _FakeFetchResponse:
    def __init__(self, status: int, json_data: Any = None, body_bytes: bytes = b"", headers: dict[str, str] | None = None):
        self.status = status
        self._json_data = json_data
        self._bytes = body_bytes
        self.headers = headers or {}

    async def json(self) -> Any:
        return self._json_data

    async def bytes(self) -> bytes:
        return self._bytes


def test_index_tar_gz_bytes_extracts_graph_and_skips_symlinks():
    archive = _build_tar_gz(
        {
            "pkg/db.py": 'def fetch_user(uid: str) -> dict:\n    return {"id": uid}\n',
            "pkg/auth.py": "from pkg.db import fetch_user\n\ndef login(uid: str) -> bool:\n    return bool(fetch_user(uid))\n",
            "web/index.ts": "export function ping(x: string): string { return x; }\n",
        },
        symlinks={"pkg/leak.py": "/etc/passwd"},
    )
    res = index_tar_gz_bytes(archive)
    assert res["files_indexed"] == 3
    assert res["languages"] == {"python": 2, "typescript": 1}
    assert any("symbolic link" in d.lower() for d in res["diagnostics"])
    names = {n["name"] for n in res["nodes"]}
    assert {"fetch_user", "login", "ping"}.issubset(names)


def test_worker_api_end_to_end_oauth_tarball_impact_and_ask():
    async def run() -> None:
        tar_bytes = _build_tar_gz(
            {
                "pkg/db.py": 'def query_user(user_id: str) -> dict:\n    """Fetch user."""\n    return {"id": user_id}\n',
                "pkg/auth.py": 'from pkg.db import query_user\n\ndef login(user_id: str) -> bool:\n    return bool(query_user(user_id))\n',
                "tests/test_auth.py": "from pkg.auth import login\n\ndef test_login():\n    assert login('u1')\n",
            }
        )

        async def fake_fetch(url: str, method: str = "GET", headers: dict[str, str] | None = None, body: str | None = None):
            if url == "https://github.com/login/oauth/access_token":
                return _FakeFetchResponse(200, json_data={"access_token": "gho_fake"})
            if url == "https://api.github.com/user":
                return _FakeFetchResponse(
                    200,
                    json_data={
                        "id": 9001,
                        "login": "octoworker",
                        "name": "Octo Worker",
                        "email": "octo@example.com",
                    },
                )
            if url.startswith("https://api.github.com/repos/acme/demo/tarball"):
                return _FakeFetchResponse(
                    200,
                    body_bytes=tar_bytes,
                    headers={"content-disposition": "attachment; filename=acme-demo-abc1234.tar.gz"},
                )
            if url.endswith("/chat/completions"):
                return _FakeFetchResponse(
                    200,
                    json_data={
                        "choices": [
                            {
                                "message": {
                                    "content": json.dumps(
                                        {
                                            "answer": "login calls query_user.",
                                            "citations": [
                                                {
                                                    "file_path": "pkg/auth.py",
                                                    "start_line": 1,
                                                    "end_line": 4,
                                                    "symbol_name": "pkg.auth.login",
                                                }
                                            ],
                                        }
                                    )
                                }
                            }
                        ]
                    },
                )
            return _FakeFetchResponse(404)

        env = {
            "APP_ENV": "production",
            "CORS_ORIGINS": "https://codegraph-ai-one.vercel.app",
            "FRONTEND_URL": "https://codegraph-ai-one.vercel.app",
            "GITHUB_CLIENT_ID": "cid_123",
            "GITHUB_CLIENT_SECRET": "csec_456",
            "AUTH_SECRET": "super-secret-signing-key",
            "GROQ_API_KEY": "gsk_fake_test",
        }
        api = WorkerAPI(env=env, fetch_fn=fake_fetch, store=MemorySQLiteAsyncStore())

        # Health + CORS preflight
        st, hdrs, raw = await api.handle("GET", "https://api.example/health", {"origin": "https://codegraph-ai-one.vercel.app"})
        assert st == 200
        assert hdrs["Access-Control-Allow-Origin"] == "https://codegraph-ai-one.vercel.app"
        assert json.loads(raw)["runtime"] == "cloudflare-python-worker"

        st, hdrs, _ = await api.handle("OPTIONS", "https://api.example/health", {"origin": "https://codegraph-ai-one.vercel.app"})
        assert st == 204

        # Unauthenticated repositories fails
        st, _, _ = await api.handle("GET", "https://api.example/api/v1/repositories", {})
        assert st == 401

        # OAuth login -> callback -> exchange
        st, hdrs, _ = await api.handle("GET", "https://api.example/api/v1/auth/github/login", {})
        assert st == 302
        login_qs = parse_qs(urlparse(hdrs["Location"]).query)
        assert login_qs["redirect_uri"] == ["https://api.example/api/v1/auth/github/callback"]
        state = login_qs["state"][0]

        st, hdrs, _ = await api.handle(
            "GET",
            f"https://api.example/api/v1/auth/github/callback?code=gh_code&state={state}",
            {},
        )
        assert st == 302
        auth_code = parse_qs(urlparse(hdrs["Location"]).query)["auth_code"][0]

        st, hdrs, raw = await api.handle(
            "POST",
            "https://api.example/api/v1/auth/exchange",
            {},
            body_text=json.dumps({"auth_code": auth_code}),
        )
        assert st == 200
        assert "SameSite=None; Secure" in hdrs["Set-Cookie"]
        token = json.loads(raw)["access_token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        # Create analysis via GitHub tarball
        st, _, raw = await api.handle(
            "POST",
            "https://api.example/api/v1/analyses",
            auth_headers,
            body_text=json.dumps({"repository_url": "https://github.com/acme/demo", "ref": "main"}),
        )
        assert st == 202
        created = json.loads(raw)

        st, _, raw = await api.handle("GET", f"https://api.example/api/v1/analyses/{created['job_id']}", auth_headers)
        assert st == 200
        job = json.loads(raw)
        assert job["status"] == "completed"
        assert job["summary"]["files_indexed"] == 3

        repo_id = created["repository_id"]
        st, _, raw = await api.handle("GET", f"https://api.example/api/v1/repositories/{repo_id}/symbols?q=query_user", auth_headers)
        assert st == 200
        node_id = json.loads(raw)[0]["id"]

        st, _, raw = await api.handle(
            "GET",
            f"https://api.example/api/v1/repositories/{repo_id}/nodes/{node_id}/impact?depth=2",
            auth_headers,
        )
        assert st == 200
        imp = json.loads(raw)
        assert "login" in {d["node"]["name"] for d in imp["direct"]}
        assert "test_login" in {t["node"]["name"] for t in imp["tests"]}

        st, _, raw = await api.handle(
            "POST",
            f"https://api.example/api/v1/repositories/{repo_id}/ask",
            auth_headers,
            body_text=json.dumps({"question": "How does login work?"}),
        )
        assert st == 200
        assert "pkg/auth.py" in {c["file_path"] for c in json.loads(raw)["citations"]}

    asyncio.run(run())


def test_neon_http_store_translates_placeholders_and_selects_postgres_backend():
    async def run() -> None:
        calls: list[dict[str, Any]] = []

        async def fake_neon_fetch(url: str, method: str = "POST", headers: dict[str, str] | None = None, body: str | None = None):
            payload = json.loads(body or "{}")
            calls.append({"url": url, "headers": headers or {}, "payload": payload})
            sql = payload["query"]
            if "to_regclass" in sql:
                return _FakeFetchResponse(200, json_data={"rows": [{"ready": "chat_messages"}]})
            if sql.startswith("INSERT INTO users"):
                return _FakeFetchResponse(200, json_data={"rows": [], "rowCount": 1})
            if sql.startswith("SELECT * FROM users"):
                return _FakeFetchResponse(
                    200,
                    json_data={
                        "rows": [
                            {
                                "id": "usr_1",
                                "github_id": "42",
                                "username": "neonuser",
                                "name": "Neon User",
                                "email": "n@example.com",
                                "avatar_url": None,
                                "github_profile_url": None,
                                "last_login_at": "2026-12-11T00:00:00+00:00",
                            }
                        ]
                    },
                )
            return _FakeFetchResponse(200, json_data={"rows": [], "rowCount": 0})

        dsn = "postgresql://user:pass@ep-test-pooler.aws.neon.tech/neondb?sslmode=require"
        store = NeonHTTPGraphStore(dsn, fake_neon_fetch)
        user = await store.upsert_user({"id": "usr_1", "github_id": "42", "username": "neonuser"})
        assert user["username"] == "neonuser"
        assert calls[0]["url"] == "https://ep-test-pooler.aws.neon.tech/sql"
        assert calls[0]["headers"]["Neon-Connection-String"] == dsn
        assert "$1" in calls[1]["payload"]["query"]
        assert "$10" in calls[1]["payload"]["query"]
        assert "?" not in calls[1]["payload"]["query"]

        api = WorkerAPI(env={"DATABASE_URL": f"'{dsn}'"}, fetch_fn=fake_neon_fetch)
        st, _, raw = await api.handle("GET", "https://api.example/health", {})
        assert st == 200
        assert json.loads(raw)["database_backend"] == "neon_postgres"

    asyncio.run(run())
