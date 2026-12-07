"""Password policy (§6#19): >=12 chars, upper, lower, digit, symbol."""

from uuid import uuid4

import pytest
from backend.interfaces.schemas.auth import RegisterRequest
from pydantic import ValidationError

TENANT_ID = uuid4()


def _register(password: str) -> RegisterRequest:
    return RegisterRequest(tenant_id=str(TENANT_ID), email="ada@example.com", password=password)


def test_strong_password_accepted() -> None:
    request = _register("Str0ng!Passw0rd")
    assert request.password == "Str0ng!Passw0rd"


@pytest.mark.parametrize(
    "password",
    [
        "Ab1!short",  # too short (< 12)
        "lowercase1!x",  # no uppercase
        "UPPERCASE1!X",  # no lowercase
        "NoDigit!abcX",  # no digit
        "NoSymbol1abc",  # no symbol
    ],
)
def test_weak_passwords_rejected(password: str) -> None:
    with pytest.raises(ValidationError):
        _register(password)
