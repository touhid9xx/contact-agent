"""SQLAlchemy repositories. Importing this package registers every model on
Base.metadata (used by Alembic env + test fixtures via create_all)."""

from backend.infrastructure.repositories import sqlalchemy_audit as sqlalchemy_audit
from backend.infrastructure.repositories import sqlalchemy_consent as sqlalchemy_consent
from backend.infrastructure.repositories import sqlalchemy_contract as sqlalchemy_contract
from backend.infrastructure.repositories import sqlalchemy_decision as sqlalchemy_decision
from backend.infrastructure.repositories import sqlalchemy_escalation as sqlalchemy_escalation
from backend.infrastructure.repositories import sqlalchemy_field as sqlalchemy_field
from backend.infrastructure.repositories import sqlalchemy_notification as sqlalchemy_notification
from backend.infrastructure.repositories import sqlalchemy_response as sqlalchemy_response
from backend.infrastructure.repositories import sqlalchemy_user as sqlalchemy_user
from backend.infrastructure.repositories import sqlalchemy_voice as sqlalchemy_voice
