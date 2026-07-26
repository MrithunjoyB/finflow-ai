"""Immutable contracts and deterministic JSON handling for FinFlow research runs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple, Type, TypeVar

from .enums import (
    ClaimKind,
    DataClassification,
    EvidenceKind,
    FactKind,
    FailureSeverity,
    MetricFamily,
    PipelineStage,
    RoleKey,
    RunStatus,
    RunVariant,
    VerificationVerdict,
)


SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
GIT_SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


class ContractValidationError(ValueError):
    """Raised when a contract cannot be constructed or reconstructed safely."""


def _non_blank(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{field_name} cannot be blank")


def _optional_non_blank(value: Optional[str], field_name: str) -> None:
    if value is not None:
        _non_blank(value, field_name)


def _sha256(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ContractValidationError(
            f"{field_name} must contain exactly 64 hexadecimal characters"
        )


def _non_negative(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ContractValidationError(f"{field_name} cannot be negative")


def _positive(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ContractValidationError(f"{field_name} must be at least 1")


def _confidence(value: float, field_name: str = "confidence") -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ContractValidationError(f"{field_name} must be numeric")
    try:
        numeric = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ContractValidationError(f"{field_name} must be numeric")
    if numeric < Decimal("0") or numeric > Decimal("1"):
        raise ContractValidationError(f"{field_name} must be between 0 and 1")


def _aware(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ContractValidationError(f"{field_name} must be timezone-aware")
    if value.utcoffset() is None:
        raise ContractValidationError(f"{field_name} must have a UTC offset")


def _decimal(value: Decimal, field_name: str) -> None:
    if not isinstance(value, Decimal):
        raise ContractValidationError(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise ContractValidationError(f"{field_name} must be finite")


def _boolean(value: bool, field_name: str) -> None:
    if not isinstance(value, bool):
        raise ContractValidationError(f"{field_name} must be a boolean")


def _instance(value: Any, expected_type: Type[Any], field_name: str) -> None:
    if not isinstance(value, expected_type):
        raise ContractValidationError(
            f"{field_name} must be a {expected_type.__name__}"
        )


def _as_tuple(value: Sequence[Any], field_name: str) -> Tuple[Any, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractValidationError(f"{field_name} must be an ordered sequence")
    return tuple(value)


@dataclass(frozen=True)
class DocumentRef:
    schema_version: str
    document_id: str
    sha256: str
    original_filename: str
    media_type: str
    byte_size: int
    data_classification: DataClassification
    source_name: str
    source_uri: Optional[str]
    licence: Optional[str]
    synthetic: bool
    annotation_version: str

    def __post_init__(self) -> None:
        if not SEMVER_PATTERN.fullmatch(self.schema_version):
            raise ContractValidationError("schema_version must use semantic versioning")
        _non_blank(self.document_id, "document_id")
        _sha256(self.sha256, "sha256")
        _non_blank(self.original_filename, "original_filename")
        _non_blank(self.media_type, "media_type")
        _non_negative(self.byte_size, "byte_size")
        _instance(
            self.data_classification, DataClassification, "data_classification"
        )
        _non_blank(self.source_name, "source_name")
        _optional_non_blank(self.source_uri, "source_uri")
        _optional_non_blank(self.licence, "licence")
        _boolean(self.synthetic, "synthetic")
        _non_blank(self.annotation_version, "annotation_version")
        if self.synthetic and self.data_classification is not DataClassification.SYNTHETIC:
            raise ContractValidationError(
                "synthetic documents must use the synthetic data classification"
            )
        if (
            self.data_classification is DataClassification.SYNTHETIC
            and not self.synthetic
        ):
            raise ContractValidationError(
                "synthetic data classification requires synthetic=true"
            )


@dataclass(frozen=True)
class EvidenceLocator:
    page_number: Optional[int]
    row_index: Optional[int]
    column_name: Optional[str]
    character_start: Optional[int]
    character_end: Optional[int]
    table_reference: Optional[str]
    cell_reference: Optional[str]

    def __post_init__(self) -> None:
        if self.page_number is not None:
            _positive(self.page_number, "page_number")
        if self.row_index is not None:
            _non_negative(self.row_index, "row_index")
        _optional_non_blank(self.column_name, "column_name")
        _optional_non_blank(self.table_reference, "table_reference")
        _optional_non_blank(self.cell_reference, "cell_reference")
        if (self.character_start is None) != (self.character_end is None):
            raise ContractValidationError(
                "character_start and character_end must be provided together"
            )
        if self.character_start is not None:
            _non_negative(self.character_start, "character_start")
            _non_negative(self.character_end, "character_end")  # type: ignore[arg-type]
            if self.character_end < self.character_start:  # type: ignore[operator]
                raise ContractValidationError(
                    "character_end cannot precede character_start"
                )
        if all(
            value is None
            for value in (
                self.page_number,
                self.row_index,
                self.column_name,
                self.character_start,
                self.table_reference,
                self.cell_reference,
            )
        ):
            raise ContractValidationError(
                "evidence locator requires at least one locating method"
            )


@dataclass(frozen=True)
class EvidenceSpan:
    evidence_id: str
    document_id: str
    kind: EvidenceKind
    locator: EvidenceLocator
    source_excerpt: str
    extraction_method: str
    confidence: float
    source_reference: str
    warnings: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _non_blank(self.evidence_id, "evidence_id")
        _non_blank(self.document_id, "document_id")
        _instance(self.kind, EvidenceKind, "kind")
        _instance(self.locator, EvidenceLocator, "locator")
        _non_blank(self.source_excerpt, "source_excerpt")
        _non_blank(self.extraction_method, "extraction_method")
        _confidence(self.confidence)
        _non_blank(self.source_reference, "source_reference")
        object.__setattr__(self, "warnings", _as_tuple(self.warnings, "warnings"))
        for warning in self.warnings:
            _non_blank(warning, "warning")


@dataclass(frozen=True)
class Fact:
    fact_id: str
    fact_kind: FactKind
    label: str
    raw_value: str
    numeric_value: Optional[Decimal]
    unit: Optional[str]
    currency: Optional[str]
    period: Optional[str]
    evidence_ids: Tuple[str, ...]
    derivation_formula: Optional[str]
    source_fact_ids: Tuple[str, ...]
    confidence: float

    def __post_init__(self) -> None:
        _non_blank(self.fact_id, "fact_id")
        _instance(self.fact_kind, FactKind, "fact_kind")
        _non_blank(self.label, "label")
        _non_blank(self.raw_value, "raw_value")
        if self.numeric_value is not None:
            _decimal(self.numeric_value, "numeric_value")
        _optional_non_blank(self.unit, "unit")
        _optional_non_blank(self.currency, "currency")
        _optional_non_blank(self.period, "period")
        _optional_non_blank(self.derivation_formula, "derivation_formula")
        object.__setattr__(
            self, "evidence_ids", _as_tuple(self.evidence_ids, "evidence_ids")
        )
        object.__setattr__(
            self,
            "source_fact_ids",
            _as_tuple(self.source_fact_ids, "source_fact_ids"),
        )
        for identifier in self.evidence_ids:
            _non_blank(identifier, "evidence_id")
        for identifier in self.source_fact_ids:
            _non_blank(identifier, "source_fact_id")
        _confidence(self.confidence)
        if self.fact_kind is FactKind.CALCULATED:
            if not self.derivation_formula or not self.source_fact_ids:
                raise ContractValidationError(
                    "calculated facts require a derivation formula and source facts"
                )


@dataclass(frozen=True)
class AtomicClaim:
    claim_id: str
    claim_text: str
    claim_kind: ClaimKind
    producing_role: Optional[RoleKey]
    evidence_ids: Tuple[str, ...]
    source_fact_ids: Tuple[str, ...]
    uncertainty: Optional[str]
    is_numeric_assertion: bool
    generation_stage: PipelineStage

    def __post_init__(self) -> None:
        _non_blank(self.claim_id, "claim_id")
        _non_blank(self.claim_text, "claim_text")
        _instance(self.claim_kind, ClaimKind, "claim_kind")
        if self.producing_role is not None:
            _instance(self.producing_role, RoleKey, "producing_role")
        object.__setattr__(
            self, "evidence_ids", _as_tuple(self.evidence_ids, "evidence_ids")
        )
        object.__setattr__(
            self,
            "source_fact_ids",
            _as_tuple(self.source_fact_ids, "source_fact_ids"),
        )
        _optional_non_blank(self.uncertainty, "uncertainty")
        _boolean(self.is_numeric_assertion, "is_numeric_assertion")
        _instance(self.generation_stage, PipelineStage, "generation_stage")
        for identifier in self.evidence_ids:
            _non_blank(identifier, "evidence_id")
        for identifier in self.source_fact_ids:
            _non_blank(identifier, "source_fact_id")


@dataclass(frozen=True)
class TaskScore:
    task_label: str
    score: float

    def __post_init__(self) -> None:
        _non_blank(self.task_label, "task_label")
        _confidence(self.score, "score")


@dataclass(frozen=True)
class RoutingDecision:
    router_version: str
    task_scores: Tuple[TaskScore, ...]
    selected_task_labels: Tuple[str, ...]
    selected_roles: Tuple[RoleKey, ...]
    rationale: str
    confidence: float
    oracle_routing: bool
    random_routing: bool
    random_seed: Optional[int]

    def __post_init__(self) -> None:
        _non_blank(self.router_version, "router_version")
        object.__setattr__(
            self, "task_scores", _as_tuple(self.task_scores, "task_scores")
        )
        for task_score in self.task_scores:
            _instance(task_score, TaskScore, "task_score")
        object.__setattr__(
            self,
            "selected_task_labels",
            _as_tuple(self.selected_task_labels, "selected_task_labels"),
        )
        object.__setattr__(
            self, "selected_roles", _as_tuple(self.selected_roles, "selected_roles")
        )
        if not self.task_scores:
            raise ContractValidationError("task_scores cannot be empty")
        if not self.selected_task_labels:
            raise ContractValidationError("selected_task_labels cannot be empty")
        if not self.selected_roles:
            raise ContractValidationError("selected_roles cannot be empty")
        for label in self.selected_task_labels:
            _non_blank(label, "selected_task_label")
        for role in self.selected_roles:
            _instance(role, RoleKey, "selected_role")
        _non_blank(self.rationale, "rationale")
        _confidence(self.confidence)
        _boolean(self.oracle_routing, "oracle_routing")
        _boolean(self.random_routing, "random_routing")
        if self.oracle_routing and self.random_routing:
            raise ContractValidationError(
                "a routing decision cannot be both oracle and random"
            )
        if self.random_seed is not None:
            _non_negative(self.random_seed, "random_seed")
        if self.random_routing and self.random_seed is None:
            raise ContractValidationError("random routing requires a recorded seed")
        if not self.random_routing and self.random_seed is not None:
            raise ContractValidationError(
                "random_seed is only valid for random routing"
            )


@dataclass(frozen=True)
class ProviderUsage:
    provider: str
    model: str
    model_version: Optional[str]
    request_count: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: int
    retry_count: int
    timeout_count: int
    actual_cost: Optional[Decimal]
    billing_currency: Optional[str]
    usage_source: str

    def __post_init__(self) -> None:
        _non_blank(self.provider, "provider")
        _non_blank(self.model, "model")
        _optional_non_blank(self.model_version, "model_version")
        for name in (
            "request_count",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "latency_ms",
            "retry_count",
            "timeout_count",
        ):
            _non_negative(getattr(self, name), name)
        if self.total_tokens != self.input_tokens + self.output_tokens:
            raise ContractValidationError(
                "total_tokens must equal input_tokens plus output_tokens"
            )
        if self.actual_cost is not None:
            _decimal(self.actual_cost, "actual_cost")
            if self.actual_cost < Decimal("0"):
                raise ContractValidationError("actual_cost cannot be negative")
            if not self.billing_currency:
                raise ContractValidationError(
                    "billing_currency is required when actual_cost is present"
                )
        _optional_non_blank(self.billing_currency, "billing_currency")
        _non_blank(self.usage_source, "usage_source")


@dataclass(frozen=True)
class FailureRecord:
    stage: PipelineStage
    error_code: str
    redacted_message: str
    severity: FailureSeverity
    retryable: bool
    fatal: bool
    role: Optional[RoleKey]
    provider: Optional[str]
    timestamp: datetime
    artefact_reference: Optional[str]

    def __post_init__(self) -> None:
        _instance(self.stage, PipelineStage, "stage")
        _non_blank(self.error_code, "error_code")
        _non_blank(self.redacted_message, "redacted_message")
        _instance(self.severity, FailureSeverity, "severity")
        _boolean(self.retryable, "retryable")
        _boolean(self.fatal, "fatal")
        if self.role is not None:
            _instance(self.role, RoleKey, "role")
        _optional_non_blank(self.provider, "provider")
        _optional_non_blank(self.artefact_reference, "artefact_reference")
        _aware(self.timestamp, "timestamp")
        if self.fatal and self.severity in (
            FailureSeverity.INFO,
            FailureSeverity.WARNING,
        ):
            raise ContractValidationError(
                "fatal failures must have error or critical severity"
            )


@dataclass(frozen=True)
class RoleExecution:
    execution_id: str
    role: RoleKey
    status: RunStatus
    input_evidence_ids: Tuple[str, ...]
    output_claim_ids: Tuple[str, ...]
    started_at: datetime
    ended_at: Optional[datetime]
    provider_usage: Optional[ProviderUsage]
    failures: Tuple[FailureRecord, ...]
    prompt_version: Optional[str]
    prompt_hash: Optional[str]
    model_parameters_hash: Optional[str]
    attempt_count: int

    def __post_init__(self) -> None:
        _non_blank(self.execution_id, "execution_id")
        _instance(self.role, RoleKey, "role")
        _instance(self.status, RunStatus, "status")
        object.__setattr__(
            self,
            "input_evidence_ids",
            _as_tuple(self.input_evidence_ids, "input_evidence_ids"),
        )
        object.__setattr__(
            self,
            "output_claim_ids",
            _as_tuple(self.output_claim_ids, "output_claim_ids"),
        )
        object.__setattr__(
            self, "failures", _as_tuple(self.failures, "failures")
        )
        for failure in self.failures:
            _instance(failure, FailureRecord, "failure")
        for identifier in self.input_evidence_ids:
            _non_blank(identifier, "input_evidence_id")
        for identifier in self.output_claim_ids:
            _non_blank(identifier, "output_claim_id")
        _aware(self.started_at, "started_at")
        if self.ended_at is not None:
            _aware(self.ended_at, "ended_at")
            if self.ended_at < self.started_at:
                raise ContractValidationError(
                    "ended_at cannot precede started_at"
                )
        if self.provider_usage is not None:
            _instance(self.provider_usage, ProviderUsage, "provider_usage")
        _optional_non_blank(self.prompt_version, "prompt_version")
        if self.prompt_hash is not None:
            _sha256(self.prompt_hash, "prompt_hash")
        if self.model_parameters_hash is not None:
            _sha256(self.model_parameters_hash, "model_parameters_hash")
        _positive(self.attempt_count, "attempt_count")


@dataclass(frozen=True)
class VerificationResult:
    verification_id: str
    claim_id: str
    verdict: VerificationVerdict
    cited_evidence_ids: Tuple[str, ...]
    confidence: float
    rationale: str
    verifier_identity: str
    verifier_version: str
    blinded_variant: bool
    timestamp: datetime

    def __post_init__(self) -> None:
        _non_blank(self.verification_id, "verification_id")
        _non_blank(self.claim_id, "claim_id")
        _instance(self.verdict, VerificationVerdict, "verdict")
        object.__setattr__(
            self,
            "cited_evidence_ids",
            _as_tuple(self.cited_evidence_ids, "cited_evidence_ids"),
        )
        for identifier in self.cited_evidence_ids:
            _non_blank(identifier, "cited_evidence_id")
        _confidence(self.confidence)
        _non_blank(self.rationale, "rationale")
        _non_blank(self.verifier_identity, "verifier_identity")
        _non_blank(self.verifier_version, "verifier_version")
        _boolean(self.blinded_variant, "blinded_variant")
        _aware(self.timestamp, "timestamp")
        if self.verdict in (
            VerificationVerdict.SUPPORTED,
            VerificationVerdict.CONTRADICTED,
        ) and not self.cited_evidence_ids:
            raise ContractValidationError(
                f"{self.verdict.value} verification requires cited evidence"
            )


@dataclass(frozen=True)
class MetricResult:
    metric_name: str
    metric_family: MetricFamily
    value: Decimal
    unit: str
    applicable_sample_count: int
    numerator: Optional[Decimal]
    denominator: Optional[Decimal]
    calculation_version: str
    warnings: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _non_blank(self.metric_name, "metric_name")
        _instance(self.metric_family, MetricFamily, "metric_family")
        _decimal(self.value, "value")
        _non_blank(self.unit, "unit")
        _non_negative(self.applicable_sample_count, "applicable_sample_count")
        if self.numerator is not None:
            _decimal(self.numerator, "numerator")
        if self.denominator is not None:
            _decimal(self.denominator, "denominator")
            if self.denominator == Decimal("0"):
                raise ContractValidationError("denominator cannot be zero")
        if (self.numerator is None) != (self.denominator is None):
            raise ContractValidationError(
                "numerator and denominator must be provided together"
            )
        _non_blank(self.calculation_version, "calculation_version")
        object.__setattr__(self, "warnings", _as_tuple(self.warnings, "warnings"))
        for warning in self.warnings:
            _non_blank(warning, "warning")


@dataclass(frozen=True)
class ModelConfiguration:
    provider: str
    model: str
    model_version: Optional[str]
    parameters_hash: str

    def __post_init__(self) -> None:
        _non_blank(self.provider, "provider")
        _non_blank(self.model, "model")
        _optional_non_blank(self.model_version, "model_version")
        _sha256(self.parameters_hash, "parameters_hash")


@dataclass(frozen=True)
class PromptReference:
    role: RoleKey
    prompt_version: str
    prompt_hash: str

    def __post_init__(self) -> None:
        _instance(self.role, RoleKey, "role")
        _non_blank(self.prompt_version, "prompt_version")
        _sha256(self.prompt_hash, "prompt_hash")


@dataclass(frozen=True)
class ArtefactReference:
    artefact_id: str
    artefact_type: str
    uri: str
    sha256: Optional[str]

    def __post_init__(self) -> None:
        _non_blank(self.artefact_id, "artefact_id")
        _non_blank(self.artefact_type, "artefact_type")
        _non_blank(self.uri, "uri")
        if self.sha256 is not None:
            _sha256(self.sha256, "sha256")


@dataclass(frozen=True)
class RunManifest:
    schema_version: str
    run_id: str
    experiment_id: str
    protocol_version: str
    dataset_id: str
    dataset_version: str
    document: DocumentRef
    variant: RunVariant
    seed: Optional[int]
    started_at: datetime
    ended_at: Optional[datetime]
    final_status: RunStatus
    routing_decision: Optional[RoutingDecision]
    role_executions: Tuple[RoleExecution, ...]
    facts: Tuple[Fact, ...]
    evidence_spans: Tuple[EvidenceSpan, ...]
    atomic_claims: Tuple[AtomicClaim, ...]
    verification_results: Tuple[VerificationResult, ...]
    metric_results: Tuple[MetricResult, ...]
    failures: Tuple[FailureRecord, ...]
    model_configurations: Tuple[ModelConfiguration, ...]
    prompt_references: Tuple[PromptReference, ...]
    code_commit_sha: str
    artefact_references: Tuple[ArtefactReference, ...]
    reproducibility_warnings: Tuple[str, ...]

    def __post_init__(self) -> None:
        if not SEMVER_PATTERN.fullmatch(self.schema_version):
            raise ContractValidationError("schema_version must use semantic versioning")
        _non_blank(self.run_id, "run_id")
        _non_blank(self.experiment_id, "experiment_id")
        if not SEMVER_PATTERN.fullmatch(self.protocol_version):
            raise ContractValidationError(
                "protocol_version must use semantic versioning"
            )
        _non_blank(self.dataset_id, "dataset_id")
        _non_blank(self.dataset_version, "dataset_version")
        _instance(self.document, DocumentRef, "document")
        _instance(self.variant, RunVariant, "variant")
        _instance(self.final_status, RunStatus, "final_status")
        if self.routing_decision is not None:
            _instance(
                self.routing_decision, RoutingDecision, "routing_decision"
            )
        if self.seed is not None:
            _non_negative(self.seed, "seed")
        _aware(self.started_at, "started_at")
        if self.ended_at is not None:
            _aware(self.ended_at, "ended_at")
            if self.ended_at < self.started_at:
                raise ContractValidationError(
                    "ended_at cannot precede started_at"
                )
        for field_name in (
            "role_executions",
            "facts",
            "evidence_spans",
            "atomic_claims",
            "verification_results",
            "metric_results",
            "failures",
            "model_configurations",
            "prompt_references",
            "artefact_references",
            "reproducibility_warnings",
        ):
            object.__setattr__(
                self, field_name, _as_tuple(getattr(self, field_name), field_name)
            )
        typed_sequences = (
            ("role_executions", RoleExecution),
            ("facts", Fact),
            ("evidence_spans", EvidenceSpan),
            ("atomic_claims", AtomicClaim),
            ("verification_results", VerificationResult),
            ("metric_results", MetricResult),
            ("failures", FailureRecord),
            ("model_configurations", ModelConfiguration),
            ("prompt_references", PromptReference),
            ("artefact_references", ArtefactReference),
        )
        for field_name, item_type in typed_sequences:
            for item in getattr(self, field_name):
                _instance(item, item_type, field_name)
        if not GIT_SHA_PATTERN.fullmatch(self.code_commit_sha):
            raise ContractValidationError(
                "code_commit_sha must contain exactly 40 hexadecimal characters"
            )
        for warning in self.reproducibility_warnings:
            _non_blank(warning, "reproducibility_warning")


ContractType = TypeVar("ContractType")


def contract_to_dict(value: Any) -> Any:
    """Convert only known immutable contract values to JSON-compatible objects."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        _aware(value, "datetime")
        return value.isoformat()
    if isinstance(value, tuple):
        return [contract_to_dict(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if type(value) in _CONTRACT_TYPES:
        return {
            field.name: contract_to_dict(getattr(value, field.name))
            for field in fields(value)
        }
    raise TypeError(f"unsupported contract value: {type(value).__name__}")


def run_manifest_to_json(manifest: RunManifest) -> str:
    """Serialize a run manifest deterministically without Decimal precision loss."""
    from .validation import validate_run_manifest

    validate_run_manifest(manifest)
    return json.dumps(
        contract_to_dict(manifest),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def run_manifest_from_json(payload: str) -> RunManifest:
    """Strictly reconstruct and validate a run manifest from JSON."""
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ContractValidationError(f"invalid run manifest JSON: {exc}") from exc
    return run_manifest_from_dict(data)


def run_manifest_from_dict(data: Mapping[str, Any]) -> RunManifest:
    """Strictly reconstruct and cross-validate a run manifest mapping."""
    from .validation import validate_run_manifest

    raw = _strict_object(data, RunManifest)
    manifest = RunManifest(
        schema_version=raw["schema_version"],
        run_id=raw["run_id"],
        experiment_id=raw["experiment_id"],
        protocol_version=raw["protocol_version"],
        dataset_id=raw["dataset_id"],
        dataset_version=raw["dataset_version"],
        document=_document_ref(raw["document"]),
        variant=_enum(RunVariant, raw["variant"], "variant"),
        seed=raw["seed"],
        started_at=_datetime(raw["started_at"], "started_at"),
        ended_at=_optional_datetime(raw["ended_at"], "ended_at"),
        final_status=_enum(RunStatus, raw["final_status"], "final_status"),
        routing_decision=(
            _routing_decision(raw["routing_decision"])
            if raw["routing_decision"] is not None
            else None
        ),
        role_executions=tuple(
            _role_execution(item) for item in _array(raw["role_executions"], "role_executions")
        ),
        facts=tuple(_fact(item) for item in _array(raw["facts"], "facts")),
        evidence_spans=tuple(
            _evidence_span(item) for item in _array(raw["evidence_spans"], "evidence_spans")
        ),
        atomic_claims=tuple(
            _atomic_claim(item) for item in _array(raw["atomic_claims"], "atomic_claims")
        ),
        verification_results=tuple(
            _verification_result(item)
            for item in _array(raw["verification_results"], "verification_results")
        ),
        metric_results=tuple(
            _metric_result(item)
            for item in _array(raw["metric_results"], "metric_results")
        ),
        failures=tuple(
            _failure_record(item) for item in _array(raw["failures"], "failures")
        ),
        model_configurations=tuple(
            _model_configuration(item)
            for item in _array(raw["model_configurations"], "model_configurations")
        ),
        prompt_references=tuple(
            _prompt_reference(item)
            for item in _array(raw["prompt_references"], "prompt_references")
        ),
        code_commit_sha=raw["code_commit_sha"],
        artefact_references=tuple(
            _artefact_reference(item)
            for item in _array(raw["artefact_references"], "artefact_references")
        ),
        reproducibility_warnings=tuple(
            _string_array(
                raw["reproducibility_warnings"], "reproducibility_warnings"
            )
        ),
    )
    validate_run_manifest(manifest)
    return manifest


def _strict_object(
    data: Mapping[str, Any], contract_type: Type[ContractType]
) -> Dict[str, Any]:
    if not isinstance(data, Mapping):
        raise ContractValidationError(
            f"{contract_type.__name__} must be a JSON object"
        )
    expected = {field.name for field in fields(contract_type)}
    actual = set(data)
    unknown = actual - expected
    missing = expected - actual
    if unknown:
        raise ContractValidationError(
            f"{contract_type.__name__} contains unknown fields: "
            + ", ".join(sorted(unknown))
        )
    if missing:
        raise ContractValidationError(
            f"{contract_type.__name__} is missing fields: "
            + ", ".join(sorted(missing))
        )
    return dict(data)


def _enum(enum_type: Type[ContractType], value: Any, field_name: str) -> Any:
    try:
        return enum_type(value)  # type: ignore[call-arg]
    except (ValueError, TypeError) as exc:
        raise ContractValidationError(
            f"{field_name} has invalid {enum_type.__name__} value: {value!r}"
        ) from exc


def _datetime(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ContractValidationError(f"{field_name} must be an ISO 8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(
            f"{field_name} must be a valid ISO 8601 datetime"
        ) from exc
    _aware(parsed, field_name)
    return parsed


def _optional_datetime(value: Any, field_name: str) -> Optional[datetime]:
    return None if value is None else _datetime(value, field_name)


def _decimal_from_json(value: Any, field_name: str) -> Decimal:
    if not isinstance(value, str):
        raise ContractValidationError(
            f"{field_name} must be a JSON string to preserve Decimal precision"
        )
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ContractValidationError(f"{field_name} is not a valid Decimal") from exc
    _decimal(parsed, field_name)
    return parsed


def _optional_decimal(value: Any, field_name: str) -> Optional[Decimal]:
    return None if value is None else _decimal_from_json(value, field_name)


def _array(value: Any, field_name: str) -> list:
    if not isinstance(value, list):
        raise ContractValidationError(f"{field_name} must be a JSON array")
    return value


def _string_array(value: Any, field_name: str) -> list:
    items = _array(value, field_name)
    if any(not isinstance(item, str) for item in items):
        raise ContractValidationError(f"{field_name} must contain only strings")
    return items


def _document_ref(data: Mapping[str, Any]) -> DocumentRef:
    raw = _strict_object(data, DocumentRef)
    return DocumentRef(
        schema_version=raw["schema_version"],
        document_id=raw["document_id"],
        sha256=raw["sha256"],
        original_filename=raw["original_filename"],
        media_type=raw["media_type"],
        byte_size=raw["byte_size"],
        data_classification=_enum(
            DataClassification, raw["data_classification"], "data_classification"
        ),
        source_name=raw["source_name"],
        source_uri=raw["source_uri"],
        licence=raw["licence"],
        synthetic=raw["synthetic"],
        annotation_version=raw["annotation_version"],
    )


def _evidence_locator(data: Mapping[str, Any]) -> EvidenceLocator:
    raw = _strict_object(data, EvidenceLocator)
    return EvidenceLocator(**raw)


def _evidence_span(data: Mapping[str, Any]) -> EvidenceSpan:
    raw = _strict_object(data, EvidenceSpan)
    return EvidenceSpan(
        evidence_id=raw["evidence_id"],
        document_id=raw["document_id"],
        kind=_enum(EvidenceKind, raw["kind"], "kind"),
        locator=_evidence_locator(raw["locator"]),
        source_excerpt=raw["source_excerpt"],
        extraction_method=raw["extraction_method"],
        confidence=raw["confidence"],
        source_reference=raw["source_reference"],
        warnings=tuple(_string_array(raw["warnings"], "warnings")),
    )


def _fact(data: Mapping[str, Any]) -> Fact:
    raw = _strict_object(data, Fact)
    return Fact(
        fact_id=raw["fact_id"],
        fact_kind=_enum(FactKind, raw["fact_kind"], "fact_kind"),
        label=raw["label"],
        raw_value=raw["raw_value"],
        numeric_value=_optional_decimal(raw["numeric_value"], "numeric_value"),
        unit=raw["unit"],
        currency=raw["currency"],
        period=raw["period"],
        evidence_ids=tuple(_string_array(raw["evidence_ids"], "evidence_ids")),
        derivation_formula=raw["derivation_formula"],
        source_fact_ids=tuple(
            _string_array(raw["source_fact_ids"], "source_fact_ids")
        ),
        confidence=raw["confidence"],
    )


def _atomic_claim(data: Mapping[str, Any]) -> AtomicClaim:
    raw = _strict_object(data, AtomicClaim)
    return AtomicClaim(
        claim_id=raw["claim_id"],
        claim_text=raw["claim_text"],
        claim_kind=_enum(ClaimKind, raw["claim_kind"], "claim_kind"),
        producing_role=(
            _enum(RoleKey, raw["producing_role"], "producing_role")
            if raw["producing_role"] is not None
            else None
        ),
        evidence_ids=tuple(_string_array(raw["evidence_ids"], "evidence_ids")),
        source_fact_ids=tuple(
            _string_array(raw["source_fact_ids"], "source_fact_ids")
        ),
        uncertainty=raw["uncertainty"],
        is_numeric_assertion=raw["is_numeric_assertion"],
        generation_stage=_enum(
            PipelineStage, raw["generation_stage"], "generation_stage"
        ),
    )


def _task_score(data: Mapping[str, Any]) -> TaskScore:
    raw = _strict_object(data, TaskScore)
    return TaskScore(task_label=raw["task_label"], score=raw["score"])


def _routing_decision(data: Mapping[str, Any]) -> RoutingDecision:
    raw = _strict_object(data, RoutingDecision)
    return RoutingDecision(
        router_version=raw["router_version"],
        task_scores=tuple(
            _task_score(item) for item in _array(raw["task_scores"], "task_scores")
        ),
        selected_task_labels=tuple(
            _string_array(raw["selected_task_labels"], "selected_task_labels")
        ),
        selected_roles=tuple(
            _enum(RoleKey, item, "selected_role")
            for item in _array(raw["selected_roles"], "selected_roles")
        ),
        rationale=raw["rationale"],
        confidence=raw["confidence"],
        oracle_routing=raw["oracle_routing"],
        random_routing=raw["random_routing"],
        random_seed=raw["random_seed"],
    )


def _provider_usage(data: Mapping[str, Any]) -> ProviderUsage:
    raw = _strict_object(data, ProviderUsage)
    return ProviderUsage(
        provider=raw["provider"],
        model=raw["model"],
        model_version=raw["model_version"],
        request_count=raw["request_count"],
        input_tokens=raw["input_tokens"],
        output_tokens=raw["output_tokens"],
        total_tokens=raw["total_tokens"],
        latency_ms=raw["latency_ms"],
        retry_count=raw["retry_count"],
        timeout_count=raw["timeout_count"],
        actual_cost=_optional_decimal(raw["actual_cost"], "actual_cost"),
        billing_currency=raw["billing_currency"],
        usage_source=raw["usage_source"],
    )


def _failure_record(data: Mapping[str, Any]) -> FailureRecord:
    raw = _strict_object(data, FailureRecord)
    return FailureRecord(
        stage=_enum(PipelineStage, raw["stage"], "stage"),
        error_code=raw["error_code"],
        redacted_message=raw["redacted_message"],
        severity=_enum(FailureSeverity, raw["severity"], "severity"),
        retryable=raw["retryable"],
        fatal=raw["fatal"],
        role=(
            _enum(RoleKey, raw["role"], "role") if raw["role"] is not None else None
        ),
        provider=raw["provider"],
        timestamp=_datetime(raw["timestamp"], "timestamp"),
        artefact_reference=raw["artefact_reference"],
    )


def _role_execution(data: Mapping[str, Any]) -> RoleExecution:
    raw = _strict_object(data, RoleExecution)
    return RoleExecution(
        execution_id=raw["execution_id"],
        role=_enum(RoleKey, raw["role"], "role"),
        status=_enum(RunStatus, raw["status"], "status"),
        input_evidence_ids=tuple(
            _string_array(raw["input_evidence_ids"], "input_evidence_ids")
        ),
        output_claim_ids=tuple(
            _string_array(raw["output_claim_ids"], "output_claim_ids")
        ),
        started_at=_datetime(raw["started_at"], "started_at"),
        ended_at=_optional_datetime(raw["ended_at"], "ended_at"),
        provider_usage=(
            _provider_usage(raw["provider_usage"])
            if raw["provider_usage"] is not None
            else None
        ),
        failures=tuple(
            _failure_record(item) for item in _array(raw["failures"], "failures")
        ),
        prompt_version=raw["prompt_version"],
        prompt_hash=raw["prompt_hash"],
        model_parameters_hash=raw["model_parameters_hash"],
        attempt_count=raw["attempt_count"],
    )


def _verification_result(data: Mapping[str, Any]) -> VerificationResult:
    raw = _strict_object(data, VerificationResult)
    return VerificationResult(
        verification_id=raw["verification_id"],
        claim_id=raw["claim_id"],
        verdict=_enum(VerificationVerdict, raw["verdict"], "verdict"),
        cited_evidence_ids=tuple(
            _string_array(raw["cited_evidence_ids"], "cited_evidence_ids")
        ),
        confidence=raw["confidence"],
        rationale=raw["rationale"],
        verifier_identity=raw["verifier_identity"],
        verifier_version=raw["verifier_version"],
        blinded_variant=raw["blinded_variant"],
        timestamp=_datetime(raw["timestamp"], "timestamp"),
    )


def _metric_result(data: Mapping[str, Any]) -> MetricResult:
    raw = _strict_object(data, MetricResult)
    return MetricResult(
        metric_name=raw["metric_name"],
        metric_family=_enum(
            MetricFamily, raw["metric_family"], "metric_family"
        ),
        value=_decimal_from_json(raw["value"], "value"),
        unit=raw["unit"],
        applicable_sample_count=raw["applicable_sample_count"],
        numerator=_optional_decimal(raw["numerator"], "numerator"),
        denominator=_optional_decimal(raw["denominator"], "denominator"),
        calculation_version=raw["calculation_version"],
        warnings=tuple(_string_array(raw["warnings"], "warnings")),
    )


def _model_configuration(data: Mapping[str, Any]) -> ModelConfiguration:
    raw = _strict_object(data, ModelConfiguration)
    return ModelConfiguration(
        provider=raw["provider"],
        model=raw["model"],
        model_version=raw["model_version"],
        parameters_hash=raw["parameters_hash"],
    )


def _prompt_reference(data: Mapping[str, Any]) -> PromptReference:
    raw = _strict_object(data, PromptReference)
    return PromptReference(
        role=_enum(RoleKey, raw["role"], "role"),
        prompt_version=raw["prompt_version"],
        prompt_hash=raw["prompt_hash"],
    )


def _artefact_reference(data: Mapping[str, Any]) -> ArtefactReference:
    raw = _strict_object(data, ArtefactReference)
    return ArtefactReference(
        artefact_id=raw["artefact_id"],
        artefact_type=raw["artefact_type"],
        uri=raw["uri"],
        sha256=raw["sha256"],
    )


_CONTRACT_TYPES = {
    DocumentRef,
    EvidenceLocator,
    EvidenceSpan,
    Fact,
    AtomicClaim,
    TaskScore,
    RoutingDecision,
    ProviderUsage,
    FailureRecord,
    RoleExecution,
    VerificationResult,
    MetricResult,
    ModelConfiguration,
    PromptReference,
    ArtefactReference,
    RunManifest,
}
