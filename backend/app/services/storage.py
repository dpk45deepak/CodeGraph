import json
import sqlite3
import threading
from datetime import UTC, datetime
from typing import Any

import psycopg2
import psycopg2.extras

from app.core.config import settings


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class GraphStore:
    """Thread-safe dual-driver persistence (Neon PostgreSQL or SQLite fallback)."""

    def __init__(self, db_path: str | None = None, database_url: str | None = None) -> None:
        self.database_url = database_url if database_url is not None else settings.database_url
        self.is_postgres = bool(
            self.database_url and self.database_url.strip().startswith(("postgres://", "postgresql://"))
        )
        self.db_path = db_path or settings.database_path
        self._lock = threading.RLock()
        self._memory_conn: sqlite3.Connection | None = None
        self._init_schema()

    def _connect(self) -> Any:
        if self.is_postgres:
            assert self.database_url is not None
            conn = psycopg2.connect(self.database_url, cursor_factory=psycopg2.extras.RealDictCursor)
            return conn
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._memory_conn.row_factory = sqlite3.Row
            return self._memory_conn
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _close(self, conn: Any) -> None:
        if self.is_postgres or self.db_path != ":memory:":
            conn.close()

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def _exec(self, conn: Any, query: str, params: tuple[Any, ...] = ()) -> Any:
        sql = self._sql(query)
        if self.is_postgres:
            cur = conn.cursor()
            cur.execute(sql, params)
            return cur
        return conn.execute(sql, params)

    def _init_schema(self) -> None:
        statements = [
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
        ]

        with self._lock:
            conn = self._connect()
            try:
                for stmt in statements:
                    self._exec(conn, stmt)

                # Safe schema migration for existing local SQLite databases lacking user_id
                if not self.is_postgres:
                    for table in ("repositories", "analysis_jobs", "graphs", "chat_messages"):
                        cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
                        if "user_id" not in cols:
                            conn.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT")
                else:
                    for table in ("repositories", "analysis_jobs", "graphs", "chat_messages"):
                        self._exec(conn, f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS user_id TEXT")

                self._exec(conn, "CREATE INDEX IF NOT EXISTS idx_repos_user ON repositories(user_id)")
                self._exec(conn, "CREATE INDEX IF NOT EXISTS idx_jobs_user ON analysis_jobs(user_id)")
                self._exec(conn, "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
                conn.commit()
            finally:
                self._close(conn)

    # ---------------- Users & Sessions ----------------

    def upsert_user(self, user: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                now = utc_now_iso()
                self._exec(
                    conn,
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
                    (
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
                    ),
                )
                conn.commit()
                row = self._exec(
                    conn,
                    "SELECT * FROM users WHERE github_id = ?",
                    (str(user["github_id"]),),
                ).fetchone()
                return dict(row)
            finally:
                self._close(conn)

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = self._exec(conn, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
                return dict(row) if row else None
            finally:
                self._close(conn)

    def create_session(self, token_hash: str, user_id: str, expires_at: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                self._exec(
                    conn,
                    "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                    (token_hash, user_id, expires_at, utc_now_iso()),
                )
                conn.commit()
            finally:
                self._close(conn)

    def get_session_user(self, token_hash: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = self._exec(
                    conn,
                    """
                    SELECT u.*, s.expires_at AS session_expires_at
                    FROM sessions s
                    JOIN users u ON u.id = s.user_id
                    WHERE s.token_hash = ?
                    """,
                    (token_hash,),
                ).fetchone()
                if not row:
                    return None
                data = dict(row)
                if data["session_expires_at"] < utc_now_iso():
                    self._exec(conn, "DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                    conn.commit()
                    return None
                data.pop("session_expires_at", None)
                return data
            finally:
                self._close(conn)

    def delete_session(self, token_hash: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                self._exec(conn, "DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                conn.commit()
            finally:
                self._close(conn)

    def save_oauth_code(self, code_hash: str, user_id: str, expires_at: str) -> None:
        with self._lock:
            conn = self._connect()
            try:
                self._exec(
                    conn,
                    "INSERT INTO oauth_codes (code_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                    (code_hash, user_id, expires_at, utc_now_iso()),
                )
                conn.commit()
            finally:
                self._close(conn)

    def consume_oauth_code(self, code_hash: str) -> str | None:
        with self._lock:
            conn = self._connect()
            try:
                row = self._exec(
                    conn,
                    "SELECT user_id, expires_at FROM oauth_codes WHERE code_hash = ?",
                    (code_hash,),
                ).fetchone()
                self._exec(conn, "DELETE FROM oauth_codes WHERE code_hash = ?", (code_hash,))
                conn.commit()
                if not row or row["expires_at"] < utc_now_iso():
                    return None
                return str(row["user_id"])
            finally:
                self._close(conn)

    # ---------------- Repositories, Jobs, Graphs, Chat ----------------

    def upsert_repository(self, repo: dict[str, Any]) -> None:
        with self._lock:
            conn = self._connect()
            try:
                now = utc_now_iso()
                self._exec(
                    conn,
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
                    (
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
                    ),
                )
                conn.commit()
            finally:
                self._close(conn)

    def list_repositories(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = self._exec(
                    conn,
                    "SELECT * FROM repositories WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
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
            finally:
                self._close(conn)

    def get_repository(self, repo_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                if user_id is not None:
                    row = self._exec(
                        conn,
                        "SELECT * FROM repositories WHERE id = ? AND user_id = ?",
                        (repo_id, user_id),
                    ).fetchone()
                else:
                    row = self._exec(conn, "SELECT * FROM repositories WHERE id = ?", (repo_id,)).fetchone()
                if not row:
                    return None
                return {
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
            finally:
                self._close(conn)

    def delete_repository(self, repo_id: str, user_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                cur = self._exec(
                    conn,
                    "DELETE FROM repositories WHERE id = ? AND user_id = ?",
                    (repo_id, user_id),
                )
                if cur.rowcount > 0:
                    self._exec(conn, "DELETE FROM graphs WHERE repository_id = ?", (repo_id,))
                    self._exec(conn, "DELETE FROM analysis_jobs WHERE repository_id = ?", (repo_id,))
                    self._exec(conn, "DELETE FROM chat_messages WHERE repository_id = ?", (repo_id,))
                conn.commit()
                return cur.rowcount > 0
            finally:
                self._close(conn)

    def save_job(self, job: dict[str, Any]) -> None:
        with self._lock:
            conn = self._connect()
            try:
                now = utc_now_iso()
                self._exec(
                    conn,
                    """
                    INSERT INTO analysis_jobs (
                        job_id, user_id, repository_id, repository_url, requested_ref,
                        resolved_commit_sha, status, stage, progress, summary_json,
                        error, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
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
                    ),
                )
                conn.commit()
            finally:
                self._close(conn)

    def update_job(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        with self._lock:
            current = self.get_job(job_id)
            if not current:
                return None
            current.update(fields)
            current["updated_at"] = utc_now_iso()
            conn = self._connect()
            try:
                self._exec(
                    conn,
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
                    (
                        current.get("resolved_commit_sha"),
                        current["status"],
                        current["stage"],
                        int(current.get("progress", 0)),
                        json.dumps(current.get("summary", {})),
                        current.get("error"),
                        current["updated_at"],
                        job_id,
                    ),
                )
                conn.commit()
                return current
            finally:
                self._close(conn)

    def get_job(self, job_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                if user_id is not None:
                    row = self._exec(
                        conn,
                        "SELECT * FROM analysis_jobs WHERE job_id = ? AND user_id = ?",
                        (job_id, user_id),
                    ).fetchone()
                else:
                    row = self._exec(conn, "SELECT * FROM analysis_jobs WHERE job_id = ?", (job_id,)).fetchone()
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
            finally:
                self._close(conn)

    def save_graph(self, repo_id: str, graph: dict[str, Any], user_id: str | None = None) -> None:
        with self._lock:
            conn = self._connect()
            try:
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
                self._exec(
                    conn,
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
                    (
                        repo_id,
                        user_id,
                        json.dumps(graph.get("nodes", [])),
                        json.dumps(graph.get("edges", [])),
                        json.dumps(graph.get("chunks", [])),
                        json.dumps(graph.get("diagnostics", [])),
                        json.dumps(metadata),
                    ),
                )
                conn.commit()
            finally:
                self._close(conn)

    def get_graph(self, repo_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                if user_id is not None:
                    row = self._exec(
                        conn,
                        "SELECT * FROM graphs WHERE repository_id = ? AND user_id = ?",
                        (repo_id, user_id),
                    ).fetchone()
                else:
                    row = self._exec(conn, "SELECT * FROM graphs WHERE repository_id = ?", (repo_id,)).fetchone()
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
            finally:
                self._close(conn)

    def save_chat_message(self, repo_id: str, msg: dict[str, Any], user_id: str | None = None) -> None:
        with self._lock:
            conn = self._connect()
            try:
                self._exec(
                    conn,
                    """
                    INSERT INTO chat_messages (
                        id, user_id, repository_id, question, answer, citations_json,
                        graph_paths_json, limitations_json, mode, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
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
                    ),
                )
                conn.commit()
            finally:
                self._close(conn)

    def list_chat_messages(self, repo_id: str, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = self._exec(
                    conn,
                    "SELECT * FROM chat_messages WHERE repository_id = ? AND user_id = ? ORDER BY created_at ASC LIMIT ?",
                    (repo_id, user_id, limit),
                ).fetchall()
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
            finally:
                self._close(conn)


store = GraphStore()
