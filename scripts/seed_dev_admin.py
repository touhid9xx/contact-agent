"""Seed the dev admin user (idempotent desired-state seed).

Reads the password ONLY from the SEED_ADMIN_PASSWORD environment variable
(never hardcode/commit a credential). The tenant UUID is derived
deterministically from the organization name via uuid5, so every run,
machine, and login form uses the same tenant id for this organization.

Run from the repo root with the venv active:
    $env:SEED_ADMIN_PASSWORD = "<admin password>"
    python scripts/seed_dev_admin.py

Creates the user if missing, otherwise resets password + role to admin,
then self-verifies by logging in through the LoginUser use case.
"""

import asyncio
import os
import sys
from pathlib import Path
from uuid import NAMESPACE_DNS, uuid5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import SecretStr  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from backend.application.use_cases.login_user import LoginUser  # noqa: E402
from backend.application.use_cases.register_user import RegisterUser  # noqa: E402
from backend.composition.container import build_container  # noqa: E402
from backend.core.config import Settings  # noqa: E402
from backend.domain.value_objects import TenantId  # noqa: E402
from backend.infrastructure.repositories.sqlalchemy_user import UserModel  # noqa: E402

ADMIN_EMAIL = "touhidur.essex2026@gmail.com"
ORG_NAME = "noxbd"
TENANT_ID = uuid5(NAMESPACE_DNS, ORG_NAME)


async def _amain() -> int:
    password = os.environ.get("SEED_ADMIN_PASSWORD", "")
    if len(password) < 12:
        print("ERROR: SEED_ADMIN_PASSWORD is required (min 12 chars)", file=sys.stderr)
        return 2

    # llm_adapter="fake" keeps migrations/seeding independent of the LLM token;
    # POSTGRES_* still resolve from the real environment / defaults.
    settings = Settings(
        _env_file=None,
        llm_adapter="fake",
        opencode_api_token=SecretStr(""),
    )
    container = build_container(settings)
    try:
        tenant = TenantId(TENANT_ID)
        register = RegisterUser(
            user_repo=container.user_repo, password_hasher=container.password_hasher
        )
        existing = container.user_repo.get_by_email(tenant, ADMIN_EMAIL)
        if existing is None:
            user = await register.execute(
                tenant_ref=str(TENANT_ID), email=ADMIN_EMAIL, password=password
            )
            action = "created"
        else:
            user = existing
            action = "exists"

        session_factory = sessionmaker(bind=container.engine, expire_on_commit=False)
        with session_factory() as session:
            model = session.get(UserModel, user.id)
            if model is None:
                print("ERROR: seeded user row missing after create", file=sys.stderr)
                return 1
            model.role = "admin"
            model.is_active = True
            model.hashed_password = container.password_hasher.hash(password)
            session.commit()

        login = LoginUser(
            user_repo=container.user_repo,
            password_hasher=container.password_hasher,
            token_issuer=container.token_issuer,
        )
        pair = await login.execute(
            tenant_ref=ORG_NAME, email=ADMIN_EMAIL, password=password
        )
        print(f"SEEDED action={action} email={ADMIN_EMAIL} role=admin org={ORG_NAME}")
        print(f"TENANT_ID={TENANT_ID}")
        print(f"LOGIN_OK access_len={len(pair.access_token)}")
        return 0
    finally:
        await container.dispose()


def main() -> int:
    return asyncio.run(_amain())


if __name__ == "__main__":
    raise SystemExit(main())
