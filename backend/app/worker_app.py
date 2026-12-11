import json
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from app.services.auth_utils import (
    SESSION_COOKIE_NAME,
    build_github_authorize_url_for,
    extract_bearer_or_cookie,
    hash_token,
    serialize_user,
    verify_oauth_state_with_secret,
)
from app.services.graph_ops import (
    build_llm_request_payload,
    compute_impact_report,
    finalize_qa_record,
    parse_llm_completion_response,
    retrieve_evidence,
    utc_now_iso,
)
from app.services.parsers.indexer import index_tar_gz_bytes
from app.services.security import extract_owner_repo, validate_git_ref, validate_github_url
from app.services.worker_store import (
    D1GraphStore,
    MemorySQLiteAsyncStore,
    NeonHTTPGraphStore,
    _BaseAsyncGraphStore,
)

FetchFn = Callable[..., Awaitable[Any]]
_ARCHIVE_PREFIX_SHA_RE = re.compile(r"^[^/]+-([0-9a-fA-F]{7,40})(?:/|$)")
_MODULE_MEMORY_STORE: MemorySQLiteAsyncStore | None = None


def _env_str(env: Any, key: str, default: str = "") -> str:
    if env is None:
        return default
    val = env.get(key) if isinstance(env, dict) else getattr(env, key, None)
    if val is None:
        return default
    text = str(val).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1].strip()
    return text if text else default


def _env_int(env: Any, key: str, default: int) -> int:
    raw = _env_str(env, key)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_store_for_env(env: Any, fetch_fn: FetchFn) -> _BaseAsyncGraphStore:
    db_url = _env_str(env, "DATABASE_URL")
    if db_url.startswith(("postgres://", "postgresql://")):
        return NeonHTTPGraphStore(db_url, fetch_fn)
    db = env.get("DB") if isinstance(env, dict) else getattr(env, "DB", None)
    if db is not None:
        return D1GraphStore(db)
    global _MODULE_MEMORY_STORE
    if _MODULE_MEMORY_STORE is None:
        _MODULE_MEMORY_STORE = MemorySQLiteAsyncStore()
    return _MODULE_MEMORY_STORE


class WorkerAPI:
    """Zero-dependency async HTTP router implementing CodeGraph API on Cloudflare Workers Free Tier."""

    def __init__(
        self,
        env: Any,
        fetch_fn: FetchFn,
        store: _BaseAsyncGraphStore | None = None,
    ) -> None:
        self.env = env
        self.fetch_fn = fetch_fn
        self.store = store or _get_store_for_env(env, fetch_fn)

        self.app_env = _env_str(env, "APP_ENV", "production")
        self.frontend_url = _env_str(env, "FRONTEND_URL", "http://localhost:3000")
        cors_raw = _env_str(env, "CORS_ORIGINS", "http://localhost:3000")
        self.allowed_origins = [o.strip() for o in cors_raw.split(",") if o.strip()]

        self.github_client_id = _env_str(env, "GITHUB_CLIENT_ID") or None
        self.github_client_secret = _env_str(env, "GITHUB_CLIENT_SECRET") or None
        self.github_oauth_redirect_uri = _env_str(env, "GITHUB_OAUTH_REDIRECT_URI") or None
        self.auth_secret = (
            _env_str(env, "AUTH_SECRET")
            or _env_str(env, "GITHUB_CLIENT_SECRET")
            or "codegraph-worker-dev-secret"
        )
        self.session_ttl_hours = _env_int(env, "SESSION_TTL_HOURS", 168)
        self.github_token = _env_str(env, "GITHUB_TOKEN") or None

        self.llm_api_key = _env_str(env, "GROQ_API_KEY") or _env_str(env, "LLM_API_KEY") or None
        self.llm_base_url = _env_str(env, "LLM_BASE_URL", "https://api.groq.com/openai/v1")
        self.llm_model = _env_str(env, "LLM_MODEL", "llama-3.3-70b-versatile")

        self.max_repo_files = _env_int(env, "MAX_REPO_FILES", 400)
        self.max_file_bytes = _env_int(env, "MAX_FILE_BYTES", 250_000)
        self.max_repo_bytes = _env_int(env, "MAX_REPO_BYTES", 15_000_000)

    @property
    def github_oauth_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)

    def _cors_headers(self, origin: str | None) -> dict[str, str]:
        headers: dict[str, str] = {"Vary": "Origin"}
        if origin and origin in self.allowed_origins:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"
            headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        return headers

    def _json_response(
        self,
        payload: Any,
        status: int = 200,
        origin: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], str]:
        headers = {"Content-Type": "application/json", **self._cors_headers(origin)}
        if extra_headers:
            headers.update(extra_headers)
        return status, headers, json.dumps(payload)

    def _redirect_response(self, location: str, origin: str | None = None) -> tuple[int, dict[str, str], str]:
        headers = {"Location": location, **self._cors_headers(origin)}
        return 302, headers, ""

    def _error_response(self, detail: str, status: int, origin: str | None = None) -> tuple[int, dict[str, str], str]:
        return self._json_response({"detail": detail}, status=status, origin=origin)

    async def _get_optional_user(self, headers: dict[str, str]) -> dict[str, Any] | None:
        token = extract_bearer_or_cookie(headers.get("authorization"), headers.get("cookie"))
        if not token:
            return None
        return await self.store.get_session_user(hash_token(token))

    async def _require_user(
        self,
        headers: dict[str, str],
        origin: str | None,
    ) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], str] | None]:
        user = await self._get_optional_user(headers)
        if not user:
            return None, self._error_response(
                "Authentication required. Sign in with GitHub to analyze and manage repositories.",
                401,
                origin=origin,
            )
        return user, None

    def _resolve_oauth_redirect_uri(self, parsed_url: Any) -> str:
        if self.github_oauth_redirect_uri:
            return self.github_oauth_redirect_uri
        if getattr(parsed_url, "scheme", "") and getattr(parsed_url, "netloc", ""):
            return f"{parsed_url.scheme}://{parsed_url.netloc}/api/v1/auth/github/callback"
        return "http://localhost:8787/api/v1/auth/github/callback"

    async def _exchange_github_code(self, code: str, redirect_uri: str) -> dict[str, Any]:
        if not self.github_oauth_configured:
            raise ValueError("GitHub OAuth is not configured on the server.")

        form_body = urlencode(
            {
                "client_id": self.github_client_id or "",
                "client_secret": self.github_client_secret or "",
                "code": code,
                "redirect_uri": redirect_uri,
            }
        )
        token_resp = await self.fetch_fn(
            "https://github.com/login/oauth/access_token",
            method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
            body=form_body,
        )
        if token_resp.status >= 400:
            raise ValueError(f"GitHub token request failed ({token_resp.status}).")
        token_data = await token_resp.json()
        if not isinstance(token_data, dict):
            token_data = dict(token_data)
        access_token = token_data.get("access_token")
        if not access_token:
            detail = token_data.get("error_description") or token_data.get("error") or "OAuth token exchange failed."
            raise ValueError(str(detail))

        gh_headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "CodeGraph-AI",
        }
        user_resp = await self.fetch_fn("https://api.github.com/user", method="GET", headers=gh_headers)
        if user_resp.status >= 400:
            raise ValueError(f"GitHub user lookup failed ({user_resp.status}).")
        gh_user = dict(await user_resp.json())

        email = gh_user.get("email")
        if not email:
            emails_resp = await self.fetch_fn("https://api.github.com/user/emails", method="GET", headers=gh_headers)
            if emails_resp.status == 200:
                emails = list(await emails_resp.json())
                primary = next((e for e in emails if e.get("primary") and e.get("verified")), None)
                fallback = next((e for e in emails if e.get("verified")), None)
                chosen = primary or fallback
                if chosen:
                    email = chosen.get("email")

        return await self.store.upsert_user(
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

    async def _run_archive_analysis(
        self,
        job_id: str,
        repo_id: str,
        canonical_url: str,
        ref: str | None,
        user_id: str,
    ) -> None:
        owner, name = extract_owner_repo(canonical_url)
        try:
            await self.store.update_job(job_id, status="running", stage="cloning", progress=20)
            tar_url = f"https://api.github.com/repos/{owner}/{name}/tarball"
            if ref:
                tar_url += f"/{ref}"
            req_headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": "CodeGraph-AI",
            }
            if self.github_token:
                req_headers["Authorization"] = f"Bearer {self.github_token}"

            resp = await self.fetch_fn(tar_url, method="GET", headers=req_headers)
            if resp.status >= 400:
                raise ValueError(f"GitHub archive download failed ({resp.status}). Check repo visibility or ref.")

            archive_bytes = await resp.bytes()
            if len(archive_bytes) > self.max_repo_bytes:
                raise ValueError(
                    f"Compressed repository archive exceeds limit ({len(archive_bytes)} > {self.max_repo_bytes} bytes)."
                )

            await self.store.update_job(job_id, stage="parsing", progress=55)
            result = index_tar_gz_bytes(
                archive_bytes,
                max_files=self.max_repo_files,
                max_file_bytes=self.max_file_bytes,
                max_total_bytes=self.max_repo_bytes,
            )

            commit_sha = None
            first_node_or_diag = None
            if hasattr(resp, "headers"):
                cd = resp.headers.get("content-disposition") or ""
                m = _ARCHIVE_PREFIX_SHA_RE.search(cd.replace("filename=", "").strip('"'))
                if m:
                    commit_sha = m.group(1)

            await self.store.update_job(
                job_id,
                stage="building_graph",
                progress=85,
                resolved_commit_sha=commit_sha,
            )

            resolved_branch = ref or "default"
            graph_payload: dict[str, Any] = {
                "repository_id": repo_id,
                "owner": owner,
                "name": name,
                "repository_url": canonical_url,
                "ref": resolved_branch,
                "resolved_commit_sha": commit_sha or first_node_or_diag,
                **result,
            }
            await self.store.save_graph(repo_id, graph_payload, user_id=user_id)

            summary = {
                "files_seen": result["files_seen"],
                "files_indexed": result["files_indexed"],
                "symbols_found": len(result["nodes"]),
                "edges_found": len(result["edges"]),
                "languages": result["languages"],
                "hotspots": result["hotspots"],
                "diagnostics": result["diagnostics"][:30],
            }
            await self.store.upsert_repository(
                {
                    "id": repo_id,
                    "user_id": user_id,
                    "owner": owner,
                    "name": name,
                    "canonical_url": canonical_url,
                    "default_branch": resolved_branch,
                    "resolved_commit_sha": commit_sha,
                    "status": "ready",
                    "summary": summary,
                }
            )
            await self.store.update_job(
                job_id,
                status="completed",
                stage="completed",
                progress=100,
                resolved_commit_sha=commit_sha,
                summary=summary,
            )
        except Exception as exc:  # noqa: BLE001
            await self.store.upsert_repository(
                {
                    "id": repo_id,
                    "user_id": user_id,
                    "owner": owner,
                    "name": name,
                    "canonical_url": canonical_url,
                    "default_branch": ref,
                    "status": "failed",
                }
            )
            await self.store.update_job(job_id, status="failed", stage="failed", error=str(exc)[:1000])

    async def _call_llm_async(self, question: str, evidence: dict[str, Any]) -> dict[str, Any] | None:
        if not self.llm_api_key:
            return None
        url = self.llm_base_url.rstrip("/") + "/chat/completions"
        payload = build_llm_request_payload(question, evidence, self.llm_model)
        try:
            resp = await self.fetch_fn(
                url,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.llm_api_key}",
                    "Content-Type": "application/json",
                },
                body=json.dumps(payload),
            )
            if resp.status >= 400:
                return None
            data = dict(await resp.json())
            return parse_llm_completion_response(data)
        except Exception:  # noqa: BLE001
            return None

    async def handle(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body_text: str = "",
        wait_until: Callable[[Awaitable[Any]], None] | None = None,
    ) -> tuple[int, dict[str, str], str]:
        norm_headers = {k.lower(): v for k, v in headers.items()}
        origin = norm_headers.get("origin")
        method_upper = method.upper()
        parsed = urlparse(url)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if method_upper == "OPTIONS":
            return 204, self._cors_headers(origin), ""

        if method_upper == "GET" and path == "/health":
            return self._json_response(
                {
                    "status": "ok",
                    "service": "codegraph-ai-api",
                    "runtime": "cloudflare-python-worker",
                    "llm_configured": bool(self.llm_api_key),
                    "llm_provider": "groq" if "groq.com" in self.llm_base_url else "custom",
                    "llm_model": self.llm_model,
                    "github_oauth_configured": self.github_oauth_configured,
                    "database_backend": self.store.backend_name,
                    "supported_languages": ["python", "typescript", "javascript"],
                },
                origin=origin,
            )

        if method_upper == "GET" and path == "/api/v1/auth/status":
            user = await self._get_optional_user(norm_headers)
            return self._json_response(
                {
                    "authenticated": user is not None,
                    "user": serialize_user(user) if user else None,
                    "github_oauth_configured": self.github_oauth_configured,
                    "database_backend": self.store.backend_name,
                },
                origin=origin,
            )

        if method_upper == "GET" and path == "/api/v1/auth/github/login":
            try:
                authorize_url = build_github_authorize_url_for(
                    client_id=self.github_client_id,
                    client_secret=self.github_client_secret,
                    redirect_uri=self._resolve_oauth_redirect_uri(parsed),
                    auth_secret=self.auth_secret,
                )
                return self._redirect_response(authorize_url, origin=origin)
            except ValueError as exc:
                return self._error_response(str(exc), 503, origin=origin)

        if method_upper == "GET" and path == "/api/v1/auth/github/callback":
            frontend_workspace = self.frontend_url.rstrip("/") + "/workspace"
            err = (query.get("error") or [None])[0]
            code = (query.get("code") or [None])[0]
            state = (query.get("state") or [None])[0]
            if err:
                return self._redirect_response(f"{frontend_workspace}?auth_error={err}", origin=origin)
            if not code or not state or not verify_oauth_state_with_secret(state, self.auth_secret):
                return self._redirect_response(f"{frontend_workspace}?auth_error=invalid_oauth_state", origin=origin)
            try:
                user = await self._exchange_github_code(code, self._resolve_oauth_redirect_uri(parsed))
                import secrets

                raw_code = secrets.token_urlsafe(24)
                expires_at = (datetime.now(UTC) + timedelta(seconds=120)).isoformat()
                await self.store.save_oauth_code(hash_token(raw_code), user["id"], expires_at)
                return self._redirect_response(f"{frontend_workspace}?auth_code={raw_code}", origin=origin)
            except Exception:  # noqa: BLE001
                return self._redirect_response(f"{frontend_workspace}?auth_error=github_oauth_failed", origin=origin)

        if method_upper == "POST" and path == "/api/v1/auth/exchange":
            try:
                body = json.loads(body_text or "{}")
                auth_code = str(body.get("auth_code") or "")
            except ValueError:
                return self._error_response("Invalid JSON body.", 400, origin=origin)
            if len(auth_code) < 8 or len(auth_code) > 200:
                return self._error_response("Invalid login exchange code.", 400, origin=origin)

            user_id = await self.store.consume_oauth_code(hash_token(auth_code))
            if not user_id:
                return self._error_response("Invalid or expired login exchange code.", 400, origin=origin)
            user = await self.store.get_user(user_id)
            if not user:
                return self._error_response("User account not found.", 400, origin=origin)

            import secrets

            raw_token = secrets.token_urlsafe(32)
            expires_at = (datetime.now(UTC) + timedelta(hours=self.session_ttl_hours)).isoformat()
            await self.store.create_session(hash_token(raw_token), user_id, expires_at)

            is_prod = self.app_env == "production"
            samesite = "None" if is_prod else "Lax"
            secure_attr = "; Secure" if is_prod else ""
            cookie_val = (
                f"{SESSION_COOKIE_NAME}={raw_token}; Max-Age={self.session_ttl_hours * 3600}; "
                f"Path=/; HttpOnly; SameSite={samesite}{secure_attr}"
            )
            return self._json_response(
                {"access_token": raw_token, "expires_at": expires_at, "user": serialize_user(user)},
                origin=origin,
                extra_headers={"Set-Cookie": cookie_val},
            )

        if method_upper == "POST" and path == "/api/v1/auth/logout":
            token = extract_bearer_or_cookie(norm_headers.get("authorization"), norm_headers.get("cookie"))
            if token:
                await self.store.delete_session(hash_token(token))
            is_prod = self.app_env == "production"
            samesite = "None" if is_prod else "Lax"
            secure_attr = "; Secure" if is_prod else ""
            cookie_val = f"{SESSION_COOKIE_NAME}=; Max-Age=0; Path=/; HttpOnly; SameSite={samesite}{secure_attr}"
            return self._json_response(
                {"logged_out": True},
                origin=origin,
                extra_headers={"Set-Cookie": cookie_val},
            )

        # Authenticated routes below
        user, auth_err = await self._require_user(norm_headers, origin)
        if auth_err is not None:
            return auth_err
        assert user is not None

        if method_upper == "GET" and path == "/api/v1/auth/me":
            repos = await self.store.list_repositories(user_id=user["id"])
            return self._json_response(
                {
                    "user": serialize_user(user),
                    "repository_count": len(repos),
                    "database_backend": self.store.backend_name,
                },
                origin=origin,
            )

        if method_upper == "GET" and path == "/api/v1/repositories":
            repos = await self.store.list_repositories(user_id=user["id"])
            return self._json_response({"repositories": repos}, origin=origin)

        if method_upper == "POST" and path == "/api/v1/analyses":
            try:
                body = json.loads(body_text or "{}")
                raw_url = str(body.get("repository_url") or "")
                raw_ref = body.get("ref")
                if raw_ref is not None and len(str(raw_ref)) > 100:
                    raise ValueError("Invalid Git ref.")
                canonical_url = validate_github_url(raw_url)
                clean_ref = validate_git_ref(raw_ref)
            except ValueError as exc:
                return self._error_response(str(exc), 400, origin=origin)

            owner, name = extract_owner_repo(canonical_url)
            job_id = "job_" + uuid.uuid4().hex[:12]
            repo_id = "repo_" + uuid.uuid4().hex[:12]
            now = utc_now_iso()

            await self.store.upsert_repository(
                {
                    "id": repo_id,
                    "user_id": user["id"],
                    "owner": owner,
                    "name": name,
                    "canonical_url": canonical_url,
                    "default_branch": clean_ref or "default",
                    "status": "queued",
                    "summary": {},
                    "created_at": now,
                }
            )
            await self.store.save_job(
                {
                    "job_id": job_id,
                    "user_id": user["id"],
                    "repository_id": repo_id,
                    "repository_url": canonical_url,
                    "requested_ref": clean_ref,
                    "resolved_commit_sha": None,
                    "status": "queued",
                    "stage": "queued",
                    "progress": 0,
                    "summary": {},
                    "error": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )

            coro = self._run_archive_analysis(job_id, repo_id, canonical_url, clean_ref, user["id"])
            if wait_until is not None:
                wait_until(coro)
            else:
                await coro

            return self._json_response(
                {
                    "job_id": job_id,
                    "repository_id": repo_id,
                    "status": "queued",
                    "message": "Analysis accepted",
                },
                status=202,
                origin=origin,
            )

        m_job = re.fullmatch(r"/api/v1/analyses/([^/]+)", path)
        if method_upper == "GET" and m_job:
            job = await self.store.get_job(m_job.group(1), user_id=user["id"])
            if not job:
                return self._error_response("Analysis job not found", 404, origin=origin)
            return self._json_response(job, origin=origin)

        m_repo = re.fullmatch(r"/api/v1/repositories/([^/]+)", path)
        if method_upper == "DELETE" and m_repo:
            repo_id = m_repo.group(1)
            deleted = await self.store.delete_repository(repo_id, user_id=user["id"])
            if not deleted:
                return self._error_response("Repository not found", 404, origin=origin)
            return self._json_response({"deleted": True, "repository_id": repo_id}, origin=origin)

        m_graph = re.fullmatch(r"/api/v1/repositories/([^/]+)/graph", path)
        if method_upper == "GET" and m_graph:
            repo_id = m_graph.group(1)
            graph = await self.store.get_graph(repo_id, user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            kind = (query.get("kind") or [None])[0]
            nodes = graph["nodes"]
            edges = graph["edges"]
            if kind:
                nodes = [n for n in nodes if n["kind"] == kind]
                allowed_ids = {n["id"] for n in nodes}
                edges = [e for e in edges if e["source"] in allowed_ids and e["target"] in allowed_ids]
            return self._json_response(
                {
                    "repository_id": graph["repository_id"],
                    "owner": graph.get("owner"),
                    "name": graph.get("name"),
                    "repository_url": graph.get("repository_url"),
                    "ref": graph.get("ref"),
                    "resolved_commit_sha": graph.get("resolved_commit_sha"),
                    "files_seen": graph.get("files_seen", 0),
                    "files_indexed": graph.get("files_indexed", 0),
                    "languages": graph.get("languages", {}),
                    "hotspots": graph.get("hotspots", []),
                    "external_references": graph.get("external_references", 0),
                    "diagnostics": graph.get("diagnostics", []),
                    "nodes": nodes,
                    "edges": edges,
                },
                origin=origin,
            )

        m_sym = re.fullmatch(r"/api/v1/repositories/([^/]+)/symbols", path)
        if method_upper == "GET" and m_sym:
            graph = await self.store.get_graph(m_sym.group(1), user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            q_val = ((query.get("q") or [""])[0])[:200]
            kind = (query.get("kind") or [None])[0]
            needle = q_val.strip().casefold()
            results = []
            for n in graph["nodes"]:
                if kind and n["kind"] != kind:
                    continue
                if (
                    not needle
                    or needle in n["name"].casefold()
                    or needle in n["qualified_name"].casefold()
                    or needle in n["file_path"].casefold()
                ):
                    results.append(n)
                if len(results) >= 100:
                    break
            return self._json_response(results, origin=origin)

        m_impact = re.fullmatch(r"/api/v1/repositories/([^/]+)/nodes/([^/]+)/impact", path)
        if method_upper == "GET" and m_impact:
            repo_id, node_id = m_impact.group(1), m_impact.group(2)
            graph = await self.store.get_graph(repo_id, user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            try:
                depth = max(1, min(5, int((query.get("depth") or ["2"])[0])))
                limit = max(1, min(200, int((query.get("limit") or ["80"])[0])))
            except ValueError:
                return self._error_response("Invalid depth or limit parameter.", 400, origin=origin)
            report = compute_impact_report(graph, node_id, depth=depth, limit=limit)
            if report is None:
                return self._error_response("Node not found", 404, origin=origin)
            return self._json_response(report, origin=origin)

        m_node = re.fullmatch(r"/api/v1/repositories/([^/]+)/nodes/([^/]+)", path)
        if method_upper == "GET" and m_node:
            repo_id, node_id = m_node.group(1), m_node.group(2)
            graph = await self.store.get_graph(repo_id, user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            by_id = {n["id"]: n for n in graph["nodes"]}
            node = by_id.get(node_id)
            if not node:
                return self._error_response("Node not found", 404, origin=origin)
            incoming = [{**e, "source_node": by_id.get(e["source"])} for e in graph["edges"] if e["target"] == node_id]
            outgoing = [{**e, "target_node": by_id.get(e["target"])} for e in graph["edges"] if e["source"] == node_id]
            chunk = next((c for c in graph.get("chunks", []) if c["node_id"] == node_id), None)
            return self._json_response(
                {
                    "node": node,
                    "incoming": incoming,
                    "outgoing": outgoing,
                    "source_snippet": chunk["content"] if chunk else None,
                },
                origin=origin,
            )

        m_ask = re.fullmatch(r"/api/v1/repositories/([^/]+)/ask", path)
        if method_upper == "POST" and m_ask:
            repo_id = m_ask.group(1)
            graph = await self.store.get_graph(repo_id, user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            try:
                body = json.loads(body_text or "{}")
            except ValueError:
                return self._error_response("Invalid JSON body.", 400, origin=origin)
            question = str(body.get("question") or "").strip()
            focus_node_id = body.get("focus_node_id")
            if len(question) < 2 or len(question) > 1000:
                return self._error_response("Question must be between 2 and 1000 characters.", 400, origin=origin)

            evidence = retrieve_evidence(graph, question, focus_node_id=focus_node_id)
            llm_res = await self._call_llm_async(question, evidence) if evidence["nodes"] else None
            record = finalize_qa_record(
                repo_id=repo_id,
                graph=graph,
                question=question,
                evidence=evidence,
                llm_res=llm_res,
                llm_base_url=self.llm_base_url,
                llm_model=self.llm_model,
            )
            await self.store.save_chat_message(repo_id, record, user_id=user["id"])
            return self._json_response(record, origin=origin)

        m_hist = re.fullmatch(r"/api/v1/repositories/([^/]+)/history", path)
        if method_upper == "GET" and m_hist:
            repo_id = m_hist.group(1)
            graph = await self.store.get_graph(repo_id, user_id=user["id"])
            if not graph:
                return self._error_response("Repository graph not found", 404, origin=origin)
            messages = await self.store.list_chat_messages(repo_id, user_id=user["id"])
            return self._json_response({"messages": messages}, origin=origin)

        return self._error_response("Not found", 404, origin=origin)
