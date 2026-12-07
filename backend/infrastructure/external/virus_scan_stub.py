"""Virus-scan stub (real ClamAV via pyclamd lands with production hardening).

When disabled (dev default SKIP_VIRUS_SCAN=true) everything passes. When
enabled, the EICAR test signature is rejected — enough to exercise the
rejection path end-to-end (see §22: dev SKIP_VIRUS_SCAN=true).
"""

_EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


class StubVirusScanner:
    def __init__(self, *, enabled: bool) -> None:
        self._enabled = enabled

    def scan(self, content: bytes) -> bool:
        if not self._enabled:
            return True
        return _EICAR not in content
