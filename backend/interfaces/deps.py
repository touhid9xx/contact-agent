"""Dependency providers: read from app.state.container, NEVER construct adapters.

Container type is TYPE_CHECKING-only (B1 pattern). Port/use-case/entity types
are runtime imports (interfaces -> application/domain is the legal direction)
because FastAPI resolves Depends parameter annotations at runtime.
Use-case objects are assembled here from container-held ports (application
objects, not infrastructure) — concrete adapters come only from composition.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import Depends, Header, Request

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
    FieldRepositoryPort,
    LlmPort,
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
from backend.application.use_cases.approve_extraction import ApproveExtraction, ClaimContract
from backend.application.use_cases.dashboard_kpis import GetDashboardKpis
from backend.application.use_cases.decide_notification_channel import DecideNotificationChannel
from backend.application.use_cases.dispatch_notification import DispatchNotification
from backend.application.use_cases.extract_fields import ExtractFields
from backend.application.use_cases.gdpr import EraseContract, ExportContractData, RunRetention
from backend.application.use_cases.ingest_contract import IngestContract
from backend.application.use_cases.login_user import LoginUser
from backend.application.use_cases.logout_user import LogoutUser
from backend.application.use_cases.place_voice_call import PlaceVoiceCall
from backend.application.use_cases.refresh_token import RefreshToken
from backend.application.use_cases.register_user import RegisterUser
from backend.application.use_cases.reject_extraction import RejectExtraction
from backend.application.use_cases.resolve_escalation import ResolveEscalation
from backend.application.use_cases.review_field import ReviewField
from backend.application.use_cases.schedule_reminders import ScheduleReminders
from backend.application.use_cases.track_response import TrackResponse
from backend.application.use_cases.trigger_escalation import TriggerEscalations
from backend.application.use_cases.upload_contract import UploadContract
from backend.domain.entities import User
from backend.domain.exceptions import AuthenticationError, PolicyViolationError
from backend.domain.value_objects import Role

if TYPE_CHECKING:
    from backend.composition.container import Container
    from backend.core.config import Settings


def get_container(request: Request) -> Container:
    container = getattr(request.app.state, "container", None)
    if container is None:
        raise RuntimeError("Container is not initialized; lifespan has not run")
    return cast("Container", container)


def get_settings(request: Request) -> Settings:
    return get_container(request).settings


def get_user_repository(request: Request) -> UserRepositoryPort:
    return get_container(request).user_repo


def get_password_hasher(request: Request) -> PasswordHasherPort:
    return get_container(request).password_hasher


def get_token_issuer(request: Request) -> TokenIssuerPort:
    return get_container(request).token_issuer


def get_refresh_blacklist(request: Request) -> RefreshBlacklistPort:
    return get_container(request).refresh_blacklist


def get_register_user(
    user_repo: Annotated[UserRepositoryPort, Depends(get_user_repository)],
    password_hasher: Annotated[PasswordHasherPort, Depends(get_password_hasher)],
) -> RegisterUser:
    return RegisterUser(user_repo=user_repo, password_hasher=password_hasher)


def get_login_user(
    user_repo: Annotated[UserRepositoryPort, Depends(get_user_repository)],
    password_hasher: Annotated[PasswordHasherPort, Depends(get_password_hasher)],
    token_issuer: Annotated[TokenIssuerPort, Depends(get_token_issuer)],
) -> LoginUser:
    return LoginUser(
        user_repo=user_repo, password_hasher=password_hasher, token_issuer=token_issuer
    )


def get_refresh_token_use_case(
    user_repo: Annotated[UserRepositoryPort, Depends(get_user_repository)],
    token_issuer: Annotated[TokenIssuerPort, Depends(get_token_issuer)],
    refresh_blacklist: Annotated[RefreshBlacklistPort, Depends(get_refresh_blacklist)],
) -> RefreshToken:
    return RefreshToken(
        user_repo=user_repo, token_issuer=token_issuer, refresh_blacklist=refresh_blacklist
    )


def get_logout_user(
    token_issuer: Annotated[TokenIssuerPort, Depends(get_token_issuer)],
    refresh_blacklist: Annotated[RefreshBlacklistPort, Depends(get_refresh_blacklist)],
) -> LogoutUser:
    return LogoutUser(token_issuer=token_issuer, refresh_blacklist=refresh_blacklist)


def get_current_user(
    token_issuer: Annotated[TokenIssuerPort, Depends(get_token_issuer)],
    user_repo: Annotated[UserRepositoryPort, Depends(get_user_repository)],
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthenticationError("missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise AuthenticationError("missing bearer token")
    claims = token_issuer.decode_access_token(token)
    user = user_repo.get_by_id(claims.tenant_id, claims.subject)
    if user is None or not user.is_active:
        raise AuthenticationError("invalid or inactive user")
    return user


def require_roles(*roles: Role) -> Callable[[User], User]:
    allowed = frozenset(roles)

    def _checker(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in allowed:
            raise PolicyViolationError("insufficient role for this operation")
        return user

    return _checker


require_admin = require_roles(Role.ADMIN)
require_operator = require_roles(Role.ADMIN, Role.OPERATOR)


def get_contract_repository(request: Request) -> ContractRepositoryPort:
    return get_container(request).contract_repo


def get_pdf_storage(request: Request) -> PdfStoragePort:
    return get_container(request).pdf_storage


def get_event_bus(request: Request) -> EventBusPort:
    return get_container(request).event_bus


def get_virus_scanner(request: Request) -> VirusScanPort:
    return get_container(request).virus_scanner


def get_upload_contract(
    request: Request,
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    pdf_storage: Annotated[PdfStoragePort, Depends(get_pdf_storage)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
    virus_scanner: Annotated[VirusScanPort, Depends(get_virus_scanner)],
) -> UploadContract:
    return UploadContract(
        contract_repo=contract_repo,
        consent_repo=consent_repo,
        pdf_storage=pdf_storage,
        event_bus=event_bus,
        virus_scanner=virus_scanner,
        max_bytes=get_container(request).settings.upload_max_bytes,
    )


def get_ingest_contract(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> IngestContract:
    return IngestContract(
        contract_repo=contract_repo, consent_repo=consent_repo, event_bus=event_bus
    )


def get_field_repository(request: Request) -> FieldRepositoryPort:
    return get_container(request).field_repo


def get_audit_repository(request: Request) -> AuditRepositoryPort:
    return get_container(request).audit_repo


def get_extract_fields(
    request: Request,
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> ExtractFields:
    container = get_container(request)
    return ExtractFields(
        contract_repo=contract_repo,
        field_repo=field_repo,
        event_bus=event_bus,
        extractors=container.extractors,
        confidence_threshold=container.settings.extract_confidence_threshold,
        metrics=container.metrics,
    )


def get_review_field(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
) -> ReviewField:
    return ReviewField(contract_repo=contract_repo, field_repo=field_repo, audit_repo=audit_repo)


def get_claim_contract(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
) -> ClaimContract:
    return ClaimContract(contract_repo=contract_repo, audit_repo=audit_repo)


def get_approve_extraction(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> ApproveExtraction:
    return ApproveExtraction(
        contract_repo=contract_repo,
        field_repo=field_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
    )


def get_reject_extraction(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> RejectExtraction:
    return RejectExtraction(
        contract_repo=contract_repo,
        field_repo=field_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
    )


def get_notification_repository(request: Request) -> NotificationRepositoryPort:
    return get_container(request).notification_repo


def get_consent_repository(request: Request) -> ConsentRepositoryPort:
    return get_container(request).consent_repo


def get_channel_registry(request: Request) -> ChannelRegistryPort:
    return get_container(request).channel_registry


def get_template_renderer(request: Request) -> TemplateRendererPort:
    return get_container(request).template_renderer


def get_dispatch_notification(
    request: Request,
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    channel_registry: Annotated[ChannelRegistryPort, Depends(get_channel_registry)],
    template_renderer: Annotated[TemplateRendererPort, Depends(get_template_renderer)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> DispatchNotification:
    return DispatchNotification(
        notification_repo=notification_repo,
        contract_repo=contract_repo,
        field_repo=field_repo,
        consent_repo=consent_repo,
        channel_registry=channel_registry,
        template_renderer=template_renderer,
        event_bus=event_bus,
        metrics=get_container(request).metrics,
    )


def get_schedule_reminders(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
) -> ScheduleReminders:
    return ScheduleReminders(
        contract_repo=contract_repo,
        consent_repo=consent_repo,
        notification_repo=notification_repo,
    )


def get_cache(request: Request) -> CachePort:
    return get_container(request).cache


def get_response_repository(request: Request) -> ResponseRepositoryPort:
    return get_container(request).response_repo


def get_escalation_repository(request: Request) -> EscalationRepositoryPort:
    return get_container(request).escalation_repo


def get_track_response(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    response_repo: Annotated[ResponseRepositoryPort, Depends(get_response_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> TrackResponse:
    return TrackResponse(
        contract_repo=contract_repo,
        response_repo=response_repo,
        consent_repo=consent_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
    )


def get_trigger_escalations(
    request: Request,
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    response_repo: Annotated[ResponseRepositoryPort, Depends(get_response_repository)],
    escalation_repo: Annotated[EscalationRepositoryPort, Depends(get_escalation_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
) -> TriggerEscalations:
    container = get_container(request)
    return TriggerEscalations(
        contract_repo=contract_repo,
        notification_repo=notification_repo,
        response_repo=response_repo,
        escalation_repo=escalation_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
        metrics=container.metrics,
        response_window_days=container.settings.escalation_response_window_days,
    )


def get_resolve_escalation(
    escalation_repo: Annotated[EscalationRepositoryPort, Depends(get_escalation_repository)],
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
) -> ResolveEscalation:
    return ResolveEscalation(
        escalation_repo=escalation_repo, contract_repo=contract_repo, audit_repo=audit_repo
    )


def get_decision_repository(request: Request) -> DecisionRepositoryPort:
    return get_container(request).decision_repo


def get_llm_adapter(request: Request) -> LlmPort:
    return get_container(request).llm


def get_agent_decider(
    request: Request,
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    response_repo: Annotated[ResponseRepositoryPort, Depends(get_response_repository)],
    decision_repo: Annotated[DecisionRepositoryPort, Depends(get_decision_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
    llm: Annotated[LlmPort, Depends(get_llm_adapter)],
) -> DecideNotificationChannel:
    container = get_container(request)
    return DecideNotificationChannel(
        contract_repo=contract_repo,
        consent_repo=consent_repo,
        response_repo=response_repo,
        decision_repo=decision_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
        llm=llm,
        metrics=container.metrics,
        prompt_ab_split=container.settings.prompt_ab_split,
        llm_model=container.settings.llm_model,
        llm_base_url=container.settings.llm_base_url,
        mlflow=container.mlflow,
    )


def get_voice_repository(request: Request) -> VoiceRepositoryPort:
    return get_container(request).voice_repo


def get_amd_port(request: Request) -> AmdPort:
    return get_container(request).amd


def get_tts_port(request: Request) -> TtsPort:
    return get_container(request).tts


def get_voice_call_port(request: Request) -> VoiceCallPort:
    return get_container(request).voice_port


def get_dnc_checker(request: Request) -> DncPort:
    return get_container(request).dnc


def get_voice_caller(
    request: Request,
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    voice_repo: Annotated[VoiceRepositoryPort, Depends(get_voice_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
    template_renderer: Annotated[TemplateRendererPort, Depends(get_template_renderer)],
    amd: Annotated[AmdPort, Depends(get_amd_port)],
    tts: Annotated[TtsPort, Depends(get_tts_port)],
    voice_port: Annotated[VoiceCallPort, Depends(get_voice_call_port)],
    dnc: Annotated[DncPort, Depends(get_dnc_checker)],
) -> PlaceVoiceCall:
    container = get_container(request)
    return PlaceVoiceCall(
        contract_repo=contract_repo,
        field_repo=field_repo,
        consent_repo=consent_repo,
        voice_repo=voice_repo,
        audit_repo=audit_repo,
        event_bus=event_bus,
        template_renderer=template_renderer,
        amd=amd,
        tts=tts,
        voice_port=voice_port,
        dnc=dnc,
        metrics=container.metrics,
        window_start_hour=container.settings.voice_window_start_hour,
        window_end_hour=container.settings.voice_window_end_hour,
    )


def get_mlflow_port(request: Request) -> MlflowPort:
    return get_container(request).mlflow


def get_dashboard_kpis(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    escalation_repo: Annotated[EscalationRepositoryPort, Depends(get_escalation_repository)],
    decision_repo: Annotated[DecisionRepositoryPort, Depends(get_decision_repository)],
    voice_repo: Annotated[VoiceRepositoryPort, Depends(get_voice_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
) -> GetDashboardKpis:
    return GetDashboardKpis(
        contract_repo=contract_repo,
        notification_repo=notification_repo,
        escalation_repo=escalation_repo,
        decision_repo=decision_repo,
        voice_repo=voice_repo,
        field_repo=field_repo,
    )


def get_export_contract_data(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    field_repo: Annotated[FieldRepositoryPort, Depends(get_field_repository)],
    consent_repo: Annotated[ConsentRepositoryPort, Depends(get_consent_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    response_repo: Annotated[ResponseRepositoryPort, Depends(get_response_repository)],
    decision_repo: Annotated[DecisionRepositoryPort, Depends(get_decision_repository)],
    escalation_repo: Annotated[EscalationRepositoryPort, Depends(get_escalation_repository)],
    voice_repo: Annotated[VoiceRepositoryPort, Depends(get_voice_repository)],
) -> ExportContractData:
    return ExportContractData(
        contract_repo=contract_repo,
        field_repo=field_repo,
        consent_repo=consent_repo,
        notification_repo=notification_repo,
        response_repo=response_repo,
        decision_repo=decision_repo,
        escalation_repo=escalation_repo,
        voice_repo=voice_repo,
    )


def get_erase_contract(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
) -> EraseContract:
    return EraseContract(contract_repo=contract_repo, audit_repo=audit_repo)


def get_retention_runner(
    contract_repo: Annotated[ContractRepositoryPort, Depends(get_contract_repository)],
    notification_repo: Annotated[NotificationRepositoryPort, Depends(get_notification_repository)],
    audit_repo: Annotated[AuditRepositoryPort, Depends(get_audit_repository)],
) -> RunRetention:
    return RunRetention(
        contract_repo=contract_repo,
        notification_repo=notification_repo,
        audit_repo=audit_repo,
    )
