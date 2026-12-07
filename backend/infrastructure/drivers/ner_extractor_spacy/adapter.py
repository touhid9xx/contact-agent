"""spaCy NER extractor — dormant stub until the model is pinned.

spaCy is an OPTIONAL runtime dependency here: when the package or the
`en_core_web_sm` model is absent this adapter returns no candidates and the
regex extractor carries extraction alone. Pinning spacy + model lands with
the DOCKER-D simulation stage (see agent.md). When active: DATE -> start_date
(0.60), GPE/LOC -> address (0.55); aggregation keeps the max-confidence
candidate per field, so NER only fills gaps the regex extractor missed.
"""

from pathlib import Path
from typing import Any
from uuid import UUID

from backend.application.ports import RawFieldCandidate
from backend.domain.value_objects import ExtractionMethod, FieldName

_MODEL_NAME = "en_core_web_sm"


class SpacyNerExtractor:
    def __init__(self, model_name: str = _MODEL_NAME) -> None:
        self._model_name = model_name
        self._nlp: Any | None = None
        self._load_failed = False

    def _load(self) -> Any | None:
        if self._nlp is not None or self._load_failed:
            return self._nlp
        try:
            import spacy

            self._nlp = spacy.load(self._model_name)
        except Exception:
            self._load_failed = True
            self._nlp = None
        return self._nlp

    def extract(self, *, contract_id: UUID, pdf_path: str) -> list[RawFieldCandidate]:
        nlp = self._load()
        if nlp is None or not pdf_path or not Path(pdf_path).exists():
            return []
        try:
            import pdfplumber

            with pdfplumber.open(pdf_path) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        except Exception:
            return []

        candidates: list[RawFieldCandidate] = []
        doc = nlp(text)
        for entity in doc.ents:
            if entity.label_ == "DATE":
                candidates.append(
                    RawFieldCandidate(
                        field_name=FieldName.START_DATE,
                        value=str(entity.text),
                        confidence=0.60,
                        method=ExtractionMethod.NER,
                        source_span=str(entity.text),
                    )
                )
            elif entity.label_ in {"GPE", "LOC"}:
                candidates.append(
                    RawFieldCandidate(
                        field_name=FieldName.ADDRESS,
                        value=str(entity.text),
                        confidence=0.55,
                        method=ExtractionMethod.NER,
                        source_span=str(entity.text),
                    )
                )
        return candidates
