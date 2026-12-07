"""SQLAlchemy user repository (sync engine; see agent.md §8 B2 note).

Postgres via psycopg in Docker, SQLite in tests — same models, portable types.
Email uniqueness is per-tenant (uq_user_tenant_email).
"""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.types import Uuid

from backend.domain.entities import User
from backend.domain.exceptions import ConflictError
from backend.domain.value_objects import Role, TenantId
from backend.infrastructure.repositories.base import Base, as_utc


class UserModel(Base):
    __tablename__ = "user"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


def _to_entity(model: UserModel) -> User:
    return User(
        id=model.id,
        tenant_id=TenantId(model.tenant_id),
        email=model.email,
        hashed_password=model.hashed_password,
        role=Role(model.role),
        is_active=model.is_active,
        created_at=as_utc(model.created_at) or model.created_at,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def create(self, user: User) -> User:
        model = UserModel(
            id=user.id,
            tenant_id=user.tenant_id.value,
            email=user.email,
            hashed_password=user.hashed_password,
            role=user.role.value,
            is_active=user.is_active,
            created_at=user.created_at,
        )
        try:
            with self._session_factory() as session:
                session.add(model)
                session.commit()
        except IntegrityError as exc:
            raise ConflictError("email already registered for this tenant") from exc
        return user

    def get_by_email(self, tenant_id: TenantId, email: str) -> User | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(UserModel).where(
                    UserModel.tenant_id == tenant_id.value,
                    func.lower(UserModel.email) == email.lower(),
                )
            )
        return _to_entity(model) if model is not None else None

    def get_by_id(self, tenant_id: TenantId, user_id: UUID) -> User | None:
        with self._session_factory() as session:
            model = session.scalar(
                select(UserModel).where(
                    UserModel.tenant_id == tenant_id.value,
                    UserModel.id == user_id,
                )
            )
        return _to_entity(model) if model is not None else None
