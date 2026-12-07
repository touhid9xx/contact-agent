"""Auth HTTP integration: SQLite repos + fakeredis blacklist + real crypto.

Covers §11 B2 gate flows end-to-end (register/login/refresh rotation/logout/
RBAC/rate-limit) through the real FastAPI app with dependency_overrides.
"""

from collections.abc import Callable
from uuid import UUID

from backend.infrastructure.repositories.sqlalchemy_user import UserModel
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

TENANT_A = "11111111-1111-1111-1111-111111111111"
TENANT_B = "22222222-2222-2222-2222-222222222222"
EMAIL = "ada@example.com"
PASSWORD = "Str0ng!Passw0rd"


def _register(client: TestClient, *, tenant: str = TENANT_A, email: str = EMAIL) -> Response:
    return client.post(
        "/api/v1/auth/register",
        json={"tenant_id": tenant, "email": email, "password": PASSWORD},
    )


def _login(
    client: TestClient, *, tenant: str = TENANT_A, email: str = EMAIL, password: str = PASSWORD
) -> Response:
    return client.post(
        "/api/v1/auth/login",
        json={"tenant_id": tenant, "email": email, "password": password},
    )


def _tokens(client: TestClient) -> tuple[str, str]:
    response = _login(client)
    assert response.status_code == 200
    body = response.json()
    return str(body["access_token"]), str(body["refresh_token"])


def test_register_returns_201_without_password_material(auth_client: TestClient) -> None:
    response = _register(auth_client)
    assert response.status_code == 201
    body = response.json()
    assert set(body.keys()) == {"id", "tenant_id", "email", "role", "is_active", "created_at"}
    assert body["role"] == "viewer"
    assert body["tenant_id"] == TENANT_A
    assert "password" not in response.text
    assert "pbkdf2" not in response.text
    assert "argon2" not in response.text


def test_register_duplicate_email_same_tenant_409(auth_client: TestClient) -> None:
    assert _register(auth_client).status_code == 201
    duplicate = _register(auth_client)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"


def test_register_same_email_other_tenant_ok(auth_client: TestClient) -> None:
    assert _register(auth_client).status_code == 201
    other = _register(auth_client, tenant=TENANT_B)
    assert other.status_code == 201
    assert other.json()["tenant_id"] == TENANT_B


def test_register_weak_password_422(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/api/v1/auth/register",
        json={"tenant_id": TENANT_A, "email": EMAIL, "password": "weak"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_returns_token_pair(auth_client: TestClient) -> None:
    _register(auth_client)
    response = _login(auth_client)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["access_token"] != body["refresh_token"]


def test_login_bad_password_401(auth_client: TestClient) -> None:
    _register(auth_client)
    response = _login(auth_client, password="Wr0ng!Passw0rd")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_login_unknown_email_401_same_code(auth_client: TestClient) -> None:
    response = _login(auth_client, email="nobody@example.com")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_login_wrong_tenant_401(auth_client: TestClient) -> None:
    _register(auth_client)
    response = _login(auth_client, tenant=TENANT_B)
    assert response.status_code == 401


def test_refresh_rotation_old_token_rejected(auth_client: TestClient) -> None:
    _register(auth_client)
    _, old_refresh = _tokens(auth_client)

    rotated = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]
    assert new_refresh != old_refresh

    replayed = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert replayed.status_code == 401
    assert replayed.json()["error"]["code"] == "UNAUTHORIZED"

    # Rotation chain continues with the new token.
    chained = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert chained.status_code == 200


def test_logout_revokes_refresh_token(auth_client: TestClient) -> None:
    _register(auth_client)
    access, refresh = _tokens(auth_client)

    logout = auth_client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh},
        headers={"Authorization": f"Bearer {access}"},
    )
    assert logout.status_code == 200
    assert logout.json() == {"status": "logged_out"}

    after = auth_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert after.status_code == 401


def test_me_requires_bearer_token(auth_client: TestClient) -> None:
    assert auth_client.get("/api/v1/auth/me").status_code == 401
    _register(auth_client)
    access, _ = _tokens(auth_client)
    me = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL


def test_admin_check_forbidden_for_viewer(auth_client: TestClient) -> None:
    _register(auth_client)
    access, _ = _tokens(auth_client)
    response = auth_client.get(
        "/api/v1/auth/admin-check", headers={"Authorization": f"Bearer {access}"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "POLICY_VIOLATION"


def test_admin_check_allows_admin(
    auth_client: TestClient, session_factory: Callable[[], Session]
) -> None:
    registered = _register(auth_client)
    assert registered.status_code == 201
    user_id = UUID(registered.json()["id"])
    with session_factory() as session:
        model = session.scalar(select(UserModel).where(UserModel.id == user_id))
        assert model is not None
        model.role = "admin"
        session.commit()

    access, _ = _tokens(auth_client)
    # Role in the fresh token still says viewer; get_current_user loads the
    # CURRENT record, so the DB-promoted role governs authorization.
    response = auth_client.get(
        "/api/v1/auth/admin-check", headers={"Authorization": f"Bearer {access}"}
    )
    assert response.status_code == 200
    assert response.json()["role"] == "admin"


def test_login_with_organization_name_resolves_tenant(auth_client: TestClient) -> None:
    # Register under the deterministic tenant for org "testorg", then log in
    # using the NAME instead of its UUID — resolution must land on same tenant.
    registered = auth_client.post(
        "/api/v1/auth/register",
        json={"tenant_id": "testorg", "email": EMAIL, "password": PASSWORD},
    )
    assert registered.status_code == 201
    login = auth_client.post(
        "/api/v1/auth/login",
        json={"tenant_id": "testorg", "email": EMAIL, "password": PASSWORD},
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"


def test_login_rate_limit_after_five_per_minute(auth_client: TestClient) -> None:
    _register(auth_client)
    for _ in range(5):
        assert _login(auth_client, password="Wr0ng!Passw0rd").status_code == 401
    sixth = _login(auth_client, password="Wr0ng!Passw0rd")
    assert sixth.status_code == 429
    assert sixth.json()["error"]["code"] == "RATE_LIMITED"
