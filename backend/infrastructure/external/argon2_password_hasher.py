"""Argon2id hasher adapter over core.security (passlib)."""

from backend.core.security import hash_password, verify_password


class Argon2PasswordHasher:
    def hash(self, password: str) -> str:
        return hash_password(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return verify_password(password, password_hash)
        except Exception:
            # Malformed/foreign hash formats must read as "no match", never crash login.
            return False
