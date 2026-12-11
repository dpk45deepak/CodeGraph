import re
from pathlib import PurePosixPath
from typing import Any

from app.services.parsers.base import (
    ParseResult,
    extract_lines,
    is_test_path,
    make_chunk,
    stable_id,
)

_IMPORT_FROM_RE = re.compile(
    r"""^\s*import\s+(?:type\s+)?(?:(?P<spec>[^;'"]+?)\s+from\s+)?['"](?P<mod>[^'"]+)['"]""",
    re.MULTILINE,
)
_REQUIRE_RE = re.compile(r"""(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*require\(\s*['"](?P<mod>[^'"]+)['"]\s*\)""")
_CLASS_RE = re.compile(
    r"""^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+(?P<name>[A-Za-z_$][\w$]*)(?:\s+extends\s+(?P<base>[A-Za-z_$][\w$.]*))?""",
    re.MULTILINE,
)
_FUNC_RE = re.compile(
    r"""^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\((?P<params>[^)]*)\)""",
    re.MULTILINE,
)
_ARROW_FUNC_RE = re.compile(
    r"""^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::\s*[^=]+)?=\s*(?:async\s+)?(?:\((?P<params>[^)]*)\)|[A-Za-z_$][\w$]*)\s*(?::\s*[^=>]+)?=>""",
    re.MULTILINE,
)
_TEST_BLOCK_RE = re.compile(
    r"""^\s*(?:describe|it|test)\s*\(\s*['"](?P<title>[^'"]{1,80})['"]""",
    re.MULTILINE,
)
_CALL_RE = re.compile(r"""\b([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)?)\s*\(""")

_JS_KEYWORDS = {
    "if", "for", "while", "switch", "catch", "function", "return", "typeof",
    "await", "new", "throw", "import", "super", "this", "describe", "it", "test",
}


def _line_number_at(source: str, offset: int) -> int:
    return source.count("\n", 0, offset) + 1


def _estimate_block_end(lines: list[str], start_line: int) -> int:
    depth = 0
    seen_open = False
    limit = min(len(lines), start_line + 200)
    for idx in range(start_line - 1, limit):
        line = lines[idx]
        for ch in line:
            if ch == "{":
                depth += 1
                seen_open = True
            elif ch == "}":
                depth -= 1
                if seen_open and depth <= 0:
                    return idx + 1
    return min(len(lines), start_line + 25)


def _resolve_relative_js_module(file_path: str, spec: str) -> str:
    if not spec.startswith("."):
        return spec
    base_dir = PurePosixPath(file_path).parent
    joined = (base_dir / spec).as_posix()
    parts: list[str] = []
    for part in joined.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    clean = "/".join(parts)
    clean = re.sub(r"\.(ts|tsx|js|jsx|mjs|cjs)$", "", clean)
    return clean.replace("/", ".")


def parse_js_ts_file(path: str, source: str) -> ParseResult:
    """Structural regex-based parser for JavaScript and TypeScript modules."""
    lines = source.splitlines()
    total_lines = max(1, len(lines))
    posix = PurePosixPath(path)
    ext = posix.suffix.lower()
    language = "typescript" if ext in {".ts", ".tsx"} else "javascript"
    module_name = ".".join(posix.with_suffix("").parts)
    module_id = stable_id("module", path, module_name)
    is_test_file = is_test_path(path)

    module_node: dict[str, Any] = {
        "id": module_id,
        "kind": "module",
        "name": posix.name,
        "qualified_name": module_name,
        "file_path": path,
        "start_line": 1,
        "end_line": total_lines,
        "language": language,
        "signature": f"module {path}",
        "docstring": None,
    }
    result = ParseResult(language=language, nodes=[module_node])
    result.chunks.append(
        make_chunk(module_id, path, 1, min(total_lines, 80), extract_lines(lines, 1, min(total_lines, 80)), module_name)
    )

    symbol_by_name: dict[str, dict[str, Any]] = {}
    extracted_symbols: list[dict[str, Any]] = []

    def add_symbol(kind: str, name: str, start_line: int, signature: str) -> None:
        end_line = _estimate_block_end(lines, start_line)
        qname = f"{module_name}.{name}"
        node_id = stable_id(kind, path, f"{qname}:{start_line}")
        node = {
            "id": node_id,
            "kind": kind,
            "name": name,
            "qualified_name": qname,
            "file_path": path,
            "start_line": start_line,
            "end_line": end_line,
            "language": language,
            "signature": signature,
            "docstring": None,
        }
        result.nodes.append(node)
        symbol_by_name[name] = node
        extracted_symbols.append(node)
        result.edges.append(
            {
                "id": stable_id("contains", path, f"{module_id}:{node_id}"),
                "source": module_id,
                "target": node_id,
                "kind": "contains",
                "evidence_file": path,
                "evidence_line": start_line,
                "confidence": 1.0,
                "resolved": True,
            }
        )
        result.chunks.append(
            make_chunk(node_id, path, start_line, end_line, extract_lines(lines, start_line, end_line), qname)
        )

    for match in _CLASS_RE.finditer(source):
        start_line = _line_number_at(source, match.start())
        name = match.group("name")
        base = match.group("base")
        sig = f"class {name} extends {base}" if base else f"class {name}"
        add_symbol("class", name, start_line, sig)
        if base:
            class_id = symbol_by_name[name]["id"]
            result.edges.append(
                {
                    "id": stable_id("inherits", path, f"{class_id}:{base}:{start_line}"),
                    "source": class_id,
                    "target": stable_id("class", path, base),
                    "kind": "inherits",
                    "evidence_file": path,
                    "evidence_line": start_line,
                    "confidence": 0.7,
                    "resolved": False,
                    "target_name": base,
                }
            )

    for match in _FUNC_RE.finditer(source):
        start_line = _line_number_at(source, match.start())
        name = match.group("name")
        params = (match.group("params") or "").strip()
        kind = "test" if is_test_file and name.startswith("test") else "function"
        add_symbol(kind, name, start_line, f"function {name}({params})")

    for match in _ARROW_FUNC_RE.finditer(source):
        start_line = _line_number_at(source, match.start())
        name = match.group("name")
        if name in symbol_by_name:
            continue
        params = (match.group("params") or "").strip()
        kind = "test" if is_test_file and name.startswith("test") else "function"
        add_symbol(kind, name, start_line, f"const {name} = ({params}) =>")

    if is_test_file:
        for match in _TEST_BLOCK_RE.finditer(source):
            start_line = _line_number_at(source, match.start())
            title = match.group("title").strip()
            safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", title).strip("_") or f"test_{start_line}"
            add_symbol("test", title, start_line, f"test({title!r})")
            symbol_by_name[safe_name] = extracted_symbols[-1]

    # Imports
    for match in _IMPORT_FROM_RE.finditer(source):
        line_no = _line_number_at(source, match.start())
        mod_spec = match.group("mod")
        resolved_mod = _resolve_relative_js_module(path, mod_spec)
        spec_text = match.group("spec") or ""
        # Parse default and named imports: `Foo, { bar as b, baz }`
        cleaned = re.sub(r"[{}*]", " ", spec_text)
        for token in cleaned.split(","):
            token = token.strip()
            if not token:
                continue
            if " as " in token:
                orig, alias = [t.strip() for t in token.split(" as ", 1)]
            else:
                orig = alias = token.split()[-1]
            if alias:
                result.import_bindings[alias] = f"{resolved_mod}.{orig}" if mod_spec.startswith(".") else f"{mod_spec}.{orig}"
        result.edges.append(
            {
                "id": stable_id("imports", path, f"{module_id}:{resolved_mod}:{line_no}"),
                "source": module_id,
                "target": stable_id("module", mod_spec, resolved_mod),
                "kind": "imports",
                "evidence_file": path,
                "evidence_line": line_no,
                "confidence": 0.65,
                "resolved": False,
                "target_name": resolved_mod,
            }
        )

    for match in _REQUIRE_RE.finditer(source):
        line_no = _line_number_at(source, match.start())
        mod_spec = match.group("mod")
        resolved_mod = _resolve_relative_js_module(path, mod_spec)
        result.import_bindings[match.group("name")] = resolved_mod
        result.edges.append(
            {
                "id": stable_id("imports", path, f"{module_id}:{resolved_mod}:{line_no}"),
                "source": module_id,
                "target": stable_id("module", mod_spec, resolved_mod),
                "kind": "imports",
                "evidence_file": path,
                "evidence_line": line_no,
                "confidence": 0.65,
                "resolved": False,
                "target_name": resolved_mod,
            }
        )

    # Call edges inside extracted functions/tests
    seen_calls: set[tuple[str, str, int]] = set()
    for sym in extracted_symbols:
        if sym["kind"] not in {"function", "method", "test"}:
            continue
        body_text = "\n".join(lines[sym["start_line"] - 1 : sym["end_line"]])
        for c_match in _CALL_RE.finditer(body_text):
            callee = c_match.group(1)
            base_name = callee.split(".")[0]
            if base_name in _JS_KEYWORDS:
                continue
            call_line = sym["start_line"] + body_text.count("\n", 0, c_match.start())
            if call_line == sym["start_line"] and base_name == sym["name"]:
                continue
            target = symbol_by_name.get(callee) or symbol_by_name.get(base_name)
            if target and target["id"] != sym["id"]:
                key = (sym["id"], target["id"], call_line)
                if key in seen_calls:
                    continue
                seen_calls.add(key)
                kind = "tests" if sym["kind"] == "test" and target["kind"] != "test" else "calls"
                result.edges.append(
                    {
                        "id": stable_id(kind, path, f"{sym['id']}:{target['id']}:{call_line}"),
                        "source": sym["id"],
                        "target": target["id"],
                        "kind": kind,
                        "evidence_file": path,
                        "evidence_line": call_line,
                        "confidence": 0.65,
                        "resolved": True,
                    }
                )
            elif base_name in result.import_bindings:
                target_name = result.import_bindings[base_name]
                key = (sym["id"], target_name, call_line)
                if key in seen_calls:
                    continue
                seen_calls.add(key)
                kind = "tests" if sym["kind"] == "test" else "calls"
                result.edges.append(
                    {
                        "id": stable_id(kind, path, f"{sym['id']}:{target_name}:{call_line}"),
                        "source": sym["id"],
                        "target": stable_id("symbol", path, target_name),
                        "kind": kind,
                        "evidence_file": path,
                        "evidence_line": call_line,
                        "confidence": 0.55,
                        "resolved": False,
                        "target_name": target_name,
                    }
                )

    return result
