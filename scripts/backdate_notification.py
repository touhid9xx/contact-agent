"""Dev proof utility (B8): backdate a contract's notifications by 20 days.

Lets the escalation scan (14-day no-response window) fire against a
just-sent notification during the live gate without waiting two weeks.
Usage: python scripts/backdate_notification.py <contract_id>
"""

import sys
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from sqlalchemy.orm import sessionmaker

from backend.composition.container import build_container
from backend.core.config import Settings
from backend.infrastructure.repositories.sqlalchemy_notification import NotificationModel


def main() -> int:
    contract_id = sys.argv[1]
    settings = Settings(
        _env_file=None,
        llm_adapter="fake",
        opencode_api_token=SecretStr(""),
    )
    container = build_container(settings)
    factory = sessionmaker(bind=container.engine, expire_on_commit=False)
    with factory() as session:
        rows = (
            session.query(NotificationModel)
            .filter(NotificationModel.contract_id == contract_id)
            .all()
        )
        for row in rows:
            row.sent_at = datetime.now(UTC) - timedelta(days=20)
        session.commit()
        print(f"BACKDATED rows={len(rows)} contract={contract_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
