"""Place an outbound voice reminder call under TCPA constraints (B10).

Guard order (every rejection happens BEFORE any call is placed):
  1. contract exists in the caller's tenant (404)
  2. active VOICE consent (403 ComplianceError)
  3. recipient phone present in extracted fields (422 ValidationError)
  4. recipient not on the do-not-call list (403)
  5. inside the permitted calling window, UTC hours (403)

Then AMD classifies the answer: only a HUMAN gets the TTS-spoken pitch;
voicemail/IVR/answering-machine short-circuits TTS (5s cap). The call is
persisted as a VoiceCall row, audited, metric-counted, and emitted on
voice.call_completed. Telephony failures (NotificationError from the
VoiceCallPort) propagate as 502 — no phantom row is written.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    AmdPort,
    AuditRepositoryPort,
    ConsentRepositoryPort,
    ContractRepositoryPort,
    DncPort,
    EventBusPort,
    FieldRepositoryPort,
    MetricsPort,
    TemplateRendererPort,
    TtsPort,
    VoiceCallPort,
    VoiceRepositoryPort,
)
from backend.domain.entities import AuditLog, VoiceCall
from backend.domain.events import VOICE_CALL_COMPLETED_TOPIC
from backend.domain.exceptions import (
    ComplianceError,
    ResourceNotFoundError,
    ValidationError,
)
from backend.domain.value_objects import AmdResult, Channel, FieldName, TenantId

_MACHINE_RESULTS = frozenset({AmdResult.VOICEMAIL, AmdResult.IVR, AmdResult.ANSWERING_MACHINE})
_MACHINE_DURATION_CAP_SECONDS = 5


class PlaceVoiceCall:
    def __init__(
        self,
        contract_repo: ContractRepositoryPort,
        field_repo: FieldRepositoryPort,
        consent_repo: ConsentRepositoryPort,
        voice_repo: VoiceRepositoryPort,
        audit_repo: AuditRepositoryPort,
        event_bus: EventBusPort,
        template_renderer: TemplateRendererPort,
        amd: AmdPort,
        tts: TtsPort,
        voice_port: VoiceCallPort,
        dnc: DncPort,
        metrics: MetricsPort,
        *,
        window_start_hour: int = 8,
        window_end_hour: int = 21,
    ) -> None:
        self._contract_repo = contract_repo
        self._field_repo = field_repo
        self._consent_repo = consent_repo
        self._voice_repo = voice_repo
        self._audit_repo = audit_repo
        self._event_bus = event_bus
        self._template_renderer = template_renderer
        self._amd = amd
        self._tts = tts
        self._voice_port = voice_port
        self._dnc = dnc
        self._metrics = metrics
        self._window_start_hour = window_start_hour
        self._window_end_hour = window_end_hour

    async def execute(
        self,
        *,
        tenant_id: UUID,
        contract_id: UUID,
        template: str,
        actor: str,
        request_id: str,
        now: datetime,
    ) -> VoiceCall:
        contract = self._contract_repo.get_by_id(TenantId(tenant_id), contract_id)
        if contract is None:
            raise ResourceNotFoundError("contract not found")

        if self._consent_repo.get_active(contract.id, Channel.VOICE) is None:
            raise ComplianceError("voice consent missing or revoked")

        phone = next(
            (
                field.value
                for field in self._field_repo.list_by_contract(contract.id)
                if field.field_name is FieldName.PHONE and field.value
            ),
            None,
        )
        if not phone:
            raise ValidationError("recipient phone missing")

        if self._dnc.is_blocked(phone):
            raise ComplianceError("recipient is on the do-not-call list")

        if not (self._window_start_hour <= now.hour < self._window_end_hour):
            raise ComplianceError("outside permitted calling window")

        amd_result = self._amd.classify(recipient=phone, audio_ref="")
        _subject, body = self._template_renderer.render(
            template,
            Channel.VOICE,
            {
                "template": template,
                "contract_id": str(contract.id),
                "end_date": contract.end_date.isoformat() if contract.end_date else "",
            },
        )

        tts_used = amd_result is AmdResult.HUMAN
        audio_ref = self._tts.synthesize(text=body, channel=Channel.VOICE) if tts_used else ""
        placement = self._voice_port.place(recipient=phone, audio_ref=audio_ref)
        duration = placement.duration_seconds
        if amd_result in _MACHINE_RESULTS:
            duration = min(duration, _MACHINE_DURATION_CAP_SECONDS)

        call = VoiceCall(
            id=uuid4(),
            contract_id=contract.id,
            call_id=placement.call_id,
            amd_result=amd_result,
            tts_used=tts_used,
            duration_seconds=duration,
            recording_path="",
            dnc_checked=True,
            consent_checked=True,
            created_at=now,
        )
        self._voice_repo.create(call)
        self._metrics.record_voice_call(amd_result.value)
        self._audit_repo.create(
            AuditLog(
                id=uuid4(),
                tenant_id=TenantId(tenant_id),
                actor=actor,
                action="voice.call_completed",
                entity="voice_call",
                entity_id=call.id,
                before=None,
                after={
                    "amd_result": amd_result.value,
                    "tts_used": tts_used,
                    "duration_seconds": duration,
                    "audio_ref": audio_ref,
                },
                request_id=request_id,
                timestamp=datetime.now(UTC),
            )
        )
        self._event_bus.publish(
            VOICE_CALL_COMPLETED_TOPIC,
            key=str(contract.id),
            payload={
                "event": VOICE_CALL_COMPLETED_TOPIC,
                "voice_call_id": str(call.id),
                "call_id": call.call_id,
                "contract_id": str(contract.id),
                "tenant_id": str(tenant_id),
                "amd_result": amd_result.value,
                "tts_used": tts_used,
                "duration_seconds": duration,
            },
        )
        return call
