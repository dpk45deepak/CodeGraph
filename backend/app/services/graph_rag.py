from typing import Any

import httpx

from app.core.config import settings
from app.services.graph_ops import (
    build_llm_request_payload,
    finalize_qa_record,
    parse_llm_completion_response,
    retrieve_evidence,
    synthesize_deterministic_answer,
    validate_citations,
)
from app.services.storage import store

# Re-exported for compatibility with existing callers/tests.
_retrieve_evidence = retrieve_evidence
_synthesize_deterministic_answer = synthesize_deterministic_answer
_validate_citations = validate_citations


def _call_llm_grounded(question: str, evidence: dict[str, Any]) -> dict[str, Any] | None:
    api_key = settings.resolved_llm_api_key
    if not api_key:
        return None

    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = build_llm_request_payload(question, evidence, settings.llm_model)

    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            return parse_llm_completion_response(resp.json())
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return None


def answer_repository_question(
    repo_id: str,
    graph: dict[str, Any],
    question: str,
    focus_node_id: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    evidence = retrieve_evidence(graph, question, focus_node_id=focus_node_id)
    llm_res = None
    if evidence["nodes"] and settings.resolved_llm_api_key:
        llm_res = _call_llm_grounded(question, evidence)

    record = finalize_qa_record(
        repo_id=repo_id,
        graph=graph,
        question=question,
        evidence=evidence,
        llm_res=llm_res,
        llm_base_url=settings.llm_base_url,
        llm_model=settings.llm_model,
    )
    store.save_chat_message(repo_id, record, user_id=user_id)
    return record
