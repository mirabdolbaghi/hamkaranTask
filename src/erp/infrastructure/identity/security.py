from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets

from erp.application.identity.ports import PasswordHasher, TokenManager


class ScryptPasswordHasher(PasswordHasher):
    """Salted scrypt password hashing using only the standard library.

    Encoded format: ``scrypt$n$r$p$base64(salt)$base64(derived_key)``.
    """

    SCHEME = "scrypt"
    MAX_MEM = 64 * 1024 * 1024

    def __init__(
        self,
        n: int = 2**14,
        r: int = 8,
        p: int = 1,
        *,
        salt_bytes: int = 16,
        dklen: int = 32,
    ) -> None:
        self._n = n
        self._r = r
        self._p = p
        self._salt_bytes = salt_bytes
        self._dklen = dklen

    def _derive(
        self, password: str, salt: bytes, *, n: int, r: int, p: int, dklen: int
    ) -> bytes:
        return hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=self.MAX_MEM,
            dklen=dklen,
        )

    def hash(self, password: str) -> str:
        salt = secrets.token_bytes(self._salt_bytes)
        digest = self._derive(
            password, salt, n=self._n, r=self._r, p=self._p, dklen=self._dklen
        )
        return "$".join(
            [
                self.SCHEME,
                str(self._n),
                str(self._r),
                str(self._p),
                base64.b64encode(salt).decode("ascii"),
                base64.b64encode(digest).decode("ascii"),
            ]
        )

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            scheme, raw_n, raw_r, raw_p, raw_salt, raw_digest = password_hash.split("$")
            if scheme != self.SCHEME:
                return False
            salt = base64.b64decode(raw_salt, validate=True)
            expected = base64.b64decode(raw_digest, validate=True)
            actual = self._derive(
                password,
                salt,
                n=int(raw_n),
                r=int(raw_r),
                p=int(raw_p),
                dklen=len(expected),
            )
        except (ValueError, TypeError, binascii.Error, MemoryError):
            return False
        return hmac.compare_digest(actual, expected)


class SecretsTokenManager(TokenManager):
    """Opaque URL-safe bearer tokens; only their SHA-256 digest is stored."""

    def generate(self) -> str:
        return secrets.token_urlsafe(32)

    def digest(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
