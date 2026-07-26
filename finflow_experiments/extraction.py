"""Typed evidence and conservative deterministic fact extraction."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from finflow_core.contracts import EvidenceLocator, EvidenceSpan, Fact
from finflow_core.enums import EvidenceKind, FactKind

from .ingestion import HarnessError, IngestedDocument


LABELS = {
    "revenue": "Revenue",
    "total revenue": "Total Revenue",
    "expense": "Expense",
    "total expense": "Total Expense",
    "invoice amount": "Invoice Amount",
    "invoice total": "Invoice Amount",
    "line item": "Invoice Line Item",
    "tax": "Tax",
    "due date": "Due Date",
    "inflow": "Inflow",
    "outflow": "Outflow",
    "opening balance": "Opening Balance",
    "closing balance": "Closing Balance",
    "campaign spend": "Campaign Spend",
    "attributed revenue": "Attributed Revenue",
}
AMOUNT_PATTERN = re.compile(
    r"^\s*(?:(?P<currency>[A-Z]{3}|[$€£])\s*)?"
    r"(?P<amount>\(?[-+]?\d[\d,]*(?:\.\d+)?\)?)\s*$"
)
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ExtractionResult:
    evidence_spans: Tuple[EvidenceSpan, ...]
    facts: Tuple[Fact, ...]
    warnings: Tuple[str, ...]


def _content_id(prefix: str, payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(encoded).hexdigest()[:24]}"


def _line_parts(text: str) -> Iterable[Tuple[int, int, str]]:
    offset = 0
    for line_number, raw in enumerate(text.splitlines(keepends=True), start=1):
        excerpt = raw.rstrip("\r\n")
        if excerpt.strip():
            yield line_number, offset, excerpt
        offset += len(raw)
    if text and not text.endswith(("\n", "\r")) and not text.splitlines():
        yield 1, 0, text


def _text_evidence(document: IngestedDocument) -> Tuple[EvidenceSpan, ...]:
    assert document.text is not None
    output = []
    for line_number, start, excerpt in _line_parts(document.text):
        locator = EvidenceLocator(
            page_number=None,
            row_index=line_number,
            column_name=None,
            character_start=start,
            character_end=start + len(excerpt),
            table_reference=None,
            cell_reference=None,
        )
        evidence_id = _content_id(
            "ev",
            {
                "document": document.record.document_id,
                "kind": "text",
                "line": line_number,
                "start": start,
                "excerpt": excerpt,
            },
        )
        output.append(
            EvidenceSpan(
                evidence_id=evidence_id,
                document_id=document.record.document_id,
                kind=EvidenceKind.TEXT,
                locator=locator,
                source_excerpt=excerpt,
                extraction_method="utf8_line_extraction_v1",
                confidence=1.0,
                source_reference=(
                    f"document:{document.record.document_id}"
                    f"#line={line_number}&chars={start},{start + len(excerpt)}"
                ),
                warnings=(),
            )
        )
    return tuple(output)


def _pdf_evidence(document: IngestedDocument) -> Tuple[EvidenceSpan, ...]:
    output = []
    for page_number, page_text in enumerate(document.pdf_pages, start=1):
        for line_number, start, excerpt in _line_parts(page_text):
            locator = EvidenceLocator(
                page_number=page_number,
                row_index=line_number,
                column_name=None,
                character_start=start,
                character_end=start + len(excerpt),
                table_reference=None,
                cell_reference=None,
            )
            evidence_id = _content_id(
                "ev",
                {
                    "document": document.record.document_id,
                    "kind": "pdf_text",
                    "page": page_number,
                    "start": start,
                    "excerpt": excerpt,
                },
            )
            output.append(
                EvidenceSpan(
                    evidence_id=evidence_id,
                    document_id=document.record.document_id,
                    kind=EvidenceKind.TEXT,
                    locator=locator,
                    source_excerpt=excerpt,
                    extraction_method="pdf_text_layer_v1",
                    confidence=1.0,
                    source_reference=(
                        f"document:{document.record.document_id}"
                        f"#page={page_number}&chars={start},{start + len(excerpt)}"
                    ),
                    warnings=(),
                )
            )
    return tuple(output)


def _csv_evidence(document: IngestedDocument) -> Tuple[EvidenceSpan, ...]:
    output = []
    for row in document.csv_rows:
        values = {key: value for key, value in row.values}
        normalized = {key.casefold(): value for key, value in row.values}
        recognized_label = normalized.get("label", "").strip().casefold() in LABELS
        value_missing = recognized_label and not (
            normalized.get("value", normalized.get("amount", "")).strip()
        )
        for column_name, raw_value in values.items():
            if not raw_value.strip():
                continue
            warnings = []
            lower_column = column_name.casefold()
            if value_missing and lower_column == "label":
                warnings.append("Recognized financial row has a missing numeric value.")
            if recognized_label and lower_column in ("value", "amount"):
                if not _parse_amount(raw_value, normalized.get("currency"))[0]:
                    warnings.append("Recognized financial value is malformed.")
            evidence_id = _content_id(
                "ev",
                {
                    "document": document.record.document_id,
                    "kind": "csv_cell",
                    "row": row.row_index,
                    "column": column_name,
                    "excerpt": raw_value,
                },
            )
            output.append(
                EvidenceSpan(
                    evidence_id=evidence_id,
                    document_id=document.record.document_id,
                    kind=EvidenceKind.CELL,
                    locator=EvidenceLocator(
                        page_number=None,
                        row_index=row.row_index,
                        column_name=column_name,
                        character_start=None,
                        character_end=None,
                        table_reference="csv:table-1",
                        cell_reference=f"R{row.row_index}:{column_name}",
                    ),
                    source_excerpt=raw_value,
                    extraction_method="python_csv_cell_v1",
                    confidence=1.0,
                    source_reference=(
                        f"document:{document.record.document_id}"
                        f"#row={row.row_index}&column={column_name}"
                    ),
                    warnings=tuple(warnings),
                )
            )
    return tuple(output)


def extract_evidence(document: IngestedDocument) -> Tuple[EvidenceSpan, ...]:
    if document.record.media_type == "text/plain":
        return _text_evidence(document)
    if document.record.media_type == "text/csv":
        return _csv_evidence(document)
    if document.record.media_type == "application/pdf":
        return _pdf_evidence(document)
    return ()


def _parse_amount(
    raw_value: str, explicit_currency: Optional[str] = None
) -> Tuple[bool, Optional[Decimal], Optional[str]]:
    match = AMOUNT_PATTERN.fullmatch(raw_value)
    if not match:
        return False, None, None
    currency = match.group("currency")
    if explicit_currency is not None and explicit_currency.strip():
        supplied = explicit_currency.strip()
        if currency and supplied != currency:
            return False, None, None
        currency = supplied
    amount_text = match.group("amount")
    negative_parentheses = amount_text.startswith("(") and amount_text.endswith(")")
    normalized = amount_text.strip("()").replace(",", "")
    try:
        amount = Decimal(normalized)
    except InvalidOperation:
        return False, None, None
    if not amount.is_finite():
        return False, None, None
    if negative_parentheses:
        amount = -amount
    return True, amount, currency


def _make_fact(
    *,
    label: str,
    raw_value: str,
    numeric_value: Optional[Decimal],
    currency: Optional[str],
    period: Optional[str],
    evidence_ids: Sequence[str],
    fact_kind: FactKind,
    derivation_formula: Optional[str] = None,
    source_fact_ids: Sequence[str] = (),
    unit: Optional[str] = None,
) -> Fact:
    fact_id = _content_id(
        "fact",
        {
            "label": label,
            "raw_value": raw_value,
            "numeric_value": str(numeric_value) if numeric_value is not None else None,
            "currency": currency,
            "period": period,
            "evidence_ids": list(evidence_ids),
            "formula": derivation_formula,
            "source_fact_ids": list(source_fact_ids),
        },
    )
    return Fact(
        fact_id=fact_id,
        fact_kind=fact_kind,
        label=label,
        raw_value=raw_value,
        numeric_value=numeric_value,
        unit=unit,
        currency=currency,
        period=period,
        evidence_ids=tuple(evidence_ids),
        derivation_formula=derivation_formula,
        source_fact_ids=tuple(source_fact_ids),
        confidence=1.0,
    )


def _facts_from_text(
    evidence: Sequence[EvidenceSpan],
) -> Tuple[List[Fact], List[str]]:
    facts: List[Fact] = []
    warnings: List[str] = []
    for span in evidence:
        if ":" not in span.source_excerpt:
            continue
        raw_label, raw_value = span.source_excerpt.split(":", 1)
        normalized_label = raw_label.strip().casefold()
        if normalized_label not in LABELS:
            continue
        label = LABELS[normalized_label]
        value = raw_value.strip()
        if normalized_label == "due date":
            if DATE_PATTERN.fullmatch(value):
                facts.append(
                    _make_fact(
                        label=label,
                        raw_value=value,
                        numeric_value=None,
                        currency=None,
                        period=value,
                        evidence_ids=(span.evidence_id,),
                        fact_kind=FactKind.DATE,
                        unit="date",
                    )
                )
            else:
                warnings.append("Due Date is malformed and remains unavailable.")
            continue
        valid, amount, currency = _parse_amount(value)
        if not valid or amount is None:
            if not value:
                warnings.append(f"{label} is missing and was not converted to zero.")
            else:
                warnings.append(f"{label} is malformed and was not extracted.")
            continue
        facts.append(
            _make_fact(
                label=label,
                raw_value=value,
                numeric_value=amount,
                currency=currency,
                period=None,
                evidence_ids=(span.evidence_id,),
                fact_kind=FactKind.MONETARY,
                unit="currency" if currency else None,
            )
        )
    return facts, warnings


def _facts_from_csv(
    document: IngestedDocument, evidence: Sequence[EvidenceSpan]
) -> Tuple[List[Fact], List[str]]:
    facts: List[Fact] = []
    warnings: List[str] = []
    lookup: Dict[Tuple[int, str], str] = {
        (item.locator.row_index or 0, (item.locator.column_name or "").casefold()):
        item.evidence_id
        for item in evidence
    }
    for row in document.csv_rows:
        values = {key.casefold(): value for key, value in row.values}
        raw_label = values.get("label", "").strip()
        normalized_label = raw_label.casefold()
        if normalized_label not in LABELS:
            continue
        label = LABELS[normalized_label]
        value_column = "value" if "value" in values else "amount"
        raw_value = values.get(value_column, "").strip()
        evidence_ids = [
            lookup[(row.row_index, "label")]
        ] if (row.row_index, "label") in lookup else []
        for field_name in (value_column, "currency", "period", "date"):
            evidence_id = lookup.get((row.row_index, field_name))
            if evidence_id:
                evidence_ids.append(evidence_id)
        if normalized_label == "due date":
            date_value = values.get("date", raw_value).strip()
            if DATE_PATTERN.fullmatch(date_value):
                facts.append(
                    _make_fact(
                        label=label,
                        raw_value=date_value,
                        numeric_value=None,
                        currency=None,
                        period=date_value,
                        evidence_ids=evidence_ids,
                        fact_kind=FactKind.DATE,
                        unit="date",
                    )
                )
            else:
                warnings.append("Due Date is malformed and remains unavailable.")
            continue
        if not raw_value:
            warnings.append(f"{label} is missing and was not converted to zero.")
            continue
        valid, amount, currency = _parse_amount(
            raw_value, values.get("currency")
        )
        if not valid or amount is None:
            warnings.append(f"{label} is malformed and was not extracted.")
            continue
        period = values.get("period", "").strip() or None
        facts.append(
            _make_fact(
                label=label,
                raw_value=raw_value,
                numeric_value=amount,
                currency=currency,
                period=period,
                evidence_ids=evidence_ids,
                fact_kind=FactKind.MONETARY,
                unit="currency" if currency else None,
            )
        )
    return facts, warnings


def _compatible_context(
    facts: Sequence[Fact], calculation_name: str, warnings: List[str]
) -> Tuple[bool, Optional[str], Optional[str]]:
    currencies = {item.currency for item in facts}
    if len(currencies) > 1:
        warnings.append(
            f"{calculation_name} is unavailable because source currencies conflict."
        )
        return False, None, None
    periods = {item.period for item in facts if item.period is not None}
    if len(periods) > 1:
        warnings.append(
            f"{calculation_name} is unavailable because source periods conflict."
        )
        return False, None, None
    return (
        True,
        next(iter(currencies)) if currencies else None,
        next(iter(periods)) if periods else None,
    )


def _derived_sum(
    label: str, sources: Sequence[Fact], warnings: List[str]
) -> Optional[Fact]:
    if not sources or any(item.numeric_value is None for item in sources):
        return None
    compatible, currency, period = _compatible_context(sources, label, warnings)
    if not compatible:
        return None
    amount = sum((item.numeric_value for item in sources), Decimal("0"))
    return _make_fact(
        label=label,
        raw_value=str(amount),
        numeric_value=amount,
        currency=currency,
        period=period,
        evidence_ids=tuple(
            evidence_id for item in sources for evidence_id in item.evidence_ids
        ),
        fact_kind=FactKind.CALCULATED,
        derivation_formula=" + ".join(item.fact_id for item in sources),
        source_fact_ids=tuple(item.fact_id for item in sources),
        unit="currency" if currency else None,
    )


def _calculate(facts: List[Fact], warnings: List[str]) -> List[Fact]:
    derived: List[Fact] = []

    def direct(label: str) -> List[Fact]:
        return [
            item
            for item in facts
            if item.label == label and item.fact_kind is not FactKind.CALCULATED
        ]

    for component_label, total_label, calculated_label in (
        ("Revenue", "Total Revenue", "Calculated Total Revenue"),
        ("Expense", "Total Expense", "Calculated Total Expense"),
    ):
        components = direct(component_label)
        if components:
            calculated = _derived_sum(calculated_label, components, warnings)
            if calculated:
                derived.append(calculated)
                reported = direct(total_label)
                if reported and reported[0].numeric_value != calculated.numeric_value:
                    warnings.append(
                        f"{total_label} conflicts with the deterministic component sum."
                    )

    invoice_sources = direct("Invoice Line Item") + direct("Tax")
    if invoice_sources:
        calculated = _derived_sum("Calculated Invoice Total", invoice_sources, warnings)
        if calculated:
            derived.append(calculated)
            reported = direct("Invoice Amount")
            if reported and reported[0].numeric_value != calculated.numeric_value:
                warnings.append(
                    "Invoice Amount conflicts with the deterministic line-item sum."
                )

    inflows = direct("Inflow")
    outflows = direct("Outflow")
    if inflows and outflows:
        all_cash = inflows + outflows
        compatible, currency, period = _compatible_context(
            all_cash, "Net Cash Movement", warnings
        )
        if compatible:
            amount = sum(
                (item.numeric_value for item in inflows if item.numeric_value is not None),
                Decimal("0"),
            ) - sum(
                (item.numeric_value for item in outflows if item.numeric_value is not None),
                Decimal("0"),
            )
            derived.append(
                _make_fact(
                    label="Net Cash Movement",
                    raw_value=str(amount),
                    numeric_value=amount,
                    currency=currency,
                    period=period,
                    evidence_ids=tuple(
                        evidence_id
                        for item in all_cash
                        for evidence_id in item.evidence_ids
                    ),
                    fact_kind=FactKind.CALCULATED,
                    derivation_formula=(
                        "(" + " + ".join(item.fact_id for item in inflows) + ") - ("
                        + " + ".join(item.fact_id for item in outflows) + ")"
                    ),
                    source_fact_ids=tuple(item.fact_id for item in all_cash),
                    unit="currency" if currency else None,
                )
            )
    elif inflows or outflows:
        warnings.append(
            "Net Cash Movement is unavailable because both inflow and outflow are required."
        )

    spends = direct("Campaign Spend")
    attributed = direct("Attributed Revenue")
    if spends and attributed:
        spend = spends[0]
        revenue = attributed[0]
        if spend.numeric_value == Decimal("0"):
            warnings.append("Return on ad spend is unavailable because spend is zero.")
        elif spend.currency != revenue.currency:
            warnings.append(
                "Return on ad spend is unavailable because source currencies conflict."
            )
        else:
            ratio = revenue.numeric_value / spend.numeric_value  # type: ignore[operator]
            derived.append(
                _make_fact(
                    label="Return on Ad Spend",
                    raw_value=str(ratio),
                    numeric_value=ratio,
                    currency=None,
                    period=(
                        spend.period
                        if spend.period is not None and spend.period == revenue.period
                        else None
                    ),
                    evidence_ids=spend.evidence_ids + revenue.evidence_ids,
                    fact_kind=FactKind.CALCULATED,
                    derivation_formula=f"{revenue.fact_id} / {spend.fact_id}",
                    source_fact_ids=(revenue.fact_id, spend.fact_id),
                    unit="ratio",
                )
            )

    openings = direct("Opening Balance")
    closings = direct("Closing Balance")
    net_movements = [item for item in derived if item.label == "Net Cash Movement"]
    if openings and closings and net_movements:
        expected = openings[0].numeric_value + net_movements[0].numeric_value  # type: ignore[operator]
        if expected != closings[0].numeric_value:
            warnings.append(
                "Closing Balance conflicts with opening balance plus net cash movement."
            )
    return derived


def extract_facts(
    document: IngestedDocument, evidence: Sequence[EvidenceSpan]
) -> Tuple[Tuple[Fact, ...], Tuple[str, ...]]:
    if document.record.media_type == "text/csv":
        direct_facts, warnings = _facts_from_csv(document, evidence)
    else:
        direct_facts, warnings = _facts_from_text(evidence)
    derived = _calculate(direct_facts, warnings)
    return tuple(direct_facts + derived), tuple(warnings)


def extract_document(document: IngestedDocument) -> ExtractionResult:
    try:
        evidence = extract_evidence(document)
    except Exception as exc:
        raise HarnessError(
            "EVIDENCE_EXTRACTION_FAILURE",
            "evidence_mapping",
            "Evidence extraction failed safely.",
        ) from exc
    try:
        facts, warnings = extract_facts(document, evidence)
    except ArithmeticError as exc:
        raise HarnessError(
            "CALCULATION_FAILURE",
            "metric_computation",
            "A deterministic calculation failed safely.",
        ) from exc
    except Exception as exc:
        raise HarnessError(
            "FACT_EXTRACTION_FAILURE",
            "fact_extraction",
            "Fact extraction failed safely.",
        ) from exc
    combined_warnings = tuple(document.warnings) + warnings
    return ExtractionResult(
        evidence_spans=evidence,
        facts=facts,
        warnings=combined_warnings,
    )
