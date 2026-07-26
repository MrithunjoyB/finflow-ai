"""Deterministic, offline ingestion for CSV, UTF-8 text, and text PDFs."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from finflow_core.contracts import DocumentRef

from .dataset import BenchmarkRecord


MAX_DOCUMENT_BYTES = 10 * 1024 * 1024


class HarnessError(RuntimeError):
    """A stable, redacted offline-harness failure."""

    def __init__(
        self,
        error_code: str,
        stage: str,
        redacted_message: str,
        *,
        retryable: bool = False,
        document_sha256: Optional[str] = None,
        byte_size: Optional[int] = None,
    ) -> None:
        super().__init__(redacted_message)
        self.error_code = error_code
        self.stage = stage
        self.redacted_message = redacted_message
        self.retryable = retryable
        self.document_sha256 = document_sha256
        self.byte_size = byte_size


@dataclass(frozen=True)
class CsvRow:
    row_index: int
    values: Tuple[Tuple[str, str], ...]


@dataclass(frozen=True)
class IngestedDocument:
    record: BenchmarkRecord
    document: DocumentRef
    content_sha256: str
    raw_bytes: bytes
    text: Optional[str]
    csv_headers: Tuple[str, ...]
    csv_rows: Tuple[CsvRow, ...]
    pdf_pages: Tuple[str, ...]
    warnings: Tuple[str, ...]


def resolve_document_path(manifest_path: Path, record: BenchmarkRecord) -> Path:
    base = manifest_path.resolve().parent
    candidate = (base / record.document_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise HarnessError(
            "VALID_PATH_TRAVERSAL",
            "validation",
            "Document path resolves outside the dataset directory.",
        ) from exc
    return candidate


def _read_bytes(path: Path) -> bytes:
    try:
        if not path.is_file():
            raise HarnessError(
                "INGEST_MISSING_FILE",
                "ingestion",
                "Referenced document is missing or is not a regular file.",
            )
        size = path.stat().st_size
        if size > MAX_DOCUMENT_BYTES:
            raise HarnessError(
                "INGEST_SIZE_LIMIT",
                "ingestion",
                "Document exceeds the offline harness byte-size limit.",
            )
        data = path.read_bytes()
    except HarnessError:
        raise
    except OSError as exc:
        raise HarnessError(
            "INGEST_READ",
            "ingestion",
            "Referenced document could not be read safely.",
        ) from exc
    if not data:
        raise HarnessError(
            "INGEST_EMPTY",
            "ingestion",
            "Document is empty.",
        )
    return data


def _decode_text(data: bytes) -> str:
    if data.startswith(b"%PDF-"):
        raise HarnessError(
            "VALID_MEDIA_MISMATCH",
            "validation",
            "Document content does not agree with its declared text media type.",
        )
    if b"\x00" in data:
        raise HarnessError(
            "VALID_MEDIA_MISMATCH",
            "validation",
            "Binary content is not accepted as UTF-8 text.",
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HarnessError(
            "PARSE_ENCODING",
            "parsing",
            "Document is not valid UTF-8.",
        ) from exc
    if not text.strip():
        raise HarnessError(
            "INGEST_EMPTY",
            "ingestion",
            "Document contains no non-whitespace content.",
        )
    return text


def _parse_csv(text: str) -> Tuple[Tuple[str, ...], Tuple[CsvRow, ...]]:
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        rows = list(reader)
    except csv.Error as exc:
        raise HarnessError(
            "PARSE_MALFORMED_CSV",
            "parsing",
            "CSV content is malformed.",
        ) from exc
    if not rows or not any(cell.strip() for cell in rows[0]):
        raise HarnessError(
            "PARSE_MALFORMED_CSV",
            "parsing",
            "CSV requires a non-empty header row.",
        )
    headers = tuple(cell.strip() for cell in rows[0])
    if len(headers) < 2 or any(not header for header in headers):
        raise HarnessError(
            "PARSE_MALFORMED_CSV",
            "parsing",
            "CSV requires at least two named columns.",
        )
    normalized = [header.casefold() for header in headers]
    if len(normalized) != len(set(normalized)):
        raise HarnessError(
            "PARSE_MALFORMED_CSV",
            "parsing",
            "CSV header names must be unique.",
        )
    parsed_rows = []
    for row_number, row in enumerate(rows[1:], start=2):
        if len(row) != len(headers):
            raise HarnessError(
                "PARSE_MALFORMED_CSV",
                "parsing",
                "CSV rows must have the same number of cells as the header.",
            )
        parsed_rows.append(
            CsvRow(
                row_index=row_number,
                values=tuple(zip(headers, (str(cell) for cell in row))),
            )
        )
    return headers, tuple(parsed_rows)


def _parse_pdf(data: bytes) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    if not data.startswith(b"%PDF-"):
        raise HarnessError(
            "VALID_MEDIA_MISMATCH",
            "validation",
            "Document content does not have a PDF signature.",
        )
    try:
        import pdfplumber
        from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if not getattr(pdf.doc, "is_extractable", True):
                raise HarnessError(
                    "PARSE_PDF_ENCRYPTED",
                    "parsing",
                    "Encrypted or extraction-restricted PDFs are unsupported.",
                )
            pages = []
            warnings = []
            for number, page in enumerate(pdf.pages, start=1):
                extracted = page.extract_text() or ""
                pages.append(extracted)
                if not extracted.strip():
                    warnings.append(f"PDF page {number} contains no extractable text.")
    except HarnessError:
        raise
    except (PDFPasswordIncorrect, PDFEncryptionError) as exc:
        raise HarnessError(
            "PARSE_PDF_ENCRYPTED",
            "parsing",
            "Encrypted PDFs are unsupported.",
        ) from exc
    except Exception as exc:
        raise HarnessError(
            "PARSE_MALFORMED_PDF",
            "parsing",
            "PDF could not be parsed safely.",
        ) from exc
    if not pages or not any(page.strip() for page in pages):
        raise HarnessError(
            "PARSE_PDF_NO_TEXT",
            "parsing",
            "PDF contains no extractable text; OCR is not supported.",
        )
    return tuple(pages), tuple(warnings)


def ingest_record(manifest_path: Path, record: BenchmarkRecord) -> IngestedDocument:
    path = resolve_document_path(manifest_path, record)
    if path.suffix.lower() not in (".csv", ".txt", ".pdf"):
        raise HarnessError(
            "INGEST_UNSUPPORTED_TYPE",
            "ingestion",
            "Document extension is not supported.",
        )
    data = _read_bytes(path)
    digest = hashlib.sha256(data).hexdigest()
    if digest != record.expected_sha256:
        raise HarnessError(
            "VALID_HASH_MISMATCH",
            "validation",
            "Document SHA-256 does not match the dataset record.",
            document_sha256=digest,
            byte_size=len(data),
        )

    text: Optional[str] = None
    headers: Tuple[str, ...] = ()
    rows: Tuple[CsvRow, ...] = ()
    pages: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    if record.media_type == "text/plain":
        text = _decode_text(data)
    elif record.media_type == "text/csv":
        text = _decode_text(data)
        headers, rows = _parse_csv(text)
    elif record.media_type == "application/pdf":
        pages, warnings = _parse_pdf(data)
    else:
        raise HarnessError(
            "INGEST_UNSUPPORTED_TYPE",
            "ingestion",
            "Declared media type is not supported.",
        )

    document = DocumentRef(
        schema_version="1.0.0",
        document_id=record.document_id,
        sha256=digest,
        original_filename=Path(record.document_path).name,
        media_type=record.media_type,
        byte_size=len(data),
        data_classification=record.data_classification,
        source_name=record.source,
        source_uri=None,
        licence=record.licence,
        synthetic=record.data_status == "synthetic",
        annotation_version=record.annotation_version,
    )
    return IngestedDocument(
        record=record,
        document=document,
        content_sha256=digest,
        raw_bytes=data,
        text=text,
        csv_headers=headers,
        csv_rows=rows,
        pdf_pages=pages,
        warnings=warnings,
    )


def validate_dataset_files(
    manifest_path: Path, records: Tuple[BenchmarkRecord, ...]
) -> Tuple[IngestedDocument, ...]:
    """Validate hashes, metadata agreement, and parsability without writing."""
    return tuple(ingest_record(manifest_path, record) for record in records)
