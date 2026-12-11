import pytest

from app.services.security import (
    is_public_ip,
    redact_secrets,
    validate_git_ref,
    validate_github_url,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://github.com/psf/requests", "https://github.com/psf/requests"),
        ("https://github.com/psf/requests/", "https://github.com/psf/requests"),
        ("https://github.com/psf/requests.git", "https://github.com/psf/requests"),
    ],
)
def test_valid_github_urls(raw: str, expected: str):
    assert validate_github_url(raw) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://github.com/psf/requests",
        "https://example.com/psf/requests",
        "https://user:pass@github.com/psf/requests",
        "https://github.com:8443/psf/requests",
        "https://github.com/psf/requests?foo=bar",
        "https://github.com/psf/../secret",
        "file:///etc/passwd",
    ],
)
def test_rejects_unsafe_github_urls(bad_url: str):
    with pytest.raises(ValueError):
        validate_github_url(bad_url)


@pytest.mark.parametrize(
    "bad_ref",
    [
        "--upload-pack=evil",
        "main..dev",
        "main;rm -rf /",
        "refs@{0}",
        "/leading-slash",
        "trailing-slash/",
    ],
)
def test_rejects_unsafe_git_refs(bad_ref: str):
    with pytest.raises(ValueError):
        validate_git_ref(bad_ref)


def test_is_public_ip_blocks_private_and_loopback():
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("10.0.0.1")
    assert not is_public_ip("192.168.1.10")
    assert not is_public_ip("169.254.169.254")
    assert not is_public_ip("::1")
    assert is_public_ip("140.82.121.4")


def test_redact_secrets_masks_tokens_and_keys():
    raw = (
        'token = "ghp_1234567890abcdefghijklmnop"\n'
        'aws = "AKIAIOSFODNN7EXAMPLE"\n'
        'api_key = "super_secret_value_12345"\n'
        "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"
    )
    redacted = redact_secrets(raw)
    assert "ghp_" not in redacted
    assert "AKIAIOSFODNN7EXAMPLE" not in redacted
    assert "super_secret_value_12345" not in redacted
    assert "RSA PRIVATE KEY" not in redacted
