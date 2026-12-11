import hashlib
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from app.services.security import redact_secrets

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".next",
    ".nuxt",
    ".turbo",
    "vendor",
    "coverage",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "target",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".pdf",
    ".zip", ".tar", ".gz", ".7z", ".whl", ".so", ".dll", ".dylib", ".exe",
    ".bin", ".pyc", ".pyo", ".class", ".jar", ".woff", ".woff2", ".ttf", ".eot",
    ".mp3", ".mp4", ".wav", ".mov", ".sqlite", ".db", ".lock",
}


def stable_id(kind: str, path: str, qualified_name: str) -> str:
    raw = f"{kind}:{path}:{qualified_name}".encode()
    return hashlib.sha1(raw).hexdigest()[:16]


def is_test_path(path: str) -> bool:
    posix = PurePosixPath(path)
    name = posix.name.lower()
    parts = {p.lower() for p in posix.parts[:-1]}
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
        or "tests" in parts
        or "test" in parts
        or "__tests__" in parts
    )


def extract_lines(lines: list[str], start_line: int, end_line: int, max_chars: int = 3500) -> str:
    start_idx = max(0, start_line - 1)
    end_idx = min(len(lines), max(start_line, end_line))
    snippet = "\n".join(lines[start_idx:end_idx])
    snippet = redact_secrets(snippet)
    if len(snippet) > max_chars:
        snippet = snippet[:max_chars] + "\n# ... [truncated]"
    return snippet


def make_chunk(
    node_id: str,
    file_path: str,
    start_line: int,
    end_line: int,
    content: str,
    symbol_name: str,
) -> dict[str, Any]:
    clean = redact_secrets(content)
    return {
        "id": stable_id("chunk", file_path, f"{node_id}:{start_line}:{end_line}"),
        "node_id": node_id,
        "file_path": file_path,
        "start_line": start_line,
        "end_line": end_line,
        "symbol_name": symbol_name,
        "content": clean,
        "content_hash": hashlib.sha1(clean.encode("utf-8")).hexdigest()[:16],
    }


@dataclass
class ParseResult:
    language: str
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    # Mapping of local alias/symbol name -> candidate qualified module/symbol name for cross-file resolution
    import_bindings: dict[str, str] = field(default_factory=dict)
