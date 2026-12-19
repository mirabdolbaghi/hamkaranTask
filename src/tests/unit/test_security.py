from __future__ import annotations

import hashlib
import re

import pytest

from erp.infrastructure.identity.security import (
    ScryptPasswordHasher,
    SecretsTokenManager,
)

SEEDED_USER1_HASH = (
    "scrypt$16384$8$1$4BBT1duvG6ju5gdqpXuL/A==$"
    "V8ZCdQaRDV6mSx1IvvCjvzrGljIBx/mEiaMjjnJaVIY="
)


@pytest.fixture
def hasher() -> ScryptPasswordHasher:
    # Lower cost keeps unit tests fast; parameters are encoded in the hash.
    return ScryptPasswordHasher(n=2**10, r=8, p=1)


def test_hash_and_verify_roundtrip(hasher: ScryptPasswordHasher) -> None:
    encoded = hasher.hash("correct horse battery staple")

    parts = encoded.split("$")
    assert len(parts) == 6
    assert parts[:4] == ["scrypt", "1024", "8", "1"]
    assert hasher.verify("correct horse battery staple", encoded)
    assert not hasher.verify("wrong password", encoded)
    assert not hasher.verify("", encoded)


def test_hashes_use_unique_salts(hasher: ScryptPasswordHasher) -> None:
    first = hasher.hash("same-password")
    second = hasher.hash("same-password")

    assert first != second
    assert first.split("$")[4] != second.split("$")[4]
    assert hasher.verify("same-password", first)
    assert hasher.verify("same-password", second)


@pytest.mark.parametrize(
    "malformed",
    [
        "",
        "not-a-hash",
        "scrypt$16384$8$1$not-base64$also-bad",
        "argon2id$16384$8$1$c2FsdA==$ZGlnZXN0",
        "scrypt$not-a-number$8$1$c2FsdA==$ZGlnZXN0",
        "scrypt$1024$8$1$c2FsdA==",
    ],
)
def test_malformed_hashes_are_rejected_without_raising(
    hasher: ScryptPasswordHasher,
    malformed: str,
) -> None:
    assert hasher.verify("anything", malformed) is False


def test_seeded_demo_hash_verifies() -> None:
    hasher = ScryptPasswordHasher()

    assert hasher.verify("demo1-erp", SEEDED_USER1_HASH)
    assert not hasher.verify("demo1-erp-wrong", SEEDED_USER1_HASH)


def test_tokens_are_unique_and_long() -> None:
    manager = SecretsTokenManager()
    tokens = {manager.generate() for _ in range(50)}

    assert len(tokens) == 50
    assert all(len(token) >= 40 for token in tokens)


def test_digest_is_sha256_hex_and_not_the_token() -> None:
    manager = SecretsTokenManager()
    token = manager.generate()

    digest = manager.digest(token)

    assert digest == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest != token
    assert manager.digest(token) == digest
