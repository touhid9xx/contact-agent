"""Repository integration tests on in-memory SQLite (+ fakeredis cache).

Covers create/get/list/update roundtrips, per-tenant uniqueness, encrypted
PII at rest, and idempotent notification upsert (§9/§11 B3).
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from backend.domain.entities import (
    AgentDecision,
    AuditLog,
    Contract,
    CustomerConsent,
    CustomerResponse,
    ExtractedField,
    Notification,
    User,
    VoiceCall,
)
from backend.domain.exceptions import ConflictError
from backend.domain.value_objects import (
    AmdResult,
    Channel,
    ContractStatus,
    EscalationStatus,
    ExtractionMethod,
    FieldName,
    NotificationStatus,
    Role,
    TenantId,
)
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.sqlalchemy_audit import SqlAlchemyAuditRepository
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_decision import SqlAlchemyDecisionRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_notification import (
    SqlAlchemyNotificationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_response import SqlAlchemyResponseRepository
from backend.infrastructure.repositories.sqlalchemy_user import SqlAlchemyUserRepository
from backend.infrastructure.repositories.sqlalchemy_voice import SqlAlchemyVoiceRepository
from cryptography.fernet import Fernet
from fakeredis import FakeRedis
from sqlalchemy import text
from sqlalchemy.orm import Session

TENANT_A = TenantId(UUID("11111111-1111-1111-1111-111111111111"))
TENANT_B = TenantId(UUID("22222222-2222-2222-2222-222222222222"))
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())


@pytest.fixture
def uploaded_by(session_factory: Callable[[], Session]) -> UUID:
    user_repo = SqlAlchemyUserRepository(session_factory)
    user = User(
        id=uuid4(),
        tenant_id=TENANT_A,
        email="owner@example.com",
        hashed_password="unused-in-repository-tests",
        role=Role.OPERATOR,
        is_active=True,
        created_at=NOW,
    )
    user_repo.create(user)
    return user.id


def _contract(uploaded_by: UUID, *, tenant: TenantId = TENANT_A, **overrides: object) -> Contract:
    base = Contract(
        id=uuid4(),
        tenant_id=tenant,
        uploaded_by=uploaded_by,
        status=ContractStatus.UPLOADED,
        pdf_sha256="a" * 64,
        pdf_path="./data/raw/x.pdf",
        start_date=date(2025, 1, 1),
        end_date=date(2027, 1, 1),
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def test_contract_create_get_roundtrip(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    repo.create(contract)
    fetched = repo.get_by_id(TENANT_A, contract.id)
    assert fetched == contract
    assert repo.get_by_hash(TENANT_A, contract.pdf_sha256) == contract
    assert repo.get_by_id(TENANT_B, contract.id) is None


def test_contract_duplicate_hash_same_tenant_conflict_other_tenant_ok(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    repo = SqlAlchemyContractRepository(session_factory)
    first = _contract(uploaded_by)
    repo.create(first)
    with pytest.raises(ConflictError):
        repo.create(_contract(uploaded_by, pdf_sha256=first.pdf_sha256))
    other = _contract(uploaded_by, tenant=TENANT_B, pdf_sha256=first.pdf_sha256)
    repo.create(other)
    assert repo.get_by_id(TENANT_B, other.id) == other


def test_contract_list_filters_status_and_paginates(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    repo = SqlAlchemyContractRepository(session_factory)
    hashes = ["a" * 64, "b" * 64, "c" * 64]
    for index, pdf_hash in enumerate(hashes):
        repo.create(
            _contract(
                uploaded_by,
                pdf_sha256=pdf_hash,
                status=ContractStatus.NEEDS_REVIEW if index == 1 else ContractStatus.UPLOADED,
                created_at=datetime(2026, 12, 1 + index, tzinfo=UTC),
            )
        )
    needs_review = repo.list_by_tenant(TENANT_A, status=ContractStatus.NEEDS_REVIEW)
    assert len(needs_review) == 1
    assert needs_review[0].pdf_sha256 == "b" * 64
    page = repo.list_by_tenant(TENANT_A, limit=2, offset=0)
    assert len(page) == 2
    assert repo.list_by_tenant(TENANT_B) == []


def test_field_value_encrypted_at_rest_and_roundtrips(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    contract_repo.create(contract)
    field_repo = SqlAlchemyFieldRepository(session_factory)
    field = ExtractedField(
        id=uuid4(),
        contract_id=contract.id,
        field_name=FieldName.EMAIL,
        value="ada@example.com",
        confidence=0.93,
        method=ExtractionMethod.REGEX,
        source_span="page 1, line 4",
        needs_review=False,
        version=1,
        created_at=NOW,
    )
    field_repo.create(field)

    fetched = field_repo.get_by_id(field.id)
    assert fetched == field
    assert field_repo.list_by_contract(field.contract_id) == [field]

    # Raw SQL bypasses the TypeDecorator: proves ciphertext is what rests in the DB.
    with session_factory() as session:
        raw_value = session.execute(
            text("SELECT value_encrypted FROM extracted_field WHERE id = :id"),
            {"id": field.id.hex},
        ).scalar_one()
    assert raw_value != "ada@example.com"
    assert str(raw_value).startswith("gAAAAA")


def test_notification_unique_key_conflict_and_upsert_idempotent(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    contract_repo.create(contract)
    notification_repo = SqlAlchemyNotificationRepository(session_factory)
    notification = Notification(
        id=uuid4(),
        contract_id=contract.id,
        template="T-30",
        channel=Channel.EMAIL,
        scheduled_date=date(2026, 12, 8),
        status=NotificationStatus.SCHEDULED,
        sent_at=None,
        version=1,
    )
    notification_repo.create(notification)
    duplicate = replace(notification, id=uuid4())
    with pytest.raises(ConflictError):
        notification_repo.create(duplicate)

    upserted = notification_repo.upsert(duplicate)
    assert upserted.id == notification.id
    found = notification_repo.find_by_unique_key(contract.id, "T-30", date(2026, 12, 8))
    assert found == notification
    assert notification_repo.list_by_contract(contract.id) == [notification]
    assert notification_repo.get_by_id(notification.id) == notification


def test_response_create_and_list(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    contract_repo.create(contract)
    response_repo = SqlAlchemyResponseRepository(session_factory)
    response = CustomerResponse(
        id=uuid4(),
        contract_id=contract.id,
        channel=Channel.SMS,
        payload={"from": "+15551234567", "body": "STOP"},
        received_at=NOW,
    )
    response_repo.create(response)
    assert response_repo.list_by_contract(contract.id) == [response]


def test_consent_create_active_and_revoke(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    contract_repo.create(contract)
    consent_repo = SqlAlchemyConsentRepository(session_factory)
    consent = CustomerConsent(
        id=uuid4(),
        contract_id=contract.id,
        channel=Channel.SMS,
        granted_at=NOW,
        revoked_at=None,
        ip_address="203.0.113.9",
    )
    consent_repo.create(consent)
    assert consent_repo.get_active(contract.id, Channel.SMS) == consent
    assert consent_repo.get_active(contract.id, Channel.EMAIL) is None

    revoked = replace(consent, revoked_at=datetime(2026, 12, 8, tzinfo=UTC))
    consent_repo.update(revoked)
    assert consent_repo.get_active(contract.id, Channel.SMS) is None
    assert consent_repo.list_by_contract(contract.id) == [revoked]


def test_decision_create_list_recent_tenant_scoped(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract_a = _contract(uploaded_by, pdf_sha256="a" * 64)
    contract_b = _contract(uploaded_by, tenant=TENANT_B, pdf_sha256="b" * 64)
    contract_repo.create(contract_a)
    contract_repo.create(contract_b)
    decision_repo = SqlAlchemyDecisionRepository(session_factory)

    def _decision(contract_id: UUID) -> AgentDecision:
        return AgentDecision(
            id=uuid4(),
            contract_id=contract_id,
            chosen_channel=Channel.EMAIL,
            reasoning="test",
            tool_calls=[{"tool": "none"}],
            outcome="sent",
            prompt_version="channel_select_v1",
            llm_model="deepseek-v4.1-flash-free",
            temperature=0.0,
            llm_base_url="https://opencode.ai/inference/openai/v1",
            mlflow_run_id="",
            created_at=NOW,
        )

    decision_a = _decision(contract_a.id)
    decision_b = _decision(contract_b.id)
    decision_repo.create(decision_a)
    decision_repo.create(decision_b)
    assert decision_repo.list_recent(TENANT_A) == [decision_a]
    assert decision_repo.list_by_contract(contract_a.id) == [decision_a]


def test_audit_create_list_by_tenant_and_entity(
    session_factory: Callable[[], Session],
) -> None:
    audit_repo = SqlAlchemyAuditRepository(session_factory)
    entity_id = uuid4()
    entry = AuditLog(
        id=uuid4(),
        tenant_id=TENANT_A,
        actor="operator-1",
        action="field.reviewed",
        entity="extracted_field",
        entity_id=entity_id,
        before={"value": "old@example.com"},
        after={"value": "new@example.com"},
        request_id="req-123",
        timestamp=NOW,
    )
    audit_repo.create(entry)
    assert audit_repo.list_by_tenant(TENANT_A) == [entry]
    assert audit_repo.list_by_tenant(TENANT_B) == []
    assert audit_repo.list_by_entity("extracted_field", entity_id) == [entry]


def test_voice_create_get_by_call_id_and_list(
    session_factory: Callable[[], Session], uploaded_by: UUID
) -> None:
    contract_repo = SqlAlchemyContractRepository(session_factory)
    contract = _contract(uploaded_by)
    contract_repo.create(contract)
    voice_repo = SqlAlchemyVoiceRepository(session_factory)
    call = VoiceCall(
        id=uuid4(),
        contract_id=contract.id,
        call_id="call-123",
        amd_result=AmdResult.VOICEMAIL,
        tts_used=True,
        duration_seconds=42,
        recording_path="./data/voice/call-123.wav.enc",
        dnc_checked=True,
        consent_checked=True,
        created_at=NOW,
    )
    voice_repo.create(call)
    assert voice_repo.get_by_call_id("call-123") == call
    assert voice_repo.list_by_contract(contract.id) == [call]


def test_cache_set_get_delete() -> None:
    cache = RedisCache(FakeRedis(decode_responses=True))
    assert cache.get("missing") is None
    cache.set("key", "value", ttl_seconds=60)
    assert cache.get("key") == "value"
    cache.delete("key")
    assert cache.get("key") is None


def test_escalation_status_enum_values_stable() -> None:
    # Escalation persistence lands in B8; pin the domain vocabulary now.
    assert EscalationStatus.OPEN.value == "open"
    assert EscalationStatus.RESOLVED.value == "resolved"
