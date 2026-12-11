import ast
from pathlib import PurePosixPath
from typing import Any

from app.services.parsers.base import (
    ParseResult,
    extract_lines,
    is_test_path,
    make_chunk,
    stable_id,
)


def _resolve_relative_module(file_path: str, module: str | None, level: int) -> str:
    """Resolve a Python relative import against the current file's POSIX path."""
    parts = list(PurePosixPath(file_path).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    else:
        parts = parts[:-1]

    up = max(0, level - 1)
    if up > 0:
        parts = parts[:-up] if up <= len(parts) else []

    if module:
        return ".".join([*parts, *module.split(".")]) if parts else module
    return ".".join(parts)


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    try:
        args = ast.unparse(node.args)
        ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        return f"{prefix}{node.name}({args}){ret}"
    except (AttributeError, TypeError, ValueError):
        return f"{node.name}(...)"


def _expr_name(expr: ast.AST) -> str | None:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        parent = _expr_name(expr.value)
        return f"{parent}.{expr.attr}" if parent else expr.attr
    return None


def parse_python_detailed(path: str, source: str) -> ParseResult:
    lines = source.splitlines()
    total_lines = max(1, len(lines))
    posix = PurePosixPath(path)
    parts = list(posix.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        module_name = ".".join(parts[:-1]) or posix.parent.name or "__init__"
    else:
        module_name = ".".join(parts)

    module_id = stable_id("module", path, module_name)
    is_test_file = is_test_path(path)
    module_node: dict[str, Any] = {
        "id": module_id,
        "kind": "module",
        "name": posix.stem,
        "qualified_name": module_name,
        "file_path": path,
        "start_line": 1,
        "end_line": total_lines,
        "language": "python",
        "signature": f"module {module_name}",
        "docstring": None,
    }

    result = ParseResult(language="python", nodes=[module_node])

    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        result.diagnostics.append(f"{path}:{exc.lineno or 1}: SyntaxError: {exc.msg}")
        result.chunks.append(
            make_chunk(module_id, path, 1, min(total_lines, 60), extract_lines(lines, 1, min(total_lines, 60)), module_name)
        )
        return result

    module_node["docstring"] = ast.get_docstring(tree)
    result.chunks.append(
        make_chunk(
            module_id,
            path,
            1,
            min(total_lines, 80),
            extract_lines(lines, 1, min(total_lines, 80)),
            module_name,
        )
    )

    # Track symbol ownership and class methods cleanly via recursive traversal
    class_methods: dict[str, dict[str, dict[str, Any]]] = {}
    symbol_by_name: dict[str, list[dict[str, Any]]] = {}
    symbol_nodes: list[tuple[ast.AST, dict[str, Any], str | None]] = []

    def visit_block(stmts: list[ast.stmt], parent_id: str, parent_qname: str, enclosing_class_id: str | None) -> None:
        for stmt in stmts:
            if isinstance(stmt, ast.ClassDef):
                qname = f"{parent_qname}.{stmt.name}"
                end_line = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                node_id = stable_id("class", path, qname)
                bases = [b for base in stmt.bases if (b := _expr_name(base))]
                node = {
                    "id": node_id,
                    "kind": "class",
                    "name": stmt.name,
                    "qualified_name": qname,
                    "file_path": path,
                    "start_line": stmt.lineno,
                    "end_line": end_line,
                    "language": "python",
                    "signature": f"class {stmt.name}({', '.join(bases)})" if bases else f"class {stmt.name}",
                    "docstring": ast.get_docstring(stmt),
                }
                result.nodes.append(node)
                symbol_by_name.setdefault(stmt.name, []).append(node)
                symbol_nodes.append((stmt, node, enclosing_class_id))
                class_methods[node_id] = {}
                result.edges.append(
                    {
                        "id": stable_id("contains", path, f"{parent_id}:{node_id}"),
                        "source": parent_id,
                        "target": node_id,
                        "kind": "contains",
                        "evidence_file": path,
                        "evidence_line": stmt.lineno,
                        "confidence": 1.0,
                        "resolved": True,
                    }
                )
                result.chunks.append(
                    make_chunk(node_id, path, stmt.lineno, end_line, extract_lines(lines, stmt.lineno, end_line), qname)
                )
                for base_name in bases:
                    base_target_id = stable_id("class", path, base_name)
                    result.edges.append(
                        {
                            "id": stable_id("inherits", path, f"{node_id}:{base_name}:{stmt.lineno}"),
                            "source": node_id,
                            "target": base_target_id,
                            "kind": "inherits",
                            "evidence_file": path,
                            "evidence_line": stmt.lineno,
                            "confidence": 0.75,
                            "resolved": False,
                            "target_name": base_name,
                        }
                    )
                visit_block(stmt.body, node_id, qname, node_id)

            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qname = f"{parent_qname}.{stmt.name}"
                end_line = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                if is_test_file and stmt.name.startswith("test_"):
                    kind = "test"
                elif enclosing_class_id is not None and parent_id == enclosing_class_id:
                    kind = "method"
                else:
                    kind = "function"
                node_id = stable_id(kind, path, qname)
                node = {
                    "id": node_id,
                    "kind": kind,
                    "name": stmt.name,
                    "qualified_name": qname,
                    "file_path": path,
                    "start_line": stmt.lineno,
                    "end_line": end_line,
                    "language": "python",
                    "signature": _format_signature(stmt),
                    "docstring": ast.get_docstring(stmt),
                }
                result.nodes.append(node)
                symbol_by_name.setdefault(stmt.name, []).append(node)
                symbol_nodes.append((stmt, node, enclosing_class_id))
                if enclosing_class_id is not None and parent_id == enclosing_class_id:
                    class_methods.setdefault(enclosing_class_id, {})[stmt.name] = node
                result.edges.append(
                    {
                        "id": stable_id("contains", path, f"{parent_id}:{node_id}"),
                        "source": parent_id,
                        "target": node_id,
                        "kind": "contains",
                        "evidence_file": path,
                        "evidence_line": stmt.lineno,
                        "confidence": 1.0,
                        "resolved": True,
                    }
                )
                result.chunks.append(
                    make_chunk(node_id, path, stmt.lineno, end_line, extract_lines(lines, stmt.lineno, end_line), qname)
                )
                visit_block(stmt.body, node_id, qname, enclosing_class_id)

    visit_block(tree.body, module_id, module_name, None)

    # Collect imports across the AST
    for item in ast.walk(tree):
        if isinstance(item, ast.Import):
            for alias in item.names:
                local_name = alias.asname or alias.name.split(".")[0]
                result.import_bindings[local_name] = alias.name
                target_id = stable_id("module", alias.name.replace(".", "/") + ".py", alias.name)
                result.edges.append(
                    {
                        "id": stable_id("imports", path, f"{module_id}:{alias.name}:{item.lineno}"),
                        "source": module_id,
                        "target": target_id,
                        "kind": "imports",
                        "evidence_file": path,
                        "evidence_line": item.lineno,
                        "confidence": 0.65,
                        "resolved": False,
                        "target_name": alias.name,
                    }
                )
        elif isinstance(item, ast.ImportFrom):
            if item.level > 0:
                base_mod = _resolve_relative_module(path, item.module, item.level)
            else:
                base_mod = item.module or ""

            for alias in item.names:
                if alias.name == "*":
                    if base_mod:
                        target_id = stable_id("module", base_mod.replace(".", "/") + ".py", base_mod)
                        result.edges.append(
                            {
                                "id": stable_id("imports", path, f"{module_id}:{base_mod}.*:{item.lineno}"),
                                "source": module_id,
                                "target": target_id,
                                "kind": "imports",
                                "evidence_file": path,
                                "evidence_line": item.lineno,
                                "confidence": 0.55,
                                "resolved": False,
                                "target_name": base_mod,
                            }
                        )
                    continue

                full_target = f"{base_mod}.{alias.name}" if base_mod else alias.name
                local_name = alias.asname or alias.name
                result.import_bindings[local_name] = full_target
                target_id = stable_id("module", full_target.replace(".", "/") + ".py", full_target)
                result.edges.append(
                    {
                        "id": stable_id("imports", path, f"{module_id}:{full_target}:{item.lineno}"),
                        "source": module_id,
                        "target": target_id,
                        "kind": "imports",
                        "evidence_file": path,
                        "evidence_line": item.lineno,
                        "confidence": 0.65,
                        "resolved": False,
                        "target_name": full_target,
                    }
                )

    # Extract calls & test edges scoped to each function/method/test node
    seen_calls: set[tuple[str, str, int]] = set()
    for ast_node, caller_node, enclosing_class_id in symbol_nodes:
        if caller_node["kind"] not in {"function", "method", "test"}:
            continue

        for sub in ast.walk(ast_node):
            if not isinstance(sub, ast.Call):
                continue
            call_line = getattr(sub, "lineno", caller_node["start_line"])
            # Ensure call belongs to this function (not a nested function unless no inner matches)
            expr_str = _expr_name(sub.func)
            if not expr_str:
                continue

            parts_call = expr_str.split(".")
            target_node: dict[str, Any] | None = None
            target_name_unresolved: str | None = None
            confidence = 0.7

            if len(parts_call) == 2 and parts_call[0] == "self" and enclosing_class_id:
                target_node = class_methods.get(enclosing_class_id, {}).get(parts_call[1])
                confidence = 0.9
            elif len(parts_call) == 1:
                candidates = [c for c in symbol_by_name.get(parts_call[0], []) if c["id"] != caller_node["id"]]
                if candidates:
                    target_node = candidates[0]
                    confidence = 0.8
                elif parts_call[0] in result.import_bindings:
                    target_name_unresolved = result.import_bindings[parts_call[0]]
                    confidence = 0.7
            else:
                root_name = parts_call[0]
                if root_name in result.import_bindings:
                    target_name_unresolved = f"{result.import_bindings[root_name]}.{'.'.join(parts_call[1:])}"
                    confidence = 0.7
                else:
                    attr = parts_call[-1]
                    candidates = [c for c in symbol_by_name.get(attr, []) if c["id"] != caller_node["id"]]
                    if len(candidates) == 1:
                        target_node = candidates[0]
                        confidence = 0.55

            if target_node is not None:
                key = (caller_node["id"], target_node["id"], call_line)
                if key in seen_calls:
                    continue
                seen_calls.add(key)
                edge_kind = "tests" if caller_node["kind"] == "test" and target_node["kind"] != "test" else "calls"
                result.edges.append(
                    {
                        "id": stable_id(edge_kind, path, f"{caller_node['id']}:{target_node['id']}:{call_line}"),
                        "source": caller_node["id"],
                        "target": target_node["id"],
                        "kind": edge_kind,
                        "evidence_file": path,
                        "evidence_line": call_line,
                        "confidence": confidence,
                        "resolved": True,
                    }
                )
            elif target_name_unresolved:
                key = (caller_node["id"], target_name_unresolved, call_line)
                if key in seen_calls:
                    continue
                seen_calls.add(key)
                edge_kind = "tests" if caller_node["kind"] == "test" else "calls"
                result.edges.append(
                    {
                        "id": stable_id(edge_kind, path, f"{caller_node['id']}:{target_name_unresolved}:{call_line}"),
                        "source": caller_node["id"],
                        "target": stable_id("symbol", path, target_name_unresolved),
                        "kind": edge_kind,
                        "evidence_file": path,
                        "evidence_line": call_line,
                        "confidence": confidence,
                        "resolved": False,
                        "target_name": target_name_unresolved,
                    }
                )

    return result


def parse_python_file(path: str, source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Backward-compatible wrapper returning (nodes, edges, diagnostics)."""
    res = parse_python_detailed(path, source)
    return res.nodes, res.edges, res.diagnostics
