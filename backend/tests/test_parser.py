from pathlib import Path

from app.services.parsers import (
    index_directory,
    parse_js_ts_file,
    parse_python_detailed,
    parse_python_file,
)


def test_extracts_function_and_class():
    nodes, edges, diagnostics = parse_python_file(
        "sample.py",
        'class Base:\n    pass\n\nclass Greeter(Base):\n    """Says hello."""\n    def helper(self):\n        return "hi"\n    def hello(self):\n        return self.helper()\n',
    )
    assert not diagnostics
    assert any(n["name"] == "Greeter" and n["kind"] == "class" and n["docstring"] == "Says hello." for n in nodes)
    assert any(n["name"] == "hello" and n["kind"] == "method" for n in nodes)
    assert any(e["kind"] == "contains" for e in edges)
    assert any(e["kind"] == "inherits" for e in edges)
    assert any(e["kind"] == "calls" and e["resolved"] is True for e in edges)


def test_syntax_error_is_diagnostic():
    _, _, diagnostics = parse_python_file("broken.py", "def x(:\n pass")
    assert diagnostics and "broken.py" in diagnostics[0]


def test_python_detailed_extracts_tests_and_redacts_secrets():
    source = (
        'API_TOKEN = "ghp_1234567890abcdefghij1234567890"\n'
        "def authenticate(user):\n    return True\n\n"
        "def test_authenticate():\n    assert authenticate('alice')\n"
    )
    res = parse_python_detailed("tests/test_auth.py", source)
    test_nodes = [n for n in res.nodes if n["kind"] == "test"]
    assert len(test_nodes) == 1
    assert test_nodes[0]["name"] == "test_authenticate"
    assert any(e["kind"] == "tests" and e["resolved"] is True for e in res.edges)
    assert all("ghp_1234567890" not in ch["content"] for ch in res.chunks)


def test_js_ts_parser_extracts_symbols_and_imports():
    ts_code = (
        "import { UserRepo } from './user_repo';\n\n"
        "export class AuthService extends BaseService {\n  constructor() {}\n}\n\n"
        "export async function login(email: string) {\n  return formatUser(email);\n}\n\n"
        "const formatUser = (email: string) => email.trim();\n"
    )
    res = parse_js_ts_file("src/auth.ts", ts_code)
    assert res.language == "typescript"
    names = {n["name"]: n["kind"] for n in res.nodes}
    assert names["AuthService"] == "class"
    assert names["login"] == "function"
    assert names["formatUser"] == "function"
    assert any(e["kind"] == "imports" for e in res.edges)
    assert any(e["kind"] == "inherits" for e in res.edges)
    assert any(e["kind"] == "calls" and e["resolved"] is True for e in res.edges)


def test_cross_file_resolution_and_diagnostics(tmp_path: Path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "app" / "users.py").write_text(
        "class UserStore:\n    pass\n\ndef get_user(uid: str) -> str:\n    return uid\n",
        encoding="utf-8",
    )
    (tmp_path / "app" / "auth.py").write_text(
        "from app.users import get_user, UserStore\n\n"
        "class CustomStore(UserStore):\n    pass\n\n"
        "def login(uid: str) -> str:\n    return get_user(uid)\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_auth.py").write_text(
        "from app.auth import login\n\ndef test_login():\n    assert login('u1') == 'u1'\n",
        encoding="utf-8",
    )
    (tmp_path / "notes.rs").write_text("fn main() {}", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "ignored.js").write_text("function x() {}", encoding="utf-8")

    result = index_directory(tmp_path)
    assert result["files_indexed"] == 4
    assert result["languages"]["python"] == 4
    assert any("Partial language coverage" in d and ".rs" in d for d in result["diagnostics"])
    assert not any("ignored" in n["file_path"] for n in result["nodes"])

    by_name = {n["name"]: n for n in result["nodes"]}
    # Cross-file call login -> get_user
    assert any(
        e["kind"] == "calls" and e["source"] == by_name["login"]["id"] and e["target"] == by_name["get_user"]["id"]
        for e in result["edges"]
    )
    # Cross-file inheritance CustomStore -> UserStore
    assert any(
        e["kind"] == "inherits"
        and e["source"] == by_name["CustomStore"]["id"]
        and e["target"] == by_name["UserStore"]["id"]
        for e in result["edges"]
    )
    # Cross-file test edge test_login -> login
    assert any(
        e["kind"] == "tests" and e["source"] == by_name["test_login"]["id"] and e["target"] == by_name["login"]["id"]
        for e in result["edges"]
    )
