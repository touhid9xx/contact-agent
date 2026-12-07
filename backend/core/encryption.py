"""Fernet encryption for PII at rest (B3 wires EncryptedString into models).

EncryptedString is a SQLAlchemy TypeDecorator. The Fernet key comes from
Settings.encryption_key and is handed to the decorator when B3 builds its
models; using it without a key raises instead of silently storing plaintext.
"""

import os

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr
from sqlalchemy.engine import Dialect
from sqlalchemy.types import String, TypeDecorator

from backend.core.config import Settings


def generate_fernet_key() -> str:
    return Fernet.generate_key().decode("utf-8")


def get_fernet(key: str) -> Fernet:
    if not key:
        raise ValueError("ENCRYPTION_KEY is not set; refusing to handle PII plaintext")
    return Fernet(key.encode("utf-8"))


class EncryptedString(TypeDecorator[str]):
    """Encrypts string columns (email/phone/address/dob) with Fernet."""

    impl = String
    cache_ok = True

    def __init__(self, key: str = "", length: int = 1024) -> None:
        super().__init__(length=length)
        self._key = key

    def _fernet(self) -> Fernet:
        # Explicit key wins; then process env; then Settings (which also reads
        # the repo .env file — process env alone misses .env-only config, the
        # B5 live-gate bug). LLM fields are forced harmless here because only
        # encryption_key is consulted.
        key = self._key or os.environ.get("ENCRYPTION_KEY", "")
        if not key:
            key = Settings(llm_adapter="fake", opencode_api_token=SecretStr("")).encryption_key
        return get_fernet(key)

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        return self._fernet().encrypt(value.encode("utf-8")).decode("utf-8")

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        try:
            return self._fernet().decrypt(value.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Encrypted value could not be decrypted") from exc
