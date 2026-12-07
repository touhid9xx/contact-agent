"""Fernet helpers + EncryptedString TypeDecorator (B1 core, exercised in B2)."""

from types import SimpleNamespace

import pytest
from backend.core.encryption import EncryptedString, generate_fernet_key, get_fernet
from sqlalchemy import create_engine
from sqlalchemy.engine import Dialect

DIALECT: Dialect = create_engine("sqlite://").dialect


def test_fernet_roundtrip() -> None:
    fernet = get_fernet(generate_fernet_key())
    ciphertext = fernet.encrypt(b"ada@example.com")
    assert fernet.decrypt(ciphertext) == b"ada@example.com"


def test_encrypted_string_bind_and_result() -> None:
    column = EncryptedString(key=generate_fernet_key())
    bound = column.process_bind_param("ada@example.com", DIALECT)
    assert bound is not None
    assert bound != "ada@example.com"
    assert column.process_result_value(bound, DIALECT) == "ada@example.com"


def test_encrypted_string_none_passthrough() -> None:
    column = EncryptedString(key=generate_fernet_key())
    assert column.process_bind_param(None, DIALECT) is None
    assert column.process_result_value(None, DIALECT) is None


def test_missing_key_refuses_plaintext(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError):
        get_fernet("")
    # No key anywhere: env unset AND Settings fallback yields "" (a developer
    # .env with a real key must not leak into this test).
    monkeypatch.delenv("ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(
        "backend.core.encryption.Settings",
        lambda **_kwargs: SimpleNamespace(encryption_key=""),
    )
    with pytest.raises(ValueError):
        EncryptedString(key="").process_bind_param("secret", DIALECT)
