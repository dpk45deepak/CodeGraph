import json
import re
import sqlite3
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

from app.services.graph_ops import utc_now_iso

_QMARK_RE = re.compile(r"\?")

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        github_id TEXT UNIQUE NOT NULL,
        username TEXT NOT NULL,
        name TEXT,
        email TEXT,
        avatar_url TEXT,
        github_profile_url TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        last_login_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS oauth_codes (
        code_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS repositories (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        owner TEXT NOT NULL,
        name TEXT NOT NULL,
        canonical_url TEXT NOT NULL,
        default_branch TEXT,
        resolved_commit_sha TEXT,
        status TEXT NOT NULL,
        summary_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS analysis_jobs (
        job_id TEXT PRIMARY KEY,
        user_id TEXT,
        repository_id TEXT NOT NULL,
        repository_url TEXT NOT NULL,
        requested_ref TEXT,
        resolved_commit_sha TEXT,
        status TEXT NOT NULL,
        stage TEXT NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0,
        summary_json TEXT NOT NULL DEFAULT '{}',
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS graphs (
        repository_id TEXT PRIMARY KEY,
        user_id TEXT,
        nodes_json TEXT NOT NULL,
        edges_json TEXT NOT NULL,
        chunks_json TEXT NOT NULL,
        diagnostics_json TEXT NOT NULL,
        metadata_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chat_messages (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        repository_id TEXT NOT NULL,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        citations_json TEXT NOT NULL,
        graph_paths_json TEXT NOT NULL,
        limitations_json TEXT NOT NULL,
        mode TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_repos_user ON repositories(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_user ON analysis_jobs(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)",
]


class _BaseAsyncGraphStore:
    backend_name: str = "sqlite_memory"

    async def ensure_schema(self) -> None:
        raise NotImplementedError

    async def _query_all(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    async def _query_one(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        raise NotImplementedError

    async def _execute(self, sql: str, params: list[Any] | None = None) -> int:
        raise NotImplementedError

    async def upsert_user(self, user: dict[str, Any]) -> dict[str, Any]:
        await self.ensure_schema()
        now = utc_now_iso()
        await self._execute(
            """
            INSERT INTO users (
                id, github_id, username, name, email, avatar_url,
                github_profile_url, created_at, updated_at, last_login_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(github_id) DO UPDATE SET
                username = excluded.username,
                name = excluded.name,
                email = COALESCE(excluded.email, users.email),
                avatar_url = excluded.avatar_url,
                github_profile_url = excluded.github_profile_url,
                updated_at = excluded.updated_at,
                last_login_at = excluded.last_login_at
            """,
            [
                user["id"],
                str(user["github_id"]),
                user["username"],
                user.get("name"),
                user.get("email"),
                user.get("avatar_url"),
                user.get("github_profile_url"),
                user.get("created_at", now),
                now,
                now,
            ],
        )
        row = await self._query_one("SELECT * FROM users WHERE github_id = ?", [str(user["github_id"])])
        assert row is not None
        return row

    async def get_user(self, user_id: str) -> dict[str, Any] | None:
        await self.ensure_schema()
        return await self._query_one("SELECT * FROM users WHERE id = ?", [user_id])

    async def create_session(self, token_hash: str, user_id: str, expires_at: str) -> None:
        await self.ensure_schema()
        await self._execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            [token_hash, user_id, expires_at, utc_now_iso()],
        )

    async def get_session_user(self, token_hash: str) -> dict[str, Any] | None:
        await self.ensure_schema()
        row = await self._query_one(
            """
            SELECT u.*, s.expires_at AS session_expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            [token_hash],
        )
        if not row:
            return None
        if row["session_expires_at"] < utc_now_iso():
            await self._execute("DELETE FROM sessions WHERE token_hash = ?", [token_hash])
            return None
        row.pop("session_expires_at", None)
        return row

    async def delete_session(self, token_hash: str) -> None:
        await self.ensure_schema()
        await self._execute("DELETE FROM sessions WHERE token_hash = ?", [token_hash])

    async def save_oauth_code(self, code_hash: str, user_id: str, expires_at: str) -> None:
        await self.ensure_schema()
        await self._execute(
            "INSERT INTO oauth_codes (code_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            [code_hash, user_id, expires_at, utc_now_iso()],
        )

    async def consume_oauth_code(self, code_hash: str) -> str | None:
        await self.ensure_schema()
        row = await self._query_one(
            "SELECT user_id, expires_at FROM oauth_codes WHERE code_hash = ?",
            [code_hash],
        )
        await self._execute("DELETE FROM oauth_codes WHERE code_hash = ?", [code_hash])
        if not row or row["expires_at"] < utc_now_iso():
            return None
        return str(row["user_id"])

    async def upsert_repository(self, repo: dict[str, Any]) -> None:
        await self.ensure_schema()
        now = utc_now_iso()
        await self._execute(
            """
            INSERT INTO repositories (
                id, user_id, owner, name, canonical_url, default_branch,
                resolved_commit_sha, status, summary_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                user_id = COALESCE(excluded.user_id, repositories.user_id),
                default_branch = excluded.default_branch,
                resolved_commit_sha = excluded.resolved_commit_sha,
                status = excluded.status,
                summary_json = excluded.summary_json,
                updated_at = excluded.updated_at
            """,
            [
                repo["id"],
                repo.get("user_id"),
                repo["owner"],
                repo["name"],
                repo["canonical_url"],
                repo.get("default_branch"),
                repo.get("resolved_commit_sha"),
                repo["status"],
                json.dumps(repo.get("summary", {})),
                repo.get("created_at", now),
                now,
            ],
        )

    async def list_repositories(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        await self.ensure_schema()
        rows = await self._query_all(
            "SELECT * FROM repositories WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
            [user_id, limit],
        )
        return [
            {
                "repository_id": row["id"],
                "user_id": row["user_id"],
                "owner": row["owner"],
                "name": row["name"],
                "canonical_url": row["canonical_url"],
                "default_branch": row["default_branch"],
                "resolved_commit_sha": row["resolved_commit_sha"],
                "status": row["status"],
                "summary": json.loads(row["summary_json"] or "{}"),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    async def delete_repository(self, repo_id: str, user_id: str) -> bool:
        await self.ensure_schema()
        changes = await self._execute(
            "DELETE FROM repositories WHERE id = ? AND user_id = ?",
            [repo_id, user_id],
        )
        if changes > 0:
            await self._execute("DELETE FROM graphs WHERE repository_id = ?", [repo_id])
            await self._execute("DELETE FROM analysis_jobs WHERE repository_id = ?", [repo_id])
            await self._execute("DELETE FROM chat_messages WHERE repository_id = ?", [repo_id])
            return True
        return False

    async def save_job(self, job: dict[str, Any]) -> None:
        await self.ensure_schema()
        now = utc_now_iso()
        await self._execute(
            """
            INSERT INTO analysis_jobs (
                job_id, user_id, repository_id, repository_url, requested_ref,
                resolved_commit_sha, status, stage, progress, summary_json,
                error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                job["job_id"],
                job.get("user_id"),
                job["repository_id"],
                job.get("repository_url", ""),
                job.get("requested_ref"),
                job.get("resolved_commit_sha"),
                job["status"],
                job["stage"],
                int(job.get("progress", 0)),
                json.dumps(job.get("summary", {})),
                job.get("error"),
                job.get("created_at", now),
                now,
            ],
        )

    async def update_job(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        await self.ensure_schema()
        current = await self.get_job(job_id)
        if not current:
            return None
        current.update(fields)
        current["updated_at"] = utc_now_iso()
        await self._execute(
            """
            UPDATE analysis_jobs SET
                resolved_commit_sha = ?,
                status = ?,
                stage = ?,
                progress = ?,
                summary_json = ?,
                error = ?,
                updated_at = ?
            WHERE job_id = ?
            """,
            [
                current.get("resolved_commit_sha"),
                current["status"],
                current["stage"],
                int(current.get("progress", 0)),
                json.dumps(current.get("summary", {})),
                current.get("error"),
                current["updated_at"],
                job_id,
            ],
        )
        return current

    async def get_job(self, job_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        await self.ensure_schema()
        if user_id is not None:
            row = await self._query_one(
                "SELECT * FROM analysis_jobs WHERE job_id = ? AND user_id = ?",
                [job_id, user_id],
            )
        else:
            row = await self._query_one("SELECT * FROM analysis_jobs WHERE job_id = ?", [job_id])
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "user_id": row["user_id"],
            "repository_id": row["repository_id"],
            "repository_url": row["repository_url"],
            "requested_ref": row["requested_ref"],
            "resolved_commit_sha": row["resolved_commit_sha"],
            "status": row["status"],
            "stage": row["stage"],
            "progress": row["progress"],
            "summary": json.loads(row["summary_json"] or "{}"),
            "error": row["error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    async def save_graph(self, repo_id: str, graph: dict[str, Any], user_id: str | None = None) -> None:
        await self.ensure_schema()
        metadata = {
            "files_seen": graph.get("files_seen", 0),
            "files_indexed": graph.get("files_indexed", 0),
            "languages": graph.get("languages", {}),
            "hotspots": graph.get("hotspots", []),
            "external_references": graph.get("external_references", 0),
            "resolved_commit_sha": graph.get("resolved_commit_sha"),
            "repository_url": graph.get("repository_url"),
            "owner": graph.get("owner"),
            "name": graph.get("name"),
            "ref": graph.get("ref"),
        }
        await self._execute(
            """
            INSERT INTO graphs (
                repository_id, user_id, nodes_json, edges_json, chunks_json, diagnostics_json, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(repository_id) DO UPDATE SET
                user_id = COALESCE(excluded.user_id, graphs.user_id),
                nodes_json = excluded.nodes_json,
                edges_json = excluded.edges_json,
                chunks_json = excluded.chunks_json,
                diagnostics_json = excluded.diagnostics_json,
                metadata_json = excluded.metadata_json
            """,
            [
                repo_id,
                user_id,
                json.dumps(graph.get("nodes", [])),
                json.dumps(graph.get("edges", [])),
                json.dumps(graph.get("chunks", [])),
                json.dumps(graph.get("diagnostics", [])),
                json.dumps(metadata),
            ],
        )

    async def get_graph(self, repo_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        await self.ensure_schema()
        if user_id is not None:
            row = await self._query_one(
                "SELECT * FROM graphs WHERE repository_id = ? AND user_id = ?",
                [repo_id, user_id],
            )
        else:
            row = await self._query_one("SELECT * FROM graphs WHERE repository_id = ?", [repo_id])
        if not row:
            return None
        meta = json.loads(row["metadata_json"] or "{}")
        return {
            "repository_id": row["repository_id"],
            "user_id": row["user_id"],
            "nodes": json.loads(row["nodes_json"] or "[]"),
            "edges": json.loads(row["edges_json"] or "[]"),
            "chunks": json.loads(row["chunks_json"] or "[]"),
            "diagnostics": json.loads(row["diagnostics_json"] or "[]"),
            **meta,
        }

    async def save_chat_message(self, repo_id: str, msg: dict[str, Any], user_id: str | None = None) -> None:
        await self.ensure_schema()
        await self._execute(
            """
            INSERT INTO chat_messages (
                id, user_id, repository_id, question, answer, citations_json,
                graph_paths_json, limitations_json, mode, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                msg["id"],
                user_id,
                repo_id,
                msg["question"],
                msg["answer"],
                json.dumps(msg.get("citations", [])),
                json.dumps(msg.get("graph_paths", [])),
                json.dumps(msg.get("limitations", [])),
                msg.get("mode", "evidence_synthesizer"),
                msg.get("created_at", utc_now_iso()),
            ],
        )

    async def list_chat_messages(self, repo_id: str, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        await self.ensure_schema()
        rows = await self._query_all(
            "SELECT * FROM chat_messages WHERE repository_id = ? AND user_id = ? ORDER BY created_at ASC LIMIT ?",
            [repo_id, user_id, limit],
        )
        return [
            {
                "id": row["id"],
                "repository_id": row["repository_id"],
                "question": row["question"],
                "answer": row["answer"],
                "citations": json.loads(row["citations_json"] or "[]"),
                "graph_paths": json.loads(row["graph_paths_json"] or "[]"),
                "limitations": json.loads(row["limitations_json"] or "[]"),
                "mode": row["mode"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]


class D1GraphStore(_BaseAsyncGraphStore):
    """Cloudflare D1 binding adapter for Workers Free Tier persistence."""

    backend_name = "cloudflare_d1"

    def __init__(self, db: Any) -> None:
        self.db = db
        self._schema_ready = False

    async def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        stmts = [self.db.prepare(sql) for sql in SCHEMA_STATEMENTS]
        await self.db.batch(stmts)
        self._schema_ready = True

    def _prepare(self, sql: str, params: list[Any] | None = None) -> Any:
        stmt = self.db.prepare(sql)
        if params:
            stmt = stmt.bind(*params)
        return stmt

    async def _query_all(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        res = await self._prepare(sql, params).all()
        rows = res.get("results", []) if isinstance(res, dict) else []
        return [dict(r) for r in rows]

    async def _query_one(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        row = await self._prepare(sql, params).first()
        return dict(row) if row else None

    async def _execute(self, sql: str, params: list[Any] | None = None) -> int:
        res = await self._prepare(sql, params).run()
        if isinstance(res, dict):
            meta = res.get("meta") or {}
            return int(meta.get("changes", 0))
        return 0


class MemorySQLiteAsyncStore(_BaseAsyncGraphStore):
    """In-memory SQLite async store used for unit tests or when D1 is unbound."""

    backend_name = "sqlite_memory"

    def __init__(self) -> None:
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._schema_ready = False

    async def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        for stmt in SCHEMA_STATEMENTS:
            self._conn.execute(stmt)
        self._conn.commit()
        self._schema_ready = True

    async def _query_all(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        cur = self._conn.execute(sql, tuple(params or []))
        return [dict(r) for r in cur.fetchall()]

    async def _query_one(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        cur = self._conn.execute(sql, tuple(params or []))
        row = cur.fetchone()
        return dict(row) if row else None

    async def _execute(self, sql: str, params: list[Any] | None = None) -> int:
        cur = self._conn.execute(sql, tuple(params or []))
        self._conn.commit()
        return cur.rowcount


def _to_pg_placeholders(sql: str) -> str:
    idx = 0

    def _repl(_: re.Match[str]) -> str:
        nonlocal idx
        idx += 1
        return f"${idx}"

    return _QMARK_RE.sub(_repl, sql)


class NeonHTTPGraphStore(_BaseAsyncGraphStore):
    """Neon PostgreSQL Serverless HTTP (/sql) adapter for Cloudflare Workers."""

    backend_name = "neon_postgres"

    def __init__(self, database_url: str, fetch_fn: Callable[..., Awaitable[Any]]) -> None:
        self.database_url = database_url.strip()
        parsed = urlparse(self.database_url)
        if not parsed.hostname:
            raise ValueError("Invalid DATABASE_URL: missing Neon hostname.")
        self.endpoint = f"https://{parsed.hostname}/sql"
        self.fetch_fn = fetch_fn
        self._schema_ready = False

    async def _post_sql(self, sql: str, params: list[Any] | None = None) -> dict[str, Any]:
        pg_sql = _to_pg_placeholders(sql)
        resp = await self.fetch_fn(
            self.endpoint,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Neon-Connection-String": self.database_url,
            },
            body=json.dumps({"query": pg_sql, "params": params or []}),
        )
        if resp.status >= 400:
            err_text = await resp.text() if hasattr(resp, "text") else f"HTTP {resp.status}"
            raise RuntimeError(f"Neon SQL request failed ({resp.status}): {err_text[:300]}")
        data = await resp.json()
        return dict(data) if not isinstance(data, dict) else data

    async def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        # Fast-path check avoids 10 DDL subrequests on every Worker cold start.
        check = await self._post_sql("SELECT to_regclass('public.chat_messages') AS ready")
        rows = check.get("rows") or []
        if rows and rows[0].get("ready"):
            self._schema_ready = True
            return

        for stmt in SCHEMA_STATEMENTS:
            await self._post_sql(stmt)
        for table in ("repositories", "analysis_jobs", "graphs", "chat_messages"):
            await self._post_sql(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS user_id TEXT")
        self._schema_ready = True

    async def _query_all(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        data = await self._post_sql(sql, params)
        return [dict(r) for r in (data.get("rows") or [])]

    async def _query_one(self, sql: str, params: list[Any] | None = None) -> dict[str, Any] | None:
        rows = await self._query_all(sql, params)
        return rows[0] if rows else None

    async def _execute(self, sql: str, params: list[Any] | None = None) -> int:
        data = await self._post_sql(sql, params)
        return int(data.get("rowCount") or 0)
