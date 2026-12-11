from typing import Annotated, Any

try:
    from workers import asgi
except ImportError:  # Local uvicorn / pytest environments do not install Cloudflare `workers`
    asgi = None

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, HttpUrl

from app.core.config import settings
from app.services.auth import (
    SESSION_COOKIE_NAME,
    build_github_authorize_url,
    create_one_time_auth_code,
    exchange_github_code_for_user,
    exchange_one_time_code_for_session,
    get_optional_user,
    require_current_user,
    revoke_request_session,
    serialize_user,
    verify_oauth_state,
)
from app.services.graph_ops import compute_impact_report
from app.services.graph_rag import answer_repository_question
from app.services.repository import create_analysis, run_analysis
from app.services.security import validate_git_ref, validate_github_url
from app.services.storage import store

app = FastAPI(
    title="CodeGraph AI API",
    version="0.3.0",
    description="Authenticated repository graph analysis, impact traversal, and grounded Q&A API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class AnalysisRequest(BaseModel):
    repository_url: HttpUrl
    ref: str | None = Field(default=None, max_length=100)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    focus_node_id: str | None = Field(default=None, max_length=64)


class AuthExchangeRequest(BaseModel):
    auth_code: str = Field(..., min_length=8, max_length=200)


CurrentUser = Annotated[dict[str, Any], Depends(require_current_user)]


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "codegraph-ai-api",
        "llm_configured": bool(settings.resolved_llm_api_key),
        "llm_provider": "groq" if "groq.com" in settings.llm_base_url else "custom",
        "llm_model": settings.llm_model,
        "github_oauth_configured": settings.github_oauth_configured,
        "database_backend": "neon_postgres" if store.is_postgres else "sqlite",
        "supported_languages": ["python", "typescript", "javascript"],
    }


# ---------------- Authentication (GitHub OAuth) ----------------


@app.get("/api/v1/auth/status")
def auth_status(request: Request) -> dict[str, Any]:
    user = get_optional_user(request)
    return {
        "authenticated": user is not None,
        "user": serialize_user(user) if user else None,
        "github_oauth_configured": settings.github_oauth_configured,
        "database_backend": "neon_postgres" if store.is_postgres else "sqlite",
    }


@app.get("/api/v1/auth/github/login")
def github_login() -> RedirectResponse:
    try:
        authorize_url = build_github_authorize_url()
        return RedirectResponse(url=authorize_url, status_code=302)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/auth/github/callback")
def github_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    frontend_workspace = settings.frontend_url.rstrip("/") + "/workspace"
    if error:
        return RedirectResponse(url=f"{frontend_workspace}?auth_error={error}", status_code=302)
    if not code or not state or not verify_oauth_state(state):
        return RedirectResponse(url=f"{frontend_workspace}?auth_error=invalid_oauth_state", status_code=302)

    try:
        user = exchange_github_code_for_user(code)
        one_time_code = create_one_time_auth_code(user["id"])
        return RedirectResponse(url=f"{frontend_workspace}?auth_code={one_time_code}", status_code=302)
    except Exception:  # noqa: BLE001 - redirect gracefully to frontend on OAuth error
        return RedirectResponse(url=f"{frontend_workspace}?auth_error=github_oauth_failed", status_code=302)


@app.post("/api/v1/auth/exchange")
def auth_exchange(payload: AuthExchangeRequest, response: Response) -> dict[str, Any]:
    try:
        session_payload = exchange_one_time_code_for_session(payload.auth_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    is_prod = settings.app_env == "production"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_payload["access_token"],
        httponly=True,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
        max_age=settings.session_ttl_hours * 3600,
    )
    return session_payload


@app.get("/api/v1/auth/me")
def auth_me(user: CurrentUser) -> dict[str, Any]:
    repos = store.list_repositories(user_id=user["id"])
    return {
        "user": serialize_user(user),
        "repository_count": len(repos),
        "database_backend": "neon_postgres" if store.is_postgres else "sqlite",
    }


@app.post("/api/v1/auth/logout")
def auth_logout(request: Request, response: Response) -> dict[str, bool]:
    is_prod = settings.app_env == "production"
    revoke_request_session(request)
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        samesite="none" if is_prod else "lax",
        secure=is_prod,
    )
    return {"logged_out": True}


# ---------------- Authenticated Repository & Graph Endpoints ----------------


@app.get("/api/v1/repositories")
def list_repositories(user: CurrentUser) -> dict[str, Any]:
    return {"repositories": store.list_repositories(user_id=user["id"])}


@app.post("/api/v1/analyses", status_code=202)
def create_analysis_endpoint(
    payload: AnalysisRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
) -> dict[str, Any]:
    try:
        url = validate_github_url(str(payload.repository_url))
        clean_ref = validate_git_ref(payload.ref)
        job = create_analysis(url, clean_ref, user_id=user["id"])
        background_tasks.add_task(run_analysis, job["job_id"], job["repository_id"], url, clean_ref, user["id"])
        return job
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/analyses/{job_id}")
def get_job(job_id: str, user: CurrentUser) -> dict[str, Any]:
    job = store.get_job(job_id, user_id=user["id"])
    if not job:
        raise HTTPException(status_code=404, detail="Analysis job not found")
    return job


@app.delete("/api/v1/repositories/{repo_id}")
def delete_repository(repo_id: str, user: CurrentUser) -> dict[str, Any]:
    deleted = store.delete_repository(repo_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Repository not found")
    return {"deleted": True, "repository_id": repo_id}


@app.get("/api/v1/repositories/{repo_id}/graph")
def get_graph(
    repo_id: str,
    user: CurrentUser,
    kind: str | None = Query(default=None, max_length=32),
) -> dict[str, Any]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")

    nodes = graph["nodes"]
    edges = graph["edges"]
    if kind:
        nodes = [n for n in nodes if n["kind"] == kind]
        allowed_ids = {n["id"] for n in nodes}
        edges = [e for e in edges if e["source"] in allowed_ids and e["target"] in allowed_ids]

    return {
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
    }


@app.get("/api/v1/repositories/{repo_id}/symbols")
def search_symbols(
    repo_id: str,
    user: CurrentUser,
    q: str = Query(default="", max_length=200),
    kind: str | None = Query(default=None, max_length=32),
) -> list[dict[str, Any]]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")
    needle = q.strip().casefold()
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
    return results


@app.get("/api/v1/repositories/{repo_id}/nodes/{node_id}")
def get_node(
    repo_id: str,
    node_id: str,
    user: CurrentUser,
) -> dict[str, Any]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")
    by_id = {n["id"]: n for n in graph["nodes"]}
    node = by_id.get(node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    incoming = []
    for e in graph["edges"]:
        if e["target"] == node_id:
            src = by_id.get(e["source"])
            incoming.append({**e, "source_node": src})

    outgoing = []
    for e in graph["edges"]:
        if e["source"] == node_id:
            tgt = by_id.get(e["target"])
            outgoing.append({**e, "target_node": tgt})

    chunk = next((c for c in graph.get("chunks", []) if c["node_id"] == node_id), None)
    return {
        "node": node,
        "incoming": incoming,
        "outgoing": outgoing,
        "source_snippet": chunk["content"] if chunk else None,
    }


@app.get("/api/v1/repositories/{repo_id}/nodes/{node_id}/impact")
def impact(
    repo_id: str,
    node_id: str,
    user: CurrentUser,
    depth: int = Query(default=2, ge=1, le=5),
    limit: int = Query(default=80, ge=1, le=200),
) -> dict[str, Any]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")
    report = compute_impact_report(graph, node_id, depth=depth, limit=limit)
    if report is None:
        raise HTTPException(status_code=404, detail="Node not found")
    return report


@app.post("/api/v1/repositories/{repo_id}/ask")
def ask_repository(
    repo_id: str,
    payload: AskRequest,
    user: CurrentUser,
) -> dict[str, Any]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")
    return answer_repository_question(
        repo_id=repo_id,
        graph=graph,
        question=payload.question.strip(),
        focus_node_id=payload.focus_node_id,
        user_id=user["id"],
    )


@app.get("/api/v1/repositories/{repo_id}/history")
def get_chat_history(repo_id: str, user: CurrentUser) -> dict[str, Any]:
    graph = store.get_graph(repo_id, user_id=user["id"])
    if not graph:
        raise HTTPException(status_code=404, detail="Repository graph not found")
    return {"messages": store.list_chat_messages(repo_id, user_id=user["id"])}


# Optional Cloudflare Workers ASGI adapter (active only inside Workers runtime)
if asgi is not None:
    Default = asgi.entrypoint(app)