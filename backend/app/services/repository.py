import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.services.parsers.indexer import index_directory
from app.services.security import (
    extract_owner_repo,
    validate_git_ref,
    validate_github_url,
    validate_public_dns,
)
from app.services.storage import store, utc_now_iso


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    return env


def run_analysis(
    job_id: str,
    repo_id: str,
    url: str,
    ref: str | None = None,
    user_id: str | None = None,
) -> None:
    temp_dir = Path(tempfile.mkdtemp(prefix="codegraph-"))
    owner, name = extract_owner_repo(url)
    try:
        if settings.verify_dns_ssrf:
            validate_public_dns("github.com")

        store.update_job(job_id, status="running", stage="cloning", progress=20)
        target = temp_dir / "repo"
        cmd = [
            "git",
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "-c",
            "core.symlinks=false",
        ]
        if ref:
            cmd.extend(["--branch", ref])
        cmd.extend(["--", url, str(target)])

        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            timeout=settings.clone_timeout_seconds,
            env=_git_env(),
        )

        sha_res = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        commit_sha = sha_res.stdout.strip() if sha_res.returncode == 0 else None

        branch_res = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--abbrev-ref", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        resolved_branch = ref or (branch_res.stdout.strip() if branch_res.returncode == 0 else "main")

        store.update_job(
            job_id,
            stage="parsing",
            progress=55,
            resolved_commit_sha=commit_sha,
        )

        result = index_directory(
            target,
            max_files=settings.max_repo_files,
            max_file_bytes=settings.max_file_bytes,
            max_total_bytes=settings.max_repo_bytes,
        )

        store.update_job(job_id, stage="building_graph", progress=85)

        graph_payload: dict[str, Any] = {
            "repository_id": repo_id,
            "owner": owner,
            "name": name,
            "repository_url": url,
            "ref": resolved_branch,
            "resolved_commit_sha": commit_sha,
            **result,
        }
        store.save_graph(repo_id, graph_payload, user_id=user_id)

        summary = {
            "files_seen": result["files_seen"],
            "files_indexed": result["files_indexed"],
            "symbols_found": len(result["nodes"]),
            "edges_found": len(result["edges"]),
            "languages": result["languages"],
            "hotspots": result["hotspots"],
            "diagnostics": result["diagnostics"][:30],
        }

        store.upsert_repository(
            {
                "id": repo_id,
                "user_id": user_id,
                "owner": owner,
                "name": name,
                "canonical_url": url,
                "default_branch": resolved_branch,
                "resolved_commit_sha": commit_sha,
                "status": "ready",
                "summary": summary,
            }
        )
        store.update_job(
            job_id,
            status="completed",
            stage="completed",
            progress=100,
            resolved_commit_sha=commit_sha,
            summary=summary,
        )
    except subprocess.TimeoutExpired:
        store.upsert_repository(
            {
                "id": repo_id,
                "user_id": user_id,
                "owner": owner,
                "name": name,
                "canonical_url": url,
                "default_branch": ref,
                "status": "failed",
            }
        )
        store.update_job(job_id, status="failed", stage="failed", error="Repository clone timed out.")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "Git clone failed")[-1000:]
        store.upsert_repository(
            {
                "id": repo_id,
                "user_id": user_id,
                "owner": owner,
                "name": name,
                "canonical_url": url,
                "default_branch": ref,
                "status": "failed",
            }
        )
        store.update_job(job_id, status="failed", stage="failed", error=detail)
    except Exception as exc:  # noqa: BLE001 - top-level background job failure boundary
        store.upsert_repository(
            {
                "id": repo_id,
                "user_id": user_id,
                "owner": owner,
                "name": name,
                "canonical_url": url,
                "default_branch": ref,
                "status": "failed",
            }
        )
        store.update_job(job_id, status="failed", stage="failed", error=str(exc)[:1000])
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def create_analysis(url: str, ref: str | None = None, user_id: str | None = None) -> dict[str, Any]:
    canonical_url = validate_github_url(url)
    clean_ref = validate_git_ref(ref)
    owner, name = extract_owner_repo(canonical_url)

    job_id = "job_" + uuid.uuid4().hex[:12]
    repo_id = "repo_" + uuid.uuid4().hex[:12]
    now = utc_now_iso()

    job = {
        "job_id": job_id,
        "user_id": user_id,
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
    store.upsert_repository(
        {
            "id": repo_id,
            "user_id": user_id,
            "owner": owner,
            "name": name,
            "canonical_url": canonical_url,
            "default_branch": clean_ref or "default",
            "status": "queued",
            "summary": {},
            "created_at": now,
        }
    )
    store.save_job(job)
    return {
        "job_id": job_id,
        "repository_id": repo_id,
        "status": "queued",
        "message": "Analysis accepted",
    }
