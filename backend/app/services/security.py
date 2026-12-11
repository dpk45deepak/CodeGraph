import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

GITHUB_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
GIT_REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-+/=]{16,}"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r'(?i)\b(api_key|apikey|secret_key|client_secret|password|passwd|access_token|auth_token)\s*([:=])\s*["\']([^"\'\n]{8,})["\']'), r'\1\2 "[REDACTED]"'),
]


def validate_github_url(url: str) -> str:
    """Validate and canonicalize a public GitHub HTTPS repository URL."""
    raw = url.strip()
    parsed = urlparse(raw)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Only canonical public GitHub HTTPS repository URLs are supported.")

    match = GITHUB_RE.match(raw)
    if not match:
        raise ValueError("Only canonical public GitHub HTTPS repository URLs are supported.")

    owner, repo = match.group(1), match.group(2)
    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("Invalid repository owner or name.")
    return f"https://github.com/{owner}/{repo}"


def extract_owner_repo(canonical_url: str) -> tuple[str, str]:
    match = GITHUB_RE.match(canonical_url)
    if not match:
        raise ValueError("Invalid canonical GitHub URL.")
    return match.group(1), match.group(2)


def validate_git_ref(ref: str | None) -> str | None:
    """Validate an optional Git branch/tag/ref against injection and traversal."""
    if ref is None:
        return None
    cleaned = ref.strip()
    if not cleaned:
        return None
    if (
        not GIT_REF_RE.fullmatch(cleaned)
        or cleaned.startswith(("-", "/"))
        or cleaned.endswith("/")
        or ".." in cleaned
        or "//" in cleaned
        or "@{" in cleaned
    ):
        raise ValueError("Invalid Git ref.")
    return cleaned


def is_public_ip(ip_str: str) -> bool:
    """Return True if the IP is globally routable (not private, loopback, link-local, etc.)."""
    ip = ipaddress.ip_address(ip_str)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_dns(hostname: str) -> None:
    """Resolve hostname and ensure no resolved IP points to a non-public address."""
    try:
        infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve host '{hostname}': {exc}") from exc

    if not infos:
        raise ValueError(f"No DNS records resolved for '{hostname}'.")

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = sockaddr[0].split("%")[0]
        if not is_public_ip(ip_str):
            raise ValueError(f"Blocked non-public IP address resolved for '{hostname}'.")


def is_safe_repo_file(root: Path, candidate: Path) -> bool:
    """Ensure candidate is a regular non-symlink file strictly inside root."""
    if candidate.is_symlink():
        return False
    try:
        resolved_root = root.resolve(strict=True)
        resolved_candidate = candidate.resolve(strict=True)
        return resolved_candidate.is_file() and resolved_candidate.is_relative_to(resolved_root)
    except OSError:
        return False


def redact_secrets(text: str) -> str:
    """Mask likely credentials, tokens, and private keys before storing or sending to LLMs."""
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result
