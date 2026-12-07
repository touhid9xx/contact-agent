"""PdfPlumberExtractor against the committed sample contract PDF."""

from pathlib import Path
from uuid import uuid4

from backend.domain.value_objects import FieldName
from backend.infrastructure.drivers.pdf_extractor_pdfplumber.adapter import PdfPlumberExtractor

SAMPLE_PDF = Path(__file__).resolve().parents[3] / "sample_contracts" / "sample-contract.pdf"


def test_extracts_labeled_fields_with_confidence() -> None:
    extractor = PdfPlumberExtractor()
    candidates = extractor.extract(contract_id=uuid4(), pdf_path=str(SAMPLE_PDF))
    by_field = {candidate.field_name: candidate for candidate in candidates}

    assert by_field[FieldName.EMAIL].value == "ada@example.com"
    assert by_field[FieldName.EMAIL].confidence >= 0.9
    assert by_field[FieldName.PHONE].value == "+44 20 7946 0958"
    assert by_field[FieldName.START_DATE].value == "2026-01-01"
    assert by_field[FieldName.END_DATE].value == "2027-01-01"
    # Unlabeled address-shaped line: low confidence -> needs human review.
    assert "Analytical Engine Way" in by_field[FieldName.ADDRESS].value
    assert by_field[FieldName.ADDRESS].confidence < 0.8


def test_missing_or_empty_path_returns_no_candidates() -> None:
    extractor = PdfPlumberExtractor()
    assert extractor.extract(contract_id=uuid4(), pdf_path="") == []
    assert extractor.extract(contract_id=uuid4(), pdf_path="./does-not-exist.pdf") == []
