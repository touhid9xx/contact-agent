"""CSV-backed do-not-call checker (TCPA, B10).

File format: one phone number per row (optional `phone` header row).
Matching is on the last 10 digits, so national/international formats of
the same number collide as intended. A missing file means an empty
registry (dev default ./data/dnc.csv does not exist) — logged once.
"""

import csv
import re
from pathlib import Path

from backend.core.logging import get_logger

logger = get_logger(__name__)


def _key(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    return digits[-10:] if len(digits) >= 10 else digits


class CsvDncChecker:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._cache: set[str] | None = None

    def is_blocked(self, recipient: str) -> bool:
        return _key(recipient) in self._load()

    def list_blocked(self) -> list[str]:
        return sorted(self._load())

    def add(self, recipient: str) -> None:
        """Append a number to the registry file (creates it with header)."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        needs_header = not self._path.exists()
        with self._path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if needs_header:
                writer.writerow(["phone"])
            writer.writerow([recipient.strip()])
        self._cache = None

    def _load(self) -> set[str]:
        if self._cache is not None:
            return self._cache
        blocked: set[str] = set()
        if not self._path.exists():
            logger.warning("dnc_file_missing", path=str(self._path))
            self._cache = blocked
            return blocked
        with self._path.open(newline="", encoding="utf-8") as handle:
            for row in csv.reader(handle):
                if not row:
                    continue
                value = row[0].strip()
                if value.lower() == "phone":
                    continue
                key = _key(value)
                if key:
                    blocked.add(key)
        self._cache = blocked
        return blocked
