"""Dev proof utility (B10): grant an operator-attested customer consent.

Upload ingest records EMAIL consent only (B7); voice/SMS consent is a
separate opt-in. This script inserts an active consent row for a contract
so TCPA-guarded flows can be exercised live.
Usage: python scripts/grant_consent.py <contract_id> [voice|email|sms]
"""

import sys
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy.orm import sessionmaker

from backend.composition.container import build_container
from backend.core.config import Settings
from backend.domain.entities import CustomerConsent
from backend.domain.value_objects import Channel
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository


def main() -> int:
    contract_id = UUID(sys.argv[1])
    channel = Channel(sys.argv[2]) if len(sys.argv) > 2 else Channel.VOICE
    settings = Settings(
        _env_file=None,
        llm_adapter="fake",
        opencode_api_token=SecretStr(""),
    )
    container = build_container(settings)
    factory = sessionmaker(bind=container.engine, expire_on_commit=False)
    consent = CustomerConsent(
        id=uuid4(),
        contract_id=contract_id,
        channel=channel,
        granted_at=datetime.now(UTC),
        revoked_at=None,
        ip_address="127.0.0.1",
    )
    SqlAlchemyConsentRepository(factory).create(consent)
    print(f"GRANTED channel={channel.value} contract={contract_id} consent={consent.id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
