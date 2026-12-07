"""Voice adapters: stub determinism, Whisper keyword AMD, DNC CSV, pyVoIP guard."""

import sys
from pathlib import Path

import pytest
from backend.domain.exceptions import NotificationError
from backend.domain.value_objects import AmdResult, Channel
from backend.infrastructure.drivers.channel_voice_pyvoip.adapter import (
    PyVoipVoiceChannel,
    StubAmdAdapter,
    StubTtsAdapter,
    WhisperAmdAdapter,
)
from backend.infrastructure.external.dnc_csv import CsvDncChecker


def test_stub_tts_ref_is_deterministic() -> None:
    adapter = StubTtsAdapter()
    first = adapter.synthesize(text="hello", channel=Channel.VOICE)
    second = adapter.synthesize(text="hello", channel=Channel.VOICE)
    assert first == second
    assert first.startswith("stub-tts://voice/")
    assert adapter.texts == ["hello", "hello"]


def test_stub_amd_returns_configured_result() -> None:
    assert StubAmdAdapter().classify(recipient="x", audio_ref="") is AmdResult.HUMAN
    stub = StubAmdAdapter(AmdResult.IVR)
    assert stub.classify(recipient="x", audio_ref="") is AmdResult.IVR


def _whisper(transcript: str) -> WhisperAmdAdapter:
    return WhisperAmdAdapter(transcriber=lambda recipient, audio_ref: transcript)


def test_whisper_amd_keyword_classification() -> None:
    assert (
        _whisper("Hello, this is Maria speaking").classify(recipient="x", audio_ref="a")
        is AmdResult.HUMAN
    )
    assert (
        _whisper("Please leave a message after the tone").classify(recipient="x", audio_ref="a")
        is AmdResult.VOICEMAIL
    )
    assert _whisper("Press 1 to continue").classify(recipient="x", audio_ref="a") is AmdResult.IVR
    assert (
        _whisper("You have reached an answering machine").classify(recipient="x", audio_ref="a")
        is AmdResult.ANSWERING_MACHINE
    )
    assert _whisper("").classify(recipient="x", audio_ref="a") is AmdResult.VOICEMAIL


def test_whisper_amd_fails_safe_on_transcriber_error() -> None:
    def boom(recipient: str, audio_ref: str) -> str:
        raise ImportError("whisper not installed")

    adapter = WhisperAmdAdapter(transcriber=boom)
    assert adapter.classify(recipient="x", audio_ref="a") is AmdResult.VOICEMAIL


def test_pyvoip_mock_placement() -> None:
    placement = PyVoipVoiceChannel(mock=True).place(recipient="+442079460958", audio_ref="r")
    assert placement.call_id.startswith("mock-")
    assert placement.duration_seconds == 42


def test_pyvoip_real_mode_without_library_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyvoip", None)
    with pytest.raises(NotificationError):
        PyVoipVoiceChannel(mock=False).place(recipient="+442079460958", audio_ref="r")


def test_csv_dnc_checker(tmp_path: Path) -> None:
    csv_path = tmp_path / "dnc.csv"
    csv_path.write_text("phone\n+44 20 7946 0958\n07700900123\n", encoding="utf-8")
    checker = CsvDncChecker(csv_path)
    assert checker.is_blocked("+442079460958") is True
    assert checker.is_blocked("07700 900123") is True
    assert checker.is_blocked("+44 20 7946 0959") is False


def test_csv_dnc_checker_missing_file_never_blocks(tmp_path: Path) -> None:
    checker = CsvDncChecker(tmp_path / "nope.csv")
    assert checker.is_blocked("+442079460958") is False
