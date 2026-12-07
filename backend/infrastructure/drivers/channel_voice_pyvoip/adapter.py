"""Voice adapters (B10): telephony placement, AMD, TTS.

Dev default is fully mock (Settings.voice_mock=True): StubTts returns a
deterministic audio reference, StubAmd returns a configured classification,
and PyVoipVoiceChannel.place returns a mock call id — no network, no audio
hardware. Real mode swaps in WhisperAmdAdapter (openai-whisper, lazily
imported; ANY failure classifying fails safe to VOICEMAIL so we never play
a pitch into a machine) and GttsTtsAdapter (gTTS, lazily imported). The
live pyVoIP placement path lazy-imports pyvoip and refuses to fake success
when the library or SIP provider configuration is absent.
"""

import hashlib
from collections.abc import Callable
from uuid import uuid4

from backend.application.ports import VoiceCallPlacement
from backend.core.logging import get_logger
from backend.domain.exceptions import NotificationError
from backend.domain.value_objects import AmdResult, Channel

logger = get_logger(__name__)

Transcriber = Callable[[str, str], str]
_MOCK_DURATION_SECONDS = 42


class StubTtsAdapter:
    """Deterministic TTS stand-in: records text, returns a stable ref."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def synthesize(self, *, text: str, channel: Channel) -> str:
        self.texts.append(text)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        return f"stub-tts://{channel.value}/{digest}.wav"


class GttsTtsAdapter:
    """gTTS-backed TTS (lazy import; not a pinned dependency yet)."""

    def synthesize(self, *, text: str, channel: Channel) -> str:
        try:
            from gtts import gTTS  # type: ignore[import-not-found]  # optional dep, not pinned
        except ImportError as exc:
            raise NotificationError("tts engine unavailable: install gTTS") from exc
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        # Rendering to speech happens at placement time in live mode; the
        # adapter returns the stable reference the telephony layer resolves.
        _ = gTTS  # imported to fail fast on missing dependency
        return f"gtts://{channel.value}/{digest}.mp3"


class StubAmdAdapter:
    """Deterministic AMD stand-in returning a configured classification."""

    def __init__(self, result: AmdResult = AmdResult.HUMAN) -> None:
        self._result = result

    def classify(self, *, recipient: str, audio_ref: str) -> AmdResult:
        return self._result


def _whisper_transcribe(recipient: str, audio_ref: str) -> str:
    """Default transcriber: loads openai-whisper tiny model lazily."""
    import whisper  # type: ignore[import-not-found]  # optional dep, not pinned

    model = whisper.load_model("tiny")
    result = model.transcribe(audio_ref)
    return str(result.get("text", ""))


class WhisperAmdAdapter:
    """Whisper-transcript keyword AMD. Fail-safe: any error -> VOICEMAIL."""

    def __init__(self, transcriber: Transcriber | None = None) -> None:
        self._transcriber = transcriber or _whisper_transcribe

    def classify(self, *, recipient: str, audio_ref: str) -> AmdResult:
        try:
            transcript = self._transcriber(recipient, audio_ref).lower()
        except Exception as exc:  # missing whisper/model/audio: fail safe
            logger.warning("amd_transcription_unavailable", error=str(exc))
            return AmdResult.VOICEMAIL
        if "press 1" in transcript or "press one" in transcript:
            return AmdResult.IVR
        if "answering machine" in transcript:
            return AmdResult.ANSWERING_MACHINE
        if (
            "leave a message" in transcript
            or "leave your message" in transcript
            or "not available" in transcript
            or "voicemail" in transcript
            or not transcript.strip()
        ):
            return AmdResult.VOICEMAIL
        return AmdResult.HUMAN


class PyVoipVoiceChannel:
    """VoiceCallPort implementation: mock placement or lazy pyVoIP guard."""

    def __init__(self, *, mock: bool = True) -> None:
        self._mock = mock

    def place(self, *, recipient: str, audio_ref: str) -> VoiceCallPlacement:
        if self._mock:
            return VoiceCallPlacement(
                call_id=f"mock-{uuid4().hex[:12]}",
                duration_seconds=_MOCK_DURATION_SECONDS,
            )
        try:
            import pyvoip  # type: ignore[import-not-found]  # optional dep, not pinned
        except ImportError as exc:
            raise NotificationError(
                "pyvoip unavailable: install pyvoip and configure a SIP provider"
            ) from exc
        _ = pyvoip
        raise NotificationError("live pyvoip calling is not configured in this build")
