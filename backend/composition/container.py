"""Composition root: the ONLY place adapters are instantiated.

B1: Settings only. B2: user repo, hasher, JWT issuer, Redis blacklist.
B3: contract/field/notification/response/consent/decision/audit/voice repos
+ Redis cache (db 0). Later stages register Kafka/Celery/LLM/channel drivers
here — never anywhere else. dispose() closes clients + the engine pool.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from redis import Redis
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.application.ports import (
    AmdPort,
    AuditRepositoryPort,
    CachePort,
    ChannelRegistryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    DecisionRepositoryPort,
    DncPort,
    EscalationRepositoryPort,
    EventBusPort,
    ExtractionPort,
    FieldRepositoryPort,
    LlmPort,
    MetricsPort,
    MlflowPort,
    NotificationRepositoryPort,
    PasswordHasherPort,
    PdfStoragePort,
    RefreshBlacklistPort,
    ResponseRepositoryPort,
    TemplateRendererPort,
    TokenIssuerPort,
    TtsPort,
    UserRepositoryPort,
    VirusScanPort,
    VoiceCallPort,
    VoiceRepositoryPort,
)
from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.domain.value_objects import Channel
from backend.infrastructure.drivers.channel_email_smtp.adapter import SmtpEmailChannel
from backend.infrastructure.drivers.channel_sms_textbee.adapter import TextbeeSmsChannel
from backend.infrastructure.drivers.channel_voice_pyvoip.adapter import (
    GttsTtsAdapter,
    PyVoipVoiceChannel,
    StubAmdAdapter,
    StubTtsAdapter,
    WhisperAmdAdapter,
)
from backend.infrastructure.drivers.ner_extractor_spacy.adapter import SpacyNerExtractor
from backend.infrastructure.drivers.pdf_extractor_pdfplumber.adapter import PdfPlumberExtractor
from backend.infrastructure.drivers.pdf_storage_local import LocalPdfStorage
from backend.infrastructure.external.argon2_password_hasher import Argon2PasswordHasher
from backend.infrastructure.external.channel_registry import DictChannelRegistry
from backend.infrastructure.external.dnc_csv import CsvDncChecker
from backend.infrastructure.external.jwt_token_issuer import JwtTokenIssuer
from backend.infrastructure.external.kafka_producer import ConfluentKafkaProducer
from backend.infrastructure.external.llm_adapters import build_llm_adapter
from backend.infrastructure.external.mlflow_tracker import HttpMlflowTracker
from backend.infrastructure.external.prometheus_collectors import PrometheusMetrics
from backend.infrastructure.external.redis_refresh_blacklist import RedisRefreshBlacklist
from backend.infrastructure.external.template_loader import FileTemplateRenderer
from backend.infrastructure.external.virus_scan_stub import StubVirusScanner
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.sqlalchemy_audit import SqlAlchemyAuditRepository
from backend.infrastructure.repositories.sqlalchemy_consent import SqlAlchemyConsentRepository
from backend.infrastructure.repositories.sqlalchemy_contract import SqlAlchemyContractRepository
from backend.infrastructure.repositories.sqlalchemy_decision import SqlAlchemyDecisionRepository
from backend.infrastructure.repositories.sqlalchemy_escalation import SqlAlchemyEscalationRepository
from backend.infrastructure.repositories.sqlalchemy_field import SqlAlchemyFieldRepository
from backend.infrastructure.repositories.sqlalchemy_notification import (
    SqlAlchemyNotificationRepository,
)
from backend.infrastructure.repositories.sqlalchemy_response import SqlAlchemyResponseRepository
from backend.infrastructure.repositories.sqlalchemy_user import SqlAlchemyUserRepository
from backend.infrastructure.repositories.sqlalchemy_voice import SqlAlchemyVoiceRepository

logger = get_logger(__name__)


def _templates_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "templates" / "en"


def _build_engine(settings: Settings) -> Engine:
    url = settings.database_url
    if url.startswith("sqlite"):
        # Shared in-memory DB across sessions (tests).
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    return create_engine(url, pool_pre_ping=True)


@dataclass
class Container:
    settings: Settings
    engine: Engine
    user_repo: UserRepositoryPort
    password_hasher: PasswordHasherPort
    token_issuer: TokenIssuerPort
    refresh_blacklist: RefreshBlacklistPort
    redis_client: Redis
    contract_repo: ContractRepositoryPort
    field_repo: FieldRepositoryPort
    notification_repo: NotificationRepositoryPort
    response_repo: ResponseRepositoryPort
    consent_repo: ConsentRepositoryPort
    decision_repo: DecisionRepositoryPort
    audit_repo: AuditRepositoryPort
    escalation_repo: EscalationRepositoryPort
    voice_repo: VoiceRepositoryPort
    cache: CachePort
    cache_client: Redis
    pdf_storage: PdfStoragePort
    event_bus: EventBusPort
    virus_scanner: VirusScanPort
    extractors: list[ExtractionPort]
    metrics: MetricsPort
    channel_registry: ChannelRegistryPort
    template_renderer: TemplateRendererPort
    llm: LlmPort
    amd: AmdPort
    tts: TtsPort
    voice_port: VoiceCallPort
    dnc: DncPort
    mlflow: MlflowPort

    async def dispose(self) -> None:
        """Shutdown: close Redis clients + engine pool (later stages add Kafka/Celery/LLM)."""
        # redis-py ships no stubs for close(); Any-cast keeps mypy strict clean.
        cast(Any, self.redis_client).close()
        cast(Any, self.cache_client).close()
        self.engine.dispose()
        logger.info("container_disposed")


def build_container(settings: Settings) -> Container:
    engine = _build_engine(settings)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    redis_client = Redis.from_url(settings.redis_queue_url, decode_responses=True)
    cache_client = Redis.from_url(settings.redis_cache_url, decode_responses=True)
    return Container(
        settings=settings,
        engine=engine,
        user_repo=SqlAlchemyUserRepository(session_factory),
        password_hasher=Argon2PasswordHasher(),
        token_issuer=JwtTokenIssuer(
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
            access_expires_minutes=settings.jwt_access_token_expire_minutes,
            refresh_expires_days=settings.jwt_refresh_token_expire_days,
        ),
        refresh_blacklist=RedisRefreshBlacklist(redis_client),
        redis_client=redis_client,
        contract_repo=SqlAlchemyContractRepository(session_factory),
        field_repo=SqlAlchemyFieldRepository(session_factory),
        notification_repo=SqlAlchemyNotificationRepository(session_factory),
        response_repo=SqlAlchemyResponseRepository(session_factory),
        consent_repo=SqlAlchemyConsentRepository(session_factory),
        decision_repo=SqlAlchemyDecisionRepository(session_factory),
        audit_repo=SqlAlchemyAuditRepository(session_factory),
        escalation_repo=SqlAlchemyEscalationRepository(session_factory),
        voice_repo=SqlAlchemyVoiceRepository(session_factory),
        cache=RedisCache(cache_client),
        cache_client=cache_client,
        pdf_storage=LocalPdfStorage(settings.data_dir),
        event_bus=ConfluentKafkaProducer(
            settings.kafka_bootstrap_servers, settings.kafka_client_id
        ),
        virus_scanner=StubVirusScanner(enabled=not settings.skip_virus_scan),
        extractors=[PdfPlumberExtractor(), SpacyNerExtractor()],
        metrics=PrometheusMetrics(),
        channel_registry=DictChannelRegistry(
            {
                Channel.EMAIL: SmtpEmailChannel(
                    host=settings.email_host,
                    port=settings.email_port,
                    from_address=settings.email_from,
                    use_tls=settings.email_use_tls,
                    username=settings.email_username,
                    password=settings.email_password,
                ),
                Channel.SMS: TextbeeSmsChannel(
                    base_url=settings.textbee_base_url,
                    api_key=settings.textbee_api_key,
                ),
            }
        ),
        template_renderer=FileTemplateRenderer(_templates_dir()),
        llm=build_llm_adapter(settings),
        amd=StubAmdAdapter() if settings.voice_mock else WhisperAmdAdapter(),
        tts=StubTtsAdapter() if settings.voice_mock else GttsTtsAdapter(),
        voice_port=PyVoipVoiceChannel(mock=settings.voice_mock),
        dnc=CsvDncChecker(settings.dnc_csv_path),
        mlflow=HttpMlflowTracker(base_url=settings.mlflow_tracking_uri),
    )
