"""Strict immutable contracts for offline research datasets."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.enums import DataClassification


SCHEMA_VERSION = "1.0.0"
PROTOCOL_VERSION = "0.1.0"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
SAFE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PRIMARY_STRATA = (
    "revenue_performance",
    "expense_cost_control",
    "invoice_payables",
    "cashflow_liquidity",
    "marketing_finance",
    "mixed_ambiguous",
)
SUPPORTED_MEDIA_TYPES = {
    "text/csv": ".csv",
    "text/plain": ".txt",
    "application/pdf": ".pdf",
}
DATA_STATUSES = {"synthetic", "public_licensed", "private_consented"}
REDACTION_STATUSES = {
    "not_required_synthetic",
    "not_required_public",
    "reviewed_redacted",
}
MANIFEST_CLASSIFICATIONS = {"fixture", "benchmark"}


def _non_blank(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{field_name} cannot be blank")
    return value


def _safe_id(value: Any, field_name: str) -> str:
    value = _non_blank(value, field_name)
    if not SAFE_ID_PATTERN.fullmatch(value):
        raise ContractValidationError(
            f"{field_name} may contain only letters, numbers, dot, underscore, and dash"
        )
    return value


def _semver(value: Any, field_name: str) -> str:
    value = _non_blank(value, field_name)
    if not SEMVER_PATTERN.fullmatch(value):
        raise ContractValidationError(f"{field_name} must use semantic versioning")
    return value


def _sha256(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ContractValidationError(
            f"{field_name} must contain exactly 64 lowercase hexadecimal characters"
        )
    return value


def _strings(value: Any, field_name: str, *, allow_empty: bool = True) -> Tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractValidationError(f"{field_name} must be an ordered array")
    items = tuple(_non_blank(item, field_name) for item in value)
    if not allow_empty and not items:
        raise ContractValidationError(f"{field_name} cannot be empty")
    return items


def _strict(data: Mapping[str, Any], contract_type: type) -> Dict[str, Any]:
    if not isinstance(data, Mapping):
        raise ContractValidationError(f"{contract_type.__name__} must be an object")
    expected = {item.name for item in fields(contract_type)}
    actual = set(data)
    if actual - expected:
        raise ContractValidationError(
            f"{contract_type.__name__} contains unknown fields: "
            + ", ".join(sorted(actual - expected))
        )
    if expected - actual:
        raise ContractValidationError(
            f"{contract_type.__name__} is missing fields: "
            + ", ".join(sorted(expected - actual))
        )
    return dict(data)


def _relative_document_path(value: Any) -> str:
    value = _non_blank(value, "document_path")
    if "\\" in value:
        raise ContractValidationError("document_path must use POSIX separators")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise ContractValidationError("document_path must be relative")
    if any(part in ("", ".", "..") for part in path.parts):
        raise ContractValidationError(
            "document_path cannot contain empty, current, or parent segments"
        )
    return value


@dataclass(frozen=True)
class BenchmarkRecord:
    schema_version: str
    dataset_id: str
    dataset_version: str
    record_id: str
    document_id: str
    document_path: str
    expected_sha256: str
    task_stratum: str
    media_type: str
    data_classification: DataClassification
    data_status: str
    source: str
    licence: str
    annotation_version: str
    canonical_fact_references: Tuple[str, ...]
    expected_calculation_references: Tuple[str, ...]
    expected_evidence_references: Tuple[str, ...]
    expected_warnings: Tuple[str, ...]
    permitted_uses: Tuple[str, ...]
    prohibited_uses: Tuple[str, ...]
    redaction_status: str
    provenance: str
    consent_metadata: Optional[str]
    notes: Optional[str]

    def __post_init__(self) -> None:
        _semver(self.schema_version, "schema_version")
        if self.schema_version != SCHEMA_VERSION:
            raise ContractValidationError(
                f"unsupported BenchmarkRecord schema_version: {self.schema_version}"
            )
        _safe_id(self.dataset_id, "dataset_id")
        _semver(self.dataset_version, "dataset_version")
        _safe_id(self.record_id, "record_id")
        _safe_id(self.document_id, "document_id")
        _relative_document_path(self.document_path)
        _sha256(self.expected_sha256, "expected_sha256")
        if self.task_stratum not in PRIMARY_STRATA:
            raise ContractValidationError(
                f"unknown task_stratum: {self.task_stratum!r}"
            )
        if self.media_type not in SUPPORTED_MEDIA_TYPES:
            raise ContractValidationError(
                f"unsupported media_type: {self.media_type!r}"
            )
        if PurePosixPath(self.document_path).suffix.lower() != SUPPORTED_MEDIA_TYPES[
            self.media_type
        ]:
            raise ContractValidationError(
                "document_path extension must agree with media_type"
            )
        if not isinstance(self.data_classification, DataClassification):
            raise ContractValidationError(
                "data_classification must be a DataClassification"
            )
        if self.data_status not in DATA_STATUSES:
            raise ContractValidationError(f"unknown data_status: {self.data_status!r}")
        _non_blank(self.source, "source")
        _non_blank(self.licence, "licence")
        _semver(self.annotation_version, "annotation_version")
        for name in (
            "canonical_fact_references",
            "expected_calculation_references",
            "expected_evidence_references",
            "expected_warnings",
        ):
            object.__setattr__(self, name, _strings(getattr(self, name), name))
        for name in ("permitted_uses", "prohibited_uses"):
            object.__setattr__(
                self, name, _strings(getattr(self, name), name, allow_empty=False)
            )
        if self.redaction_status not in REDACTION_STATUSES:
            raise ContractValidationError(
                f"unknown redaction_status: {self.redaction_status!r}"
            )
        _non_blank(self.provenance, "provenance")
        if self.consent_metadata is not None:
            _non_blank(self.consent_metadata, "consent_metadata")
        if self.notes is not None:
            _non_blank(self.notes, "notes")

        synthetic = self.data_classification is DataClassification.SYNTHETIC
        if synthetic != (self.data_status == "synthetic"):
            raise ContractValidationError(
                "synthetic classification and data_status must agree"
            )
        if self.data_status == "private_consented":
            if self.data_classification is not DataClassification.PRIVATE_CONSENTED:
                raise ContractValidationError(
                    "private_consented status requires private_consented classification"
                )
            if not self.consent_metadata:
                raise ContractValidationError(
                    "private data requires non-blank consent_metadata"
                )
        elif self.data_classification is DataClassification.PRIVATE_CONSENTED:
            raise ContractValidationError(
                "private_consented classification requires matching data_status"
            )


@dataclass(frozen=True)
class DatasetManifest:
    manifest_schema_version: str
    dataset_id: str
    dataset_version: str
    protocol_version: str
    created_at: datetime
    records: Tuple[BenchmarkRecord, ...]
    source_licence_summary: str
    classification: str
    manifest_sha256: str

    def __post_init__(self) -> None:
        _semver(self.manifest_schema_version, "manifest_schema_version")
        if self.manifest_schema_version != SCHEMA_VERSION:
            raise ContractValidationError(
                "unsupported DatasetManifest manifest_schema_version: "
                f"{self.manifest_schema_version}"
            )
        _safe_id(self.dataset_id, "dataset_id")
        _semver(self.dataset_version, "dataset_version")
        _semver(self.protocol_version, "protocol_version")
        if self.protocol_version != PROTOCOL_VERSION:
            raise ContractValidationError(
                f"fixture harness requires protocol_version {PROTOCOL_VERSION}"
            )
        if not isinstance(self.created_at, datetime) or self.created_at.tzinfo is None:
            raise ContractValidationError("created_at must be timezone-aware")
        if self.created_at.utcoffset() is None:
            raise ContractValidationError("created_at must have a UTC offset")
        if not isinstance(self.records, tuple):
            object.__setattr__(self, "records", tuple(self.records))
        if not self.records:
            raise ContractValidationError("records cannot be empty")
        if any(not isinstance(item, BenchmarkRecord) for item in self.records):
            raise ContractValidationError("records must contain BenchmarkRecord objects")
        _non_blank(self.source_licence_summary, "source_licence_summary")
        if self.classification not in MANIFEST_CLASSIFICATIONS:
            raise ContractValidationError(
                f"unknown manifest classification: {self.classification!r}"
            )
        _sha256(self.manifest_sha256, "manifest_sha256")
        record_ids = [item.record_id for item in self.records]
        document_ids = [item.document_id for item in self.records]
        if len(record_ids) != len(set(record_ids)):
            raise ContractValidationError("records contain duplicate record IDs")
        if len(document_ids) != len(set(document_ids)):
            raise ContractValidationError("records contain duplicate document IDs")
        for record in self.records:
            if (
                record.dataset_id != self.dataset_id
                or record.dataset_version != self.dataset_version
            ):
                raise ContractValidationError(
                    f"record {record.record_id} dataset identity does not match manifest"
                )
            if self.classification == "fixture" and record.data_status != "synthetic":
                raise ContractValidationError(
                    "fixture manifests may contain only explicitly synthetic records"
                )

    def record(self, record_id: str) -> BenchmarkRecord:
        matches = [item for item in self.records if item.record_id == record_id]
        if not matches:
            raise ContractValidationError(f"unknown record_id: {record_id!r}")
        return matches[0]


def benchmark_record_from_dict(data: Mapping[str, Any]) -> BenchmarkRecord:
    raw = _strict(data, BenchmarkRecord)
    try:
        classification = DataClassification(raw["data_classification"])
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(
            f"invalid data_classification: {raw['data_classification']!r}"
        ) from exc
    return BenchmarkRecord(
        schema_version=raw["schema_version"],
        dataset_id=raw["dataset_id"],
        dataset_version=raw["dataset_version"],
        record_id=raw["record_id"],
        document_id=raw["document_id"],
        document_path=raw["document_path"],
        expected_sha256=raw["expected_sha256"],
        task_stratum=raw["task_stratum"],
        media_type=raw["media_type"],
        data_classification=classification,
        data_status=raw["data_status"],
        source=raw["source"],
        licence=raw["licence"],
        annotation_version=raw["annotation_version"],
        canonical_fact_references=_strings(
            raw["canonical_fact_references"], "canonical_fact_references"
        ),
        expected_calculation_references=_strings(
            raw["expected_calculation_references"],
            "expected_calculation_references",
        ),
        expected_evidence_references=_strings(
            raw["expected_evidence_references"], "expected_evidence_references"
        ),
        expected_warnings=_strings(raw["expected_warnings"], "expected_warnings"),
        permitted_uses=_strings(
            raw["permitted_uses"], "permitted_uses", allow_empty=False
        ),
        prohibited_uses=_strings(
            raw["prohibited_uses"], "prohibited_uses", allow_empty=False
        ),
        redaction_status=raw["redaction_status"],
        provenance=raw["provenance"],
        consent_metadata=raw["consent_metadata"],
        notes=raw["notes"],
    )


def _record_to_dict(record: BenchmarkRecord) -> Dict[str, Any]:
    return {
        "schema_version": record.schema_version,
        "dataset_id": record.dataset_id,
        "dataset_version": record.dataset_version,
        "record_id": record.record_id,
        "document_id": record.document_id,
        "document_path": record.document_path,
        "expected_sha256": record.expected_sha256,
        "task_stratum": record.task_stratum,
        "media_type": record.media_type,
        "data_classification": record.data_classification.value,
        "data_status": record.data_status,
        "source": record.source,
        "licence": record.licence,
        "annotation_version": record.annotation_version,
        "canonical_fact_references": list(record.canonical_fact_references),
        "expected_calculation_references": list(
            record.expected_calculation_references
        ),
        "expected_evidence_references": list(record.expected_evidence_references),
        "expected_warnings": list(record.expected_warnings),
        "permitted_uses": list(record.permitted_uses),
        "prohibited_uses": list(record.prohibited_uses),
        "redaction_status": record.redaction_status,
        "provenance": record.provenance,
        "consent_metadata": record.consent_metadata,
        "notes": record.notes,
    }


def manifest_to_dict(manifest: DatasetManifest) -> Dict[str, Any]:
    return {
        "manifest_schema_version": manifest.manifest_schema_version,
        "dataset_id": manifest.dataset_id,
        "dataset_version": manifest.dataset_version,
        "protocol_version": manifest.protocol_version,
        "created_at": manifest.created_at.isoformat(),
        "records": [_record_to_dict(item) for item in manifest.records],
        "source_licence_summary": manifest.source_licence_summary,
        "classification": manifest.classification,
        "manifest_sha256": manifest.manifest_sha256,
    }


def compute_manifest_sha256(data: Mapping[str, Any]) -> str:
    normalized = dict(data)
    normalized.pop("manifest_sha256", None)
    payload = json.dumps(
        normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def dataset_manifest_from_dict(data: Mapping[str, Any]) -> DatasetManifest:
    raw = _strict(data, DatasetManifest)
    if not isinstance(raw["created_at"], str):
        raise ContractValidationError("created_at must be an ISO 8601 string")
    try:
        created_at = datetime.fromisoformat(raw["created_at"].replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError("created_at must be a valid ISO 8601 datetime") from exc
    if not isinstance(raw["records"], list):
        raise ContractValidationError("records must be an array")
    manifest = DatasetManifest(
        manifest_schema_version=raw["manifest_schema_version"],
        dataset_id=raw["dataset_id"],
        dataset_version=raw["dataset_version"],
        protocol_version=raw["protocol_version"],
        created_at=created_at,
        records=tuple(benchmark_record_from_dict(item) for item in raw["records"]),
        source_licence_summary=raw["source_licence_summary"],
        classification=raw["classification"],
        manifest_sha256=raw["manifest_sha256"],
    )
    computed = compute_manifest_sha256(data)
    if computed != manifest.manifest_sha256:
        raise ContractValidationError(
            "manifest_sha256 does not match deterministic manifest content"
        )
    return manifest


def load_dataset_manifest(path: Path) -> DatasetManifest:
    try:
        payload = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ContractValidationError("dataset manifest was not found") from exc
    except (OSError, UnicodeError) as exc:
        raise ContractValidationError("dataset manifest could not be read safely") from exc
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ContractValidationError("dataset manifest contains invalid JSON") from exc
    return dataset_manifest_from_dict(data)


def dataset_manifest_to_json(manifest: DatasetManifest) -> str:
    data = manifest_to_dict(manifest)
    if compute_manifest_sha256(data) != manifest.manifest_sha256:
        raise ContractValidationError("manifest digest is no longer valid")
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def record_digest(record: BenchmarkRecord) -> str:
    payload = json.dumps(
        _record_to_dict(record),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
