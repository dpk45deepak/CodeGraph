import io
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any

from app.services.parsers.base import BINARY_EXTENSIONS, SKIP_DIRS
from app.services.parsers.js_parser import parse_js_ts_file
from app.services.parsers.python_parser import parse_python_detailed
from app.services.security import is_safe_repo_file

PYTHON_EXTS = {".py"}
JS_TS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}


def _resolve_cross_file_edges(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve import, call, inherits, and test edges against indexed repository nodes."""
    by_qname: dict[str, dict[str, Any]] = {}
    by_module_name: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[dict[str, Any]]] = {}

    for node in nodes:
        qname = node.get("qualified_name", "")
        if qname:
            by_qname[qname] = node
            # Support `src.auth.index` matching `src.auth`
            if node["kind"] == "module":
                by_module_name[qname] = node
                if qname.endswith(".index"):
                    by_module_name[qname[:-6]] = node
        by_name.setdefault(node["name"], []).append(node)

    resolved_edges: list[dict[str, Any]] = []
    seen_edge_keys: set[tuple[str, str, str, int]] = set()

    for edge in edges:
        edge = dict(edge)
        if not edge.get("resolved") and edge.get("target_name"):
            tname = edge["target_name"]
            matched: dict[str, Any] | None = None

            if edge["kind"] == "imports":
                matched = by_module_name.get(tname) or by_qname.get(tname)
                if not matched and "." in tname:
                    parent_mod = tname.rsplit(".", 1)[0]
                    matched = by_module_name.get(parent_mod)
            else:
                matched = by_qname.get(tname)
                if not matched:
                    short = tname.split(".")[-1]
                    candidates = by_name.get(short, [])
                    if len(candidates) == 1:
                        matched = candidates[0]
                    elif candidates and "." in tname:
                        prefix = tname.rsplit(".", 1)[0]
                        for cand in candidates:
                            if cand["qualified_name"].startswith(prefix):
                                matched = cand
                                break

            if matched and matched["id"] != edge["source"]:
                edge["target"] = matched["id"]
                edge["resolved"] = True
                edge["confidence"] = round(max(float(edge.get("confidence", 0.6)), 0.8), 2)

        # Keep resolved edges (and unresolved import/inherits edges only when target exists in graph or mark external?)
        # Keep only edges whose source & target are valid nodes in graph OR mark external edges cleanly
        dedup_key = (edge["source"], edge["target"], edge["kind"], int(edge.get("evidence_line") or 0))
        if dedup_key not in seen_edge_keys:
            seen_edge_keys.add(dedup_key)
            resolved_edges.append(edge)

    return resolved_edges


def _parse_source_file(
    rel: str,
    ext: str,
    source: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    diagnostics: list[str],
    language_counts: Counter[str],
) -> bool:
    if ext in PYTHON_EXTS:
        res = parse_python_detailed(rel, source)
        nodes.extend(res.nodes)
        edges.extend(res.edges)
        chunks.extend(res.chunks)
        diagnostics.extend(res.diagnostics)
        language_counts["python"] += 1
        return True
    if ext in JS_TS_EXTS:
        res = parse_js_ts_file(rel, source)
        nodes.extend(res.nodes)
        edges.extend(res.edges)
        chunks.extend(res.chunks)
        diagnostics.extend(res.diagnostics)
        language_counts[res.language] += 1
        return True
    return False


def _finalize_index_result(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    diagnostics: list[str],
    language_counts: Counter[str],
    unsupported_exts: Counter[str],
    files_seen: int,
    files_indexed: int,
    skipped_symlinks: int,
) -> dict[str, Any]:
    if skipped_symlinks:
        diagnostics.append(f"Skipped {skipped_symlinks} symbolic link(s) for safety.")

    if unsupported_exts:
        top_unsupported = ", ".join(f"{ext} ({cnt})" for ext, cnt in unsupported_exts.most_common(6))
        diagnostics.append(
            f"Partial language coverage: skipped unsupported file types [{top_unsupported}]. "
            "CodeGraph currently parses Python, TypeScript, and JavaScript."
        )

    resolved_edges = _resolve_cross_file_edges(nodes, edges)

    node_ids = {n["id"] for n in nodes}
    internal_edges = [e for e in resolved_edges if e["source"] in node_ids and e["target"] in node_ids]
    external_refs_count = len(resolved_edges) - len(internal_edges)

    degree: Counter[str] = Counter()
    for e in internal_edges:
        degree[e["source"]] += 1
        degree[e["target"]] += 1

    by_id = {n["id"]: n for n in nodes}
    hotspots = [
        {
            "node_id": nid,
            "name": by_id[nid]["name"],
            "qualified_name": by_id[nid]["qualified_name"],
            "kind": by_id[nid]["kind"],
            "file_path": by_id[nid]["file_path"],
            "degree": count,
        }
        for nid, count in degree.most_common(8)
        if nid in by_id and by_id[nid]["kind"] != "module" or count >= 2
    ][:6]

    return {
        "nodes": nodes,
        "edges": internal_edges,
        "chunks": chunks,
        "diagnostics": diagnostics,
        "files_seen": files_seen,
        "files_indexed": files_indexed,
        "languages": dict(language_counts),
        "hotspots": hotspots,
        "external_references": external_refs_count,
    }


def index_directory(
    root: Path,
    max_files: int = 1500,
    max_file_bytes: int = 500_000,
    max_total_bytes: int = 50_000_000,
) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []
    diagnostics: list[str] = []
    language_counts: Counter[str] = Counter()
    unsupported_exts: Counter[str] = Counter()

    files_seen = 0
    files_indexed = 0
    total_bytes = 0
    skipped_symlinks = 0

    for file in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in file.parts):
            continue
        if file.is_dir():
            continue
        if file.is_symlink():
            skipped_symlinks += 1
            continue
        if not is_safe_repo_file(root, file):
            continue

        ext = file.suffix.lower()
        if ext in BINARY_EXTENSIONS:
            continue

        files_seen += 1
        if files_seen > max_files:
            diagnostics.append(f"File limit reached ({max_files}); remaining files skipped.")
            break

        try:
            size = file.stat().st_size
        except OSError as exc:
            diagnostics.append(f"Could not stat {file.name}: {exc}")
            continue

        if size > max_file_bytes:
            diagnostics.append(f"Skipped oversized file ({size} bytes): {file.relative_to(root).as_posix()}")
            continue

        if total_bytes + size > max_total_bytes:
            diagnostics.append(f"Repository byte budget reached ({max_total_bytes} bytes); remaining files skipped.")
            break

        rel = file.relative_to(root).as_posix()

        if ext in PYTHON_EXTS or ext in JS_TS_EXTS:
            try:
                source = file.read_text(encoding="utf-8", errors="replace")
                if _parse_source_file(rel, ext, source, nodes, edges, chunks, diagnostics, language_counts):
                    files_indexed += 1
                    total_bytes += size
            except OSError as exc:
                diagnostics.append(f"Could not read {rel}: {exc}")
        else:
            unsupported_exts[ext or "(no ext)"] += 1

    return _finalize_index_result(
        nodes=nodes,
        edges=edges,
        chunks=chunks,
        diagnostics=diagnostics,
        language_counts=language_counts,
        unsupported_exts=unsupported_exts,
        files_seen=files_seen,
        files_indexed=files_indexed,
        skipped_symlinks=skipped_symlinks,
    )


def index_tar_gz_bytes(
    archive_bytes: bytes,
    max_files: int = 1500,
    max_file_bytes: int = 500_000,
    max_total_bytes: int = 50_000_000,
) -> dict[str, Any]:
    """Index a GitHub .tar.gz archive in-memory without filesystem or git CLI."""
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []
    diagnostics: list[str] = []
    language_counts: Counter[str] = Counter()
    unsupported_exts: Counter[str] = Counter()

    files_seen = 0
    files_indexed = 0
    total_bytes = 0
    skipped_symlinks = 0

    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tf:
        members = sorted(tf.getmembers(), key=lambda m: m.name)
        for member in members:
            if member.isdir():
                continue
            if member.issym() or member.islnk():
                skipped_symlinks += 1
                continue
            if not member.isreg():
                continue

            parts = PurePosixPath(member.name.lstrip("./")).parts
            # GitHub archives wrap everything in a single top-level `<owner>-<repo>-<sha>/` directory
            rel_parts = parts[1:] if len(parts) > 1 else parts
            if not rel_parts or any(p in SKIP_DIRS or p in (".", "..") for p in rel_parts):
                continue

            rel = "/".join(rel_parts)
            ext = PurePosixPath(rel).suffix.lower()
            if ext in BINARY_EXTENSIONS:
                continue

            files_seen += 1
            if files_seen > max_files:
                diagnostics.append(f"File limit reached ({max_files}); remaining files skipped.")
                break

            if member.size > max_file_bytes:
                diagnostics.append(f"Skipped oversized file ({member.size} bytes): {rel}")
                continue

            if total_bytes + member.size > max_total_bytes:
                diagnostics.append(f"Repository byte budget reached ({max_total_bytes} bytes); remaining files skipped.")
                break

            if ext in PYTHON_EXTS or ext in JS_TS_EXTS:
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                raw = extracted.read(max_file_bytes + 1)
                if len(raw) > max_file_bytes:
                    diagnostics.append(f"Skipped oversized file ({len(raw)} bytes): {rel}")
                    continue
                source = raw.decode("utf-8", errors="replace")
                if _parse_source_file(rel, ext, source, nodes, edges, chunks, diagnostics, language_counts):
                    files_indexed += 1
                    total_bytes += len(raw)
            else:
                unsupported_exts[ext or "(no ext)"] += 1

    return _finalize_index_result(
        nodes=nodes,
        edges=edges,
        chunks=chunks,
        diagnostics=diagnostics,
        language_counts=language_counts,
        unsupported_exts=unsupported_exts,
        files_seen=files_seen,
        files_indexed=files_indexed,
        skipped_symlinks=skipped_symlinks,
    )
