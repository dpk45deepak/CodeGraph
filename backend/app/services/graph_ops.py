import json
import re
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

from app.services.security import redact_secrets

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")
_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "what", "how", "where",
    "which", "when", "does", "do", "is", "are", "was", "were", "can", "could",
    "about", "into", "your", "code", "codebase", "repo", "repository", "file",
    "files", "function", "functions", "class", "classes", "module", "modules",
    "explain", "show", "find", "tell", "me", "if", "change", "changes", "impact",
}


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _tokenize(text: str) -> list[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
    return [t for t in tokens if t not in _STOP_WORDS]


def _classify_intent(question: str) -> str:
    q = question.lower()
    if any(w in q for w in ("impact", "break", "depend", "caller", "affect", "blast")):
        return "impact"
    if any(w in q for w in ("test", "coverage", "spec")):
        return "tests"
    if any(w in q for w in ("trace", "flow", "call", "path", "route", "how does")):
        return "trace"
    if any(w in q for w in ("overview", "architecture", "structure", "summary")):
        return "overview"
    return "explain"


def retrieve_evidence(
    graph: dict[str, Any],
    question: str,
    focus_node_id: str | None = None,
    max_nodes: int = 8,
) -> dict[str, Any]:
    """Retrieve lexically matched seed symbols and bounded 2-hop graph context."""
    nodes: list[dict[str, Any]] = graph.get("nodes", [])
    edges: list[dict[str, Any]] = graph.get("edges", [])
    chunks: list[dict[str, Any]] = graph.get("chunks", [])

    by_id = {n["id"]: n for n in nodes}
    chunks_by_node: dict[str, dict[str, Any]] = {}
    for ch in chunks:
        chunks_by_node.setdefault(ch["node_id"], ch)

    tokens = _tokenize(question)
    intent = _classify_intent(question)

    scored: list[tuple[float, dict[str, Any]]] = []
    for node in nodes:
        score = 0.0
        if focus_node_id and node["id"] == focus_node_id:
            score += 8.0

        name_l = node["name"].lower()
        qname_l = node["qualified_name"].lower()
        path_l = node["file_path"].lower()
        doc_l = (node.get("docstring") or "").lower()
        chunk_text = (chunks_by_node.get(node["id"], {}).get("content") or "").lower()

        for tok in tokens:
            if tok == name_l:
                score += 6.0
            elif tok in name_l:
                score += 3.5
            if tok in qname_l:
                score += 2.5
            if tok in path_l:
                score += 1.5
            if tok in doc_l:
                score += 1.5
            if tok in chunk_text:
                score += min(3.0, 0.8 * chunk_text.count(tok))

        if intent == "tests" and node["kind"] == "test":
            score += 2.0
        if intent == "overview" and node["kind"] == "module":
            score += 1.0

        if score > 0:
            scored.append((score, node))

    scored.sort(key=lambda item: (-item[0], item[1]["kind"] == "module", item[1]["file_path"], item[1]["start_line"]))

    seed_nodes = [n for _, n in scored[:4]]
    if not seed_nodes and focus_node_id and focus_node_id in by_id:
        seed_nodes = [by_id[focus_node_id]]
    elif not seed_nodes and intent == "overview":
        hotspot_ids = [h["node_id"] for h in graph.get("hotspots", []) if h["node_id"] in by_id]
        seed_nodes = [by_id[nid] for nid in hotspot_ids[:4]] or nodes[:4]

    if not seed_nodes:
        return {"nodes": [], "chunks": [], "paths": [], "edges": [], "intent": intent}

    adj_out: dict[str, list[dict[str, Any]]] = {}
    adj_in: dict[str, list[dict[str, Any]]] = {}
    for edge in edges:
        adj_out.setdefault(edge["source"], []).append(edge)
        adj_in.setdefault(edge["target"], []).append(edge)

    selected_ids: list[str] = []
    seen_ids: set[str] = set()
    relevant_edges: list[dict[str, Any]] = []
    graph_paths: list[str] = []

    queue: deque[tuple[str, int]] = deque()
    for s in seed_nodes:
        if s["id"] not in seen_ids:
            seen_ids.add(s["id"])
            selected_ids.append(s["id"])
            queue.append((s["id"], 0))

    while queue and len(selected_ids) < max_nodes:
        curr_id, depth = queue.popleft()
        if depth >= 2:
            continue
        neighbors = [*adj_out.get(curr_id, []), *adj_in.get(curr_id, [])]
        for edge in neighbors:
            if len(selected_ids) >= max_nodes:
                break
            other_id = edge["target"] if edge["source"] == curr_id else edge["source"]
            if other_id not in by_id:
                continue
            relevant_edges.append(edge)
            src_node = by_id[edge["source"]]
            tgt_node = by_id[edge["target"]]
            path_str = f"{src_node['qualified_name']} --[{edge['kind']}]--> {tgt_node['qualified_name']} ({edge['evidence_file']}:{edge['evidence_line']})"
            if path_str not in graph_paths:
                graph_paths.append(path_str)
            if other_id not in seen_ids:
                seen_ids.add(other_id)
                selected_ids.append(other_id)
                queue.append((other_id, depth + 1))

    selected_nodes = [by_id[nid] for nid in selected_ids if nid in by_id]
    selected_chunks: list[dict[str, Any]] = []
    for node in selected_nodes:
        ch = chunks_by_node.get(node["id"])
        if ch:
            selected_chunks.append(ch)
        else:
            selected_chunks.append(
                {
                    "node_id": node["id"],
                    "file_path": node["file_path"],
                    "start_line": node["start_line"],
                    "end_line": node["end_line"],
                    "symbol_name": node["qualified_name"],
                    "content": node.get("signature") or node["name"],
                }
            )

    return {
        "nodes": selected_nodes,
        "chunks": selected_chunks[:max_nodes],
        "paths": graph_paths[:10],
        "edges": relevant_edges[:15],
        "intent": intent,
    }


def synthesize_deterministic_answer(
    question: str,
    evidence: dict[str, Any],
    graph: dict[str, Any],
) -> tuple[str, list[dict[str, Any]]]:
    """Generate a deterministic citation-backed answer from retrieved evidence."""
    nodes = evidence["nodes"]
    chunks = evidence["chunks"]
    paths = evidence["paths"]
    intent = evidence["intent"]

    if not nodes:
        return (
            "Not found in the indexed repository evidence. Try naming a specific symbol, file path, or module from the graph, or check if the relevant language is supported (Python, TypeScript, JavaScript).",
            [],
        )

    citations: list[dict[str, Any]] = []
    chunk_by_node = {c["node_id"]: c for c in chunks}

    lines: list[str] = []
    primary = nodes[0]
    if intent == "overview":
        langs = ", ".join(f"{k} ({v})" for k, v in (graph.get("languages") or {}).items()) or "unknown"
        lines.append(
            f"Based on static indexing of {graph.get('files_indexed', 0)} file(s) ({langs}), "
            f"the repository contains {len(graph.get('nodes', []))} symbols and {len(graph.get('edges', []))} relationships."
        )
    else:
        lines.append(
            f"Top matching symbol for \"{question}\" is `{primary['qualified_name']}` "
            f"({primary['kind']}) in `{primary['file_path']}:{primary['start_line']}-{primary['end_line']}`."
        )

    lines.append("")
    lines.append("Observed evidence:")
    for node in nodes[:5]:
        ch = chunk_by_node.get(node["id"])
        cite_ref = f"{node['file_path']}:{node['start_line']}-{node['end_line']}"
        desc = node.get("docstring") or node.get("signature") or node["kind"]
        first_line = str(desc).splitlines()[0][:140]
        lines.append(f"- `{node['qualified_name']}` ({node['kind']}) [{cite_ref}]: {first_line}")
        citations.append(
            {
                "node_id": node["id"],
                "symbol_name": node["qualified_name"],
                "file_path": node["file_path"],
                "start_line": node["start_line"],
                "end_line": node["end_line"],
                "excerpt": (ch["content"][:220] if ch else first_line),
            }
        )

    if paths:
        lines.append("")
        lines.append("Connected graph relationships:")
        for p in paths[:5]:
            lines.append(f"- {p}")

    return "\n".join(lines), citations


def validate_citations(
    raw_citations: list[dict[str, Any]],
    allowed_chunks: list[dict[str, Any]],
    nodes_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep only citations whose file_path and line bounds match retrieved evidence."""
    valid: list[dict[str, Any]] = []
    allowed_ranges = [
        (c["file_path"], int(c["start_line"]), int(c["end_line"]), c["node_id"])
        for c in allowed_chunks
    ]
    for item in raw_citations:
        fp = item.get("file_path")
        sl = int(item.get("start_line") or 0)
        el = int(item.get("end_line") or 0)
        for a_fp, a_sl, a_el, nid in allowed_ranges:
            if fp == a_fp and sl >= a_sl and el <= a_el and sl <= el:
                node = nodes_by_id.get(nid, {})
                valid.append(
                    {
                        "node_id": nid,
                        "symbol_name": item.get("symbol_name") or node.get("qualified_name", fp),
                        "file_path": fp,
                        "start_line": sl,
                        "end_line": el,
                        "excerpt": item.get("excerpt", ""),
                    }
                )
                break
    return valid


def build_llm_request_payload(
    question: str,
    evidence: dict[str, Any],
    llm_model: str,
) -> dict[str, Any]:
    """Build OpenAI-compatible chat completion JSON payload with secret-redacted snippets."""
    context_blocks = []
    for ch in evidence["chunks"]:
        snippet = redact_secrets(ch["content"])[:1500]
        context_blocks.append(
            f"[NODE {ch['node_id']}] {ch['symbol_name']} ({ch['file_path']}:{ch['start_line']}-{ch['end_line']})\n{snippet}"
        )

    system_prompt = (
        "You are CodeGraph AI, a repository intelligence assistant. "
        "Answer ONLY using the provided graph paths and source code snippets. "
        "Distinguish observed facts from static analysis inference. "
        "If the evidence is insufficient to answer, respond with 'Not found in the indexed repository evidence.' "
        "Return strict JSON with keys: 'answer' (string) and 'citations' (array of objects with file_path, start_line, end_line, symbol_name)."
    )
    user_prompt = (
        f"Question: {question}\n\n"
        f"Graph paths:\n" + ("\n".join(evidence["paths"]) or "(none)") + "\n\n"
        "Source snippets:\n" + "\n\n".join(context_blocks)
    )
    return {
        "model": llm_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }


def parse_llm_completion_response(data: dict[str, Any]) -> dict[str, Any] | None:
    """Extract and validate JSON answer object from chat completion response."""
    try:
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
            return parsed
    except (KeyError, IndexError, ValueError, TypeError):
        return None
    return None


def finalize_qa_record(
    repo_id: str,
    graph: dict[str, Any],
    question: str,
    evidence: dict[str, Any],
    llm_res: dict[str, Any] | None,
    llm_base_url: str,
    llm_model: str,
) -> dict[str, Any]:
    """Assemble final grounded Q&A record from LLM output or deterministic fallback."""
    nodes_by_id = {n["id"]: n for n in graph.get("nodes", [])}
    limitations = [
        "Answers are grounded strictly in statically extracted AST/structural symbols and bounded source snippets.",
        "Dynamic dispatch, runtime imports, or unparsed file types may be omitted.",
    ]

    mode = "evidence_synthesizer"
    answer_text = ""
    citations: list[dict[str, Any]] = []

    if llm_res:
        provider = "groq" if "groq.com" in llm_base_url else "llm"
        mode = f"{provider}:{llm_model}"
        answer_text = llm_res["answer"]
        citations = validate_citations(
            llm_res.get("citations") or [],
            evidence["chunks"],
            nodes_by_id,
        )
        if not citations and "not found" not in answer_text.lower():
            _, citations = synthesize_deterministic_answer(question, evidence, graph)

    if not answer_text:
        answer_text, citations = synthesize_deterministic_answer(question, evidence, graph)

    return {
        "id": "msg_" + uuid.uuid4().hex[:12],
        "repository_id": repo_id,
        "question": question,
        "answer": answer_text,
        "citations": citations,
        "retrieved_nodes": [
            {
                "id": n["id"],
                "name": n["name"],
                "qualified_name": n["qualified_name"],
                "kind": n["kind"],
                "file_path": n["file_path"],
                "start_line": n["start_line"],
                "end_line": n["end_line"],
            }
            for n in evidence["nodes"]
        ],
        "graph_paths": evidence["paths"],
        "limitations": limitations,
        "mode": mode,
        "created_at": utc_now_iso(),
    }


def compute_impact_report(
    graph: dict[str, Any],
    node_id: str,
    depth: int = 2,
    limit: int = 80,
) -> dict[str, Any] | None:
    """Compute reverse-dependency blast radius and connected test coverage for a symbol."""
    by_id = {n["id"]: n for n in graph["nodes"]}
    if node_id not in by_id:
        return None

    incoming_deps: dict[str, list[dict[str, Any]]] = {}
    incoming_tests: dict[str, list[dict[str, Any]]] = {}
    for edge in graph["edges"]:
        if edge["kind"] in {"calls", "imports", "inherits", "references"}:
            incoming_deps.setdefault(edge["target"], []).append(edge)
        elif edge["kind"] == "tests":
            incoming_tests.setdefault(edge["target"], []).append(edge)

    queue: deque[tuple[str, int]] = deque([(node_id, 0)])
    visited = {node_id}
    impacted: list[dict[str, Any]] = []
    truncated = False

    while queue:
        current, level = queue.popleft()
        if level >= depth:
            continue
        for edge in incoming_deps.get(current, []):
            parent = edge["source"]
            if parent not in visited and parent in by_id:
                if len(impacted) >= limit:
                    truncated = True
                    break
                visited.add(parent)
                queue.append((parent, level + 1))
                impacted.append({"node": by_id[parent], "depth": level + 1, "via": edge})
        if truncated:
            break

    related_tests: list[dict[str, Any]] = []
    seen_test_ids: set[str] = set()
    for target_id in [node_id, *(item["node"]["id"] for item in impacted)]:
        for edge in incoming_tests.get(target_id, []):
            test_id = edge["source"]
            if test_id in by_id and test_id not in seen_test_ids:
                seen_test_ids.add(test_id)
                related_tests.append({"node": by_id[test_id], "via": edge, "covers_node_id": target_id})

    return {
        "root": by_id[node_id],
        "depth": depth,
        "direct": [x for x in impacted if x["depth"] == 1],
        "transitive": [x for x in impacted if x["depth"] > 1],
        "tests": related_tests,
        "total_impacted": len(impacted),
        "truncated": truncated,
        "limitations": [
            "Static analysis cannot fully resolve dynamic dispatch, reflection, monkey-patching or runtime-generated imports.",
            "Impact candidates are static approximations, not a guarantee of runtime breakage.",
        ],
    }
