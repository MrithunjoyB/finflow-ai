from decimal import Decimal
from pathlib import Path

from finflow_experiments.dataset import load_dataset_manifest
from finflow_experiments.extraction import extract_document
from finflow_experiments.ingestion import ingest_record


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1b"
MANIFEST_PATH = ROOT / "manifest.json"


def extracted(record_id):
    manifest = load_dataset_manifest(MANIFEST_PATH)
    ingested = ingest_record(MANIFEST_PATH, manifest.record(record_id))
    return ingested, extract_document(ingested)


def test_evidence_ids_are_deterministic():
    _, first = extracted("fixture-revenue-performance")
    _, second = extracted("fixture-revenue-performance")

    assert [item.evidence_id for item in first.evidence_spans] == [
        item.evidence_id for item in second.evidence_spans
    ]


def test_txt_evidence_has_exact_character_and_line_location():
    document, result = extracted("fixture-expense-cost-control")
    span = next(
        item for item in result.evidence_spans if "Expense: USD 400.10" in item.source_excerpt
    )

    assert document.text[span.locator.character_start : span.locator.character_end] == span.source_excerpt
    assert span.locator.row_index == 2
    assert span.confidence == 1.0


def test_csv_evidence_preserves_exact_row_column_cell_mapping():
    document, result = extracted("fixture-revenue-performance")
    span = next(
        item
        for item in result.evidence_spans
        if item.locator.row_index == 2 and item.locator.column_name == "value"
    )
    row = next(item for item in document.csv_rows if item.row_index == 2)

    assert dict(row.values)["value"] == span.source_excerpt == "1250.25"
    assert span.locator.cell_reference == "R2:value"


def test_pdf_evidence_has_exact_page_and_extracted_character_range():
    document, result = extracted("fixture-mixed-ambiguous")
    span = next(
        item for item in result.evidence_spans if "Revenue: USD 800.00" in item.source_excerpt
    )

    assert span.locator.page_number == 1
    page = document.pdf_pages[0]
    assert page[span.locator.character_start : span.locator.character_end] == span.source_excerpt


def test_all_evidence_has_locator_excerpt_reference_and_bounded_confidence():
    _, result = extracted("fixture-invoice-payables")

    assert result.evidence_spans
    for span in result.evidence_spans:
        locator = span.locator
        assert any(
            value is not None
            for value in (
                locator.page_number,
                locator.row_index,
                locator.column_name,
                locator.character_start,
                locator.table_reference,
                locator.cell_reference,
            )
        )
        assert span.source_excerpt
        assert span.source_reference
        assert 0 <= span.confidence <= 1


def test_financial_facts_use_decimal_and_retain_evidence():
    _, result = extracted("fixture-revenue-performance")
    values = [item.numeric_value for item in result.facts]

    assert Decimal("1250.25") in values
    assert all(
        item.evidence_ids for item in result.facts if item.derivation_formula is None
    )
    assert all(
        isinstance(item.numeric_value, Decimal)
        for item in result.facts
        if item.numeric_value is not None
    )


def test_derived_facts_cite_source_facts_and_formula():
    _, result = extracted("fixture-cashflow-liquidity")
    net = next(item for item in result.facts if item.label == "Net Cash Movement")

    assert net.numeric_value == Decimal("375.15")
    assert net.derivation_formula
    assert len(net.source_fact_ids) == 2
    assert net.evidence_ids


def test_no_currency_is_implied_when_source_has_none(tmp_path):
    content = "Revenue: 12.34\n"
    path = tmp_path / "plain.txt"
    path.write_text(content, encoding="utf-8")
    manifest = load_dataset_manifest(MANIFEST_PATH)
    from dataclasses import replace
    import hashlib

    record = replace(
        manifest.records[0],
        record_id="no-currency",
        document_id="no-currency",
        document_path="plain.txt",
        media_type="text/plain",
        expected_sha256=hashlib.sha256(content.encode()).hexdigest(),
    )
    result = extract_document(ingest_record(tmp_path / "manifest.json", record))

    revenue = next(item for item in result.facts if item.label == "Revenue")
    assert revenue.currency is None


def test_missing_value_is_not_converted_to_zero():
    import hashlib
    from dataclasses import replace

    manifest = load_dataset_manifest(MANIFEST_PATH)
    path = ROOT / "robustness" / "missing_values.csv"
    record = replace(
        manifest.records[0],
        record_id="missing-value",
        document_id="missing-value",
        document_path="robustness/missing_values.csv",
        expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    result = extract_document(ingest_record(MANIFEST_PATH, record))

    assert not any(item.label == "Outflow" for item in result.facts)
    assert any("not converted to zero" in item for item in result.warnings)


def test_conflicting_total_and_division_by_zero_produce_warnings(tmp_path):
    import hashlib
    from dataclasses import replace

    manifest = load_dataset_manifest(MANIFEST_PATH)
    conflict = ROOT / "robustness" / "conflicting_totals.txt"
    record = replace(
        manifest.records[0],
        record_id="conflict",
        document_id="conflict",
        document_path="robustness/conflicting_totals.txt",
        media_type="text/plain",
        expected_sha256=hashlib.sha256(conflict.read_bytes()).hexdigest(),
    )
    result = extract_document(ingest_record(MANIFEST_PATH, record))
    assert any("conflicts" in item for item in result.warnings)

    zero = "Campaign Spend: USD 0\nAttributed Revenue: USD 10\n"
    (tmp_path / "zero.txt").write_text(zero, encoding="utf-8")
    zero_record = replace(
        record,
        record_id="zero",
        document_id="zero",
        document_path="zero.txt",
        expected_sha256=hashlib.sha256(zero.encode()).hexdigest(),
    )
    zero_result = extract_document(
        ingest_record(tmp_path / "manifest.json", zero_record)
    )
    assert not any(item.label == "Return on Ad Spend" for item in zero_result.facts)
    assert any("spend is zero" in item for item in zero_result.warnings)
