"""pdfplumber + regex extractor (v1, deterministic).

Confidence model (documented, tunable):
- email regex match: 0.95
- labeled start/end/DOB date (parseable): 0.90
- labeled address line: 0.85
- international phone regex: 0.85
- unlabeled dates (1st=start, 2nd=end): 0.70
- unlabeled address-shaped line (leading number + comma): 0.65 -> needs review
Dates are normalized to ISO (YYYY-MM-DD) in candidate values.
"""

import re
from datetime import datetime
from pathlib import Path
from uuid import UUID

import pdfplumber

from backend.application.ports import RawFieldCandidate
from backend.domain.value_objects import ExtractionMethod, FieldName

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+\d{1,3}[ \t\-()]*\d[0-9 \t\-()]{6,}\d")
_LABELED_DATE_RE = re.compile(
    r"(?i)(contract start date|contract end date|date of birth|dob)\s*[:\-]?\s*([^\n]+)"
)
_LABELED_ADDRESS_RE = re.compile(r"(?i)address\s*[:\-]\s*([^\n]+)")
_UNLABELED_ADDRESS_RE = re.compile(r"^\d+\s+.+,.+$")
_DATE_TOKEN_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})\b"
)
_DATE_FORMATS = (
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
)


def _parse_date(text: str) -> str | None:
    cleaned = text.strip().strip(",")
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


class PdfPlumberExtractor:
    def extract(self, *, contract_id: UUID, pdf_path: str) -> list[RawFieldCandidate]:
        if not pdf_path or not Path(pdf_path).exists():
            return []
        try:
            with pdfplumber.open(pdf_path) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
        except Exception:
            return []
        text = "\n".join(pages)
        candidates: list[RawFieldCandidate] = []

        email_match = _EMAIL_RE.search(text)
        if email_match:
            candidates.append(
                RawFieldCandidate(
                    field_name=FieldName.EMAIL,
                    value=email_match.group(0),
                    confidence=0.95,
                    method=ExtractionMethod.REGEX,
                    source_span=email_match.group(0),
                )
            )

        phone_match = _PHONE_RE.search(text)
        if phone_match:
            candidates.append(
                RawFieldCandidate(
                    field_name=FieldName.PHONE,
                    value=phone_match.group(0).strip(),
                    confidence=0.85,
                    method=ExtractionMethod.REGEX,
                    source_span=phone_match.group(0).strip(),
                )
            )

        labeled_fields: set[FieldName] = set()
        for match in _LABELED_DATE_RE.finditer(text):
            label = match.group(1).lower()
            parsed = _parse_date(match.group(2))
            if parsed is None:
                continue
            if "start" in label:
                field_name = FieldName.START_DATE
            elif "end" in label:
                field_name = FieldName.END_DATE
            else:
                field_name = FieldName.DOB
            labeled_fields.add(field_name)
            candidates.append(
                RawFieldCandidate(
                    field_name=field_name,
                    value=parsed,
                    confidence=0.90,
                    method=ExtractionMethod.REGEX,
                    source_span=match.group(0).strip(),
                )
            )

        address_match = _LABELED_ADDRESS_RE.search(text)
        if address_match:
            labeled_fields.add(FieldName.ADDRESS)
            candidates.append(
                RawFieldCandidate(
                    field_name=FieldName.ADDRESS,
                    value=address_match.group(1).strip(),
                    confidence=0.85,
                    method=ExtractionMethod.REGEX,
                    source_span=address_match.group(0).strip(),
                )
            )
        else:
            for line in text.splitlines():
                stripped = line.strip()
                if _UNLABELED_ADDRESS_RE.match(stripped) and len(stripped) <= 120:
                    candidates.append(
                        RawFieldCandidate(
                            field_name=FieldName.ADDRESS,
                            value=stripped,
                            confidence=0.65,
                            method=ExtractionMethod.REGEX,
                            source_span=stripped,
                        )
                    )
                    break

        unlabeled_dates: list[tuple[str, str]] = []
        for token_match in _DATE_TOKEN_RE.finditer(text):
            parsed = _parse_date(token_match.group(0))
            if parsed is not None:
                unlabeled_dates.append((parsed, token_match.group(0)))
        fallback_slots = [FieldName.START_DATE, FieldName.END_DATE]
        fallback_index = 0
        for parsed, raw in unlabeled_dates:
            if fallback_index >= len(fallback_slots):
                break
            field_name = fallback_slots[fallback_index]
            fallback_index += 1
            if field_name in labeled_fields:
                continue
            candidates.append(
                RawFieldCandidate(
                    field_name=field_name,
                    value=parsed,
                    confidence=0.70,
                    method=ExtractionMethod.REGEX,
                    source_span=raw,
                )
            )

        return candidates
