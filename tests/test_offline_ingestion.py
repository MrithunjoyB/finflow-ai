import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from finflow_experiments.dataset import load_dataset_manifest
from finflow_experiments.ingestion import HarnessError, ingest_record


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1b"
MANIFEST_PATH = ROOT / "manifest.json"


def manifest():
    return load_dataset_manifest(MANIFEST_PATH)


def test_valid_utf8_txt_ingestion():
    record = manifest().record("fixture-expense-cost-control")
    document = ingest_record(MANIFEST_PATH, record)

    assert "Expense: USD 400.10" in document.text
    assert document.document.byte_size > 0
    assert document.content_sha256 == record.expected_sha256


def test_valid_csv_ingestion_preserves_rows_and_columns():
    record = manifest().record("fixture-revenue-performance")
    document = ingest_record(MANIFEST_PATH, record)

    assert document.csv_headers == ("label", "value", "currency", "period")
    assert document.csv_rows[0].row_index == 2
    assert dict(document.csv_rows[0].values)["value"] == "1250.25"


def test_valid_text_pdf_ingestion_records_pages():
    record = manifest().record("fixture-mixed-ambiguous")
    document = ingest_record(MANIFEST_PATH, record)

    assert len(document.pdf_pages) == 1
    assert "Revenue: USD 800.00" in document.pdf_pages[0]


def robustness_record(filename, media_type):
    base = manifest().records[0]
    path = ROOT / "robustness" / filename
    return replace(
        base,
        record_id=f"robust-{filename.replace('.', '-')}",
        document_id=f"robust-{filename.replace('.', '-')}",
        document_path=f"robustness/{filename}",
        expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        media_type=media_type,
    )


@pytest.mark.parametrize(
    ("filename", "media_type", "error_code"),
    [
        ("empty.txt", "text/plain", "INGEST_EMPTY"),
        ("malformed.csv", "text/csv", "PARSE_MALFORMED_CSV"),
        ("invalid_utf8.txt", "text/plain", "PARSE_ENCODING"),
        ("image_only.pdf", "application/pdf", "PARSE_PDF_NO_TEXT"),
    ],
)
def test_invalid_inputs_fail_with_stable_codes(filename, media_type, error_code):
    with pytest.raises(HarnessError) as captured:
        ingest_record(MANIFEST_PATH, robustness_record(filename, media_type))

    assert captured.value.error_code == error_code
    assert str(ROOT) not in captured.value.redacted_message


def test_hash_mismatch_is_rejected_before_parsing():
    record = replace(
        manifest().record("fixture-expense-cost-control"),
        expected_sha256="a" * 64,
    )

    with pytest.raises(HarnessError) as captured:
        ingest_record(MANIFEST_PATH, record)

    assert captured.value.error_code == "VALID_HASH_MISMATCH"


def test_actual_content_signature_must_match_declared_media(tmp_path):
    content = (ROOT / "documents" / "mixed_ambiguous.pdf").read_bytes()
    (tmp_path / "renamed.txt").write_bytes(content)
    record = replace(
        manifest().records[0],
        record_id="renamed-pdf",
        document_id="renamed-pdf",
        document_path="renamed.txt",
        media_type="text/plain",
        expected_sha256=hashlib.sha256(content).hexdigest(),
    )

    with pytest.raises(HarnessError) as captured:
        ingest_record(tmp_path / "manifest.json", record)

    assert captured.value.error_code == "VALID_MEDIA_MISMATCH"


def test_missing_file_has_redacted_failure():
    record = replace(
        manifest().records[0],
        record_id="missing-file",
        document_id="missing-file",
        document_path="documents/does-not-exist.csv",
        expected_sha256="a" * 64,
    )

    with pytest.raises(HarnessError) as captured:
        ingest_record(MANIFEST_PATH, record)

    assert captured.value.error_code == "INGEST_MISSING_FILE"
    assert "does-not-exist" not in captured.value.redacted_message
