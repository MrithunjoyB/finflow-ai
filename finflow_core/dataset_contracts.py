"""Strict, immutable contracts for governed benchmark development.

These contracts describe candidate data and human annotations.  They are
deliberately separate from the experiment/run contracts: no object in this
module is a research result and none triggers provider or production runtime
behaviour.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, fields
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple, Type

from .contracts import ContractValidationError
from .enums import DataClassification
from .text_normalization import normalised_text_sha256


SCHEMA_VERSION = "1.0.0"
ANNOTATION_SCHEMA_VERSION = "1.0.0"
CALCULATION_VERSION = "1.0.0"
HARDENED_GOVERNANCE_SCHEMA_VERSION = "2.0.0"
HARDENED_ANNOTATION_SCHEMA_VERSION = "2.0.0"
EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION = "3.0.0"
EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION = "3.0.0"
SUPPORTED_GOVERNANCE_SCHEMA_VERSIONS = (
    SCHEMA_VERSION,
    HARDENED_GOVERNANCE_SCHEMA_VERSION,
    EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION,
)
SUPPORTED_ANNOTATION_SCHEMA_VERSIONS = (
    ANNOTATION_SCHEMA_VERSION,
    HARDENED_ANNOTATION_SCHEMA_VERSION,
    EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION,
)
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
LOCAL_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:[\\/]")
TARGET_USE_ID_PATTERN = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")


class LifecycleClass(str, Enum):
    ENGINEERING_FIXTURE = "engineering_fixture"
    ANNOTATION_CALIBRATION = "annotation_calibration"
    PILOT_BENCHMARK = "pilot_benchmark"
    MAIN_BENCHMARK = "main_benchmark"


class WorkflowState(str, Enum):
    CANDIDATE = "candidate"
    PRIVACY_REVIEWED = "privacy_reviewed"
    ELIGIBLE = "eligible"
    ASSIGNED = "assigned"
    INDEPENDENTLY_ANNOTATED = "independently_annotated"
    DISAGREEMENT_REVIEW = "disagreement_review"
    ADJUDICATED = "adjudicated"
    QUALITY_CHECKED = "quality_checked"
    FROZEN = "frozen"
    EXCLUDED = "excluded"
    WITHDRAWN = "withdrawn"


class EligibilityStatus(str, Enum):
    PENDING = "pending"
    ELIGIBLE = "eligible"
    EXCLUDED = "excluded"
    WITHDRAWN = "withdrawn"


class AnnotationStatus(str, Enum):
    UNASSIGNED = "unassigned"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    QUALITY_CHECKED = "quality_checked"
    FROZEN = "frozen"


class AdjudicationStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ESCALATED = "escalated"


class ConsentStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class ReviewDecision(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class PresenceStatus(str, Enum):
    NONE = "none"
    SUSPECTED = "suspected"
    CONFIRMED = "confirmed"
    UNKNOWN = "unknown"


class RedactionStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    COMPLETED = "completed"
    REJECTED = "rejected"


class AcquisitionStatus(str, Enum):
    PROPOSED = "proposed"
    ACQUIRED = "acquired"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class OwnershipStatus(str, Enum):
    PROJECT_GENERATED = "project_generated"
    PUBLIC_RIGHTSHOLDER = "public_rightsholder"
    THIRD_PARTY_LICENSED = "third_party_licensed"
    PRIVATE_AUTHORISED = "private_authorised"
    UNKNOWN = "unknown"


class EscalationStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    UNRESOLVED = "unresolved"


class FactType(str, Enum):
    MONETARY = "monetary"
    PERCENTAGE = "percentage"
    COUNT = "count"
    DATE = "date"
    TEXT = "text"
    CALCULATED = "calculated"
    UNKNOWN = "unknown"


GROUPING_IDENTITY_FIELDS = (
    "entity_group_id",
    "template_family_id",
    "source_family_id",
    "underlying_record_id",
)
SUPPORTED_BALANCING_FIELDS = {
    "stratum",
    "media_type",
    "source_type",
    "data_classification",
    "entity_group",
    "template_family",
}
SUPPORTED_GROUPING_FIELDS = {
    "document_fingerprint",
    "normalised_text_fingerprint",
    "near_duplicate_text",
    "entity_group_id",
    "template_family_id",
    "source_family_id",
    "underlying_record_id",
    "reporting_period_with_entity",
    "generator_family_id",
    "translation_group_id",
}
REQUIRED_PROTECTED_BALANCING_FIELDS = (
    "stratum",
    "media_type",
    "source_type",
    "data_classification",
    "entity_group",
    "template_family",
)
REQUIRED_PROTECTED_GROUPING_FIELDS = (
    "document_fingerprint",
    "normalised_text_fingerprint",
    "near_duplicate_text",
    "entity_group_id",
    "template_family_id",
    "source_family_id",
    "underlying_record_id",
    "reporting_period_with_entity",
    "generator_family_id",
    "translation_group_id",
)


def _non_blank(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{name} cannot be blank")
    return value


def _optional_text(value: Any, name: str) -> Optional[str]:
    if value is None:
        return None
    return _non_blank(value, name)


def _bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ContractValidationError(f"{name} must be a boolean")
    return value


def _semver(value: Any, name: str) -> str:
    value = _non_blank(value, name)
    if not SEMVER_PATTERN.fullmatch(value):
        raise ContractValidationError(f"{name} must use semantic versioning")
    return value


def _sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ContractValidationError(
            f"{name} must contain exactly 64 lowercase hexadecimal characters"
        )
    return value


def _datetime(value: Any, name: str) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ContractValidationError(f"{name} must be ISO 8601") from exc
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ContractValidationError(f"{name} must be timezone-aware")
    if value.utcoffset() is None:
        raise ContractValidationError(f"{name} must have a UTC offset")
    return value


def _date(value: Any, name: str) -> date:
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError as exc:
            raise ContractValidationError(f"{name} must be an ISO date") from exc
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ContractValidationError(f"{name} must be a date")
    return value


def _optional_date(value: Any, name: str) -> Optional[date]:
    return None if value is None else _date(value, name)


def _decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool):
        raise ContractValidationError(f"{name} must be a finite Decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ContractValidationError(f"{name} must be a finite Decimal") from exc
    if not result.is_finite():
        raise ContractValidationError(f"{name} must be a finite Decimal")
    return result


def _optional_decimal(value: Any, name: str) -> Optional[Decimal]:
    return None if value is None else _decimal(value, name)


def _require_decimal(value: Any, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ContractValidationError(f"{name} must be a finite Decimal")
    return value


def _confidence(value: Any, name: str = "confidence") -> Decimal:
    result = _decimal(value, name)
    if result < 0 or result > 1:
        raise ContractValidationError(f"{name} must be between 0 and 1")
    return result


def _strings(
    value: Any, name: str, *, allow_empty: bool = True
) -> Tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractValidationError(f"{name} must be an ordered array")
    result = tuple(_non_blank(item, name) for item in value)
    if not allow_empty and not result:
        raise ContractValidationError(f"{name} cannot be empty")
    return result


def _strict(data: Any, contract_type: Type[Any]) -> Dict[str, Any]:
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


def _enum(value: Any, enum_type: Type[Enum], name: str) -> Enum:
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(f"{name} has an invalid enum value") from exc


def _no_absolute_local_path(value: Any, name: str = "governance record") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            _no_absolute_local_path(item, str(key))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for item in value:
            _no_absolute_local_path(item, name)
    elif isinstance(value, str):
        lowered = value.lower()
        if (
            value.startswith(("/", "\\\\"))
            or LOCAL_DRIVE_PATTERN.match(value)
            or lowered.startswith("file://")
        ):
            raise ContractValidationError(
                f"{name} cannot contain an absolute local path"
            )


def _unique(values: Sequence[str], name: str) -> None:
    if len(values) != len(set(values)):
        raise ContractValidationError(f"{name} must be unique")


def _normalised_text_sha256(text: str) -> str:
    return normalised_text_sha256(text)


@dataclass(frozen=True)
class SourceProvenance:
    source_id: str
    source_type: str
    source_title: str
    source_organisation: str
    source_reference: Optional[str]
    acquisition_date: date
    source_version: str
    licence_identifier: Optional[str]
    licence_reference: Optional[str]
    ownership_status: OwnershipStatus
    provenance_notes: str
    source_fingerprint: str
    reviewer_id: str
    reviewed_at: datetime
    project_generated_synthetic: bool
    source_family_id: Optional[str]
    permission_to_analyse: bool
    permission_to_redistribute: bool
    permission_to_publish_annotations: bool
    derivative_work_status: str
    citation_requirement: str

    def __post_init__(self) -> None:
        for name in (
            "source_id",
            "source_type",
            "source_title",
            "source_organisation",
            "source_version",
            "provenance_notes",
            "reviewer_id",
            "derivative_work_status",
            "citation_requirement",
        ):
            _non_blank(getattr(self, name), name)
        _optional_text(self.source_family_id, "source_family_id")
        _optional_text(self.source_reference, "source_reference")
        _date(self.acquisition_date, "acquisition_date")
        _datetime(self.reviewed_at, "reviewed_at")
        _sha256(self.source_fingerprint, "source_fingerprint")
        if not isinstance(self.ownership_status, OwnershipStatus):
            raise ContractValidationError("ownership_status must be an OwnershipStatus")
        for name in (
            "project_generated_synthetic",
            "permission_to_analyse",
            "permission_to_redistribute",
            "permission_to_publish_annotations",
        ):
            _bool(getattr(self, name), name)
        if self.project_generated_synthetic:
            if self.ownership_status is not OwnershipStatus.PROJECT_GENERATED:
                raise ContractValidationError(
                    "project-generated synthetic sources require project_generated ownership"
                )
        elif not self.licence_identifier or not self.licence_reference:
            raise ContractValidationError(
                "non-synthetic sources require licence identifier and reference"
            )


@dataclass(frozen=True)
class LifecycleTransition:
    from_lifecycle_class: LifecycleClass
    to_lifecycle_class: LifecycleClass
    reason: str
    actor_id: str
    reviewer_id: str
    timestamp: datetime
    policy_version: str
    supporting_artifact_reference: str
    amendment_id: Optional[str]

    def __post_init__(self) -> None:
        if not isinstance(self.from_lifecycle_class, LifecycleClass):
            raise ContractValidationError(
                "from_lifecycle_class must be a LifecycleClass"
            )
        if not isinstance(self.to_lifecycle_class, LifecycleClass):
            raise ContractValidationError(
                "to_lifecycle_class must be a LifecycleClass"
            )
        for name in (
            "reason",
            "actor_id",
            "reviewer_id",
            "supporting_artifact_reference",
        ):
            _non_blank(getattr(self, name), name)
        _datetime(self.timestamp, "timestamp")
        _semver(self.policy_version, "policy_version")
        _optional_text(self.amendment_id, "amendment_id")
        if self.from_lifecycle_class is self.to_lifecycle_class:
            raise ContractValidationError(
                "lifecycle transitions must change lifecycle class"
            )


@dataclass(frozen=True)
class WorkflowTransitionRecord:
    from_state: WorkflowState
    to_state: WorkflowState
    reason: str
    actor_id: str
    reviewer_id: str
    timestamp: datetime
    policy_version: str
    supporting_artifact_reference: str
    amendment_id: Optional[str]

    def __post_init__(self) -> None:
        if not isinstance(self.from_state, WorkflowState):
            raise ContractValidationError("from_state must be a WorkflowState")
        if not isinstance(self.to_state, WorkflowState):
            raise ContractValidationError("to_state must be a WorkflowState")
        if self.from_state is self.to_state:
            raise ContractValidationError(
                "workflow transitions must change state"
            )
        for name in (
            "reason",
            "actor_id",
            "reviewer_id",
            "supporting_artifact_reference",
        ):
            _non_blank(getattr(self, name), name)
        _datetime(self.timestamp, "timestamp")
        _semver(self.policy_version, "policy_version")
        _optional_text(self.amendment_id, "amendment_id")


@dataclass(frozen=True)
class ConsentRecord:
    consent_required: bool
    consent_status: ConsentStatus
    consent_scope: str
    consent_authority: str
    permitted_research_uses: Tuple[str, ...]
    prohibited_uses: Tuple[str, ...]
    expiration_date: Optional[date]
    evidence_reference: Optional[str]
    reviewer_id: str
    reviewed_at: datetime

    def __post_init__(self) -> None:
        _bool(self.consent_required, "consent_required")
        if not isinstance(self.consent_status, ConsentStatus):
            raise ContractValidationError("consent_status must be a ConsentStatus")
        for name in ("consent_scope", "consent_authority", "reviewer_id"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.permitted_research_uses, tuple):
            object.__setattr__(
                self,
                "permitted_research_uses",
                _strings(self.permitted_research_uses, "permitted_research_uses"),
            )
        if not isinstance(self.prohibited_uses, tuple):
            object.__setattr__(
                self, "prohibited_uses", _strings(self.prohibited_uses, "prohibited_uses")
            )
        _optional_text(self.evidence_reference, "evidence_reference")
        _optional_date(self.expiration_date, "expiration_date")
        _datetime(self.reviewed_at, "reviewed_at")
        if self.consent_required:
            if self.consent_status is ConsentStatus.NOT_REQUIRED:
                raise ContractValidationError(
                    "required consent cannot have not_required status"
                )
            if self.consent_status is ConsentStatus.GRANTED:
                if not self.permitted_research_uses or not self.evidence_reference:
                    raise ContractValidationError(
                        "granted consent requires permitted uses and an evidence reference"
                    )
        elif self.consent_status is not ConsentStatus.NOT_REQUIRED:
            raise ContractValidationError(
                "consent that is not required must use not_required status"
            )


@dataclass(frozen=True)
class PrivacyException:
    exception_id: str
    authority: str
    rationale: str
    reviewer_id: str
    approved_at: datetime
    policy_version: str
    provider_processing_approved: bool

    def __post_init__(self) -> None:
        for name in (
            "exception_id",
            "authority",
            "rationale",
            "reviewer_id",
        ):
            _non_blank(getattr(self, name), name)
        _datetime(self.approved_at, "approved_at")
        _semver(self.policy_version, "policy_version")
        _bool(
            self.provider_processing_approved,
            "provider_processing_approved",
        )


@dataclass(frozen=True)
class PrivacyReview:
    data_classification: DataClassification
    pii_presence: PresenceStatus
    sensitive_financial_information_presence: PresenceStatus
    redaction_required: bool
    redaction_status: RedactionStatus
    provider_processing_permission: bool
    retention_policy: str
    deletion_deadline: Optional[date]
    reviewer_id: str
    decision: ReviewDecision
    rationale: str
    reviewed_at: datetime
    screening_flags: Tuple[str, ...]
    human_review_completed: bool
    approved_exception: Optional[PrivacyException] = None

    def __post_init__(self) -> None:
        if not isinstance(self.data_classification, DataClassification):
            raise ContractValidationError(
                "data_classification must be a DataClassification"
            )
        if not isinstance(self.pii_presence, PresenceStatus):
            raise ContractValidationError("pii_presence must be a PresenceStatus")
        if not isinstance(
            self.sensitive_financial_information_presence, PresenceStatus
        ):
            raise ContractValidationError(
                "sensitive_financial_information_presence must be a PresenceStatus"
            )
        if not isinstance(self.redaction_status, RedactionStatus):
            raise ContractValidationError("redaction_status must be a RedactionStatus")
        if not isinstance(self.decision, ReviewDecision):
            raise ContractValidationError("decision must be a ReviewDecision")
        for name in (
            "redaction_required",
            "provider_processing_permission",
            "human_review_completed",
        ):
            _bool(getattr(self, name), name)
        for name in ("retention_policy", "reviewer_id", "rationale"):
            _non_blank(getattr(self, name), name)
        _optional_date(self.deletion_deadline, "deletion_deadline")
        _datetime(self.reviewed_at, "reviewed_at")
        if not isinstance(self.screening_flags, tuple):
            object.__setattr__(
                self,
                "screening_flags",
                _strings(self.screening_flags, "screening_flags"),
            )
        if (
            self.approved_exception is not None
            and not isinstance(self.approved_exception, PrivacyException)
        ):
            raise ContractValidationError(
                "approved_exception must be a PrivacyException"
            )
        if self.redaction_required and self.redaction_status is RedactionStatus.NOT_REQUIRED:
            raise ContractValidationError(
                "redaction-required records cannot use not_required status"
            )
        if not self.redaction_required and self.redaction_status is not RedactionStatus.NOT_REQUIRED:
            raise ContractValidationError(
                "records without a redaction requirement must use not_required status"
            )
        if (
            self.data_classification is not DataClassification.SYNTHETIC
            and self.decision is ReviewDecision.APPROVED
            and not self.human_review_completed
        ):
            raise ContractValidationError(
                "non-synthetic approval requires completed human privacy review"
            )
        sensitive = (
            self.pii_presence in (PresenceStatus.SUSPECTED, PresenceStatus.CONFIRMED)
            or self.sensitive_financial_information_presence
            in (PresenceStatus.SUSPECTED, PresenceStatus.CONFIRMED)
        )
        if (
            sensitive
            and self.decision is ReviewDecision.APPROVED
            and not (
                self.redaction_required
                and self.redaction_status is RedactionStatus.COMPLETED
            )
            and self.approved_exception is None
        ):
            raise ContractValidationError(
                "suspected or confirmed sensitive content requires completed "
                "redaction or a formally approved exception"
            )
        if self.provider_processing_permission:
            if self.decision is not ReviewDecision.APPROVED:
                raise ContractValidationError(
                    "provider processing requires an approved privacy decision"
                )
            if not self.human_review_completed:
                raise ContractValidationError(
                    "provider processing requires completed human privacy review"
                )
            if sensitive and not (
                (
                    self.redaction_required
                    and self.redaction_status is RedactionStatus.COMPLETED
                )
                or (
                    self.approved_exception is not None
                    and self.approved_exception.provider_processing_approved
                )
            ):
                raise ContractValidationError(
                    "provider processing permission conflicts with privacy status"
                )


@dataclass(frozen=True)
class CandidateDatasetRecord:
    candidate_id: str
    lifecycle_class: LifecycleClass
    origin_lifecycle_class: LifecycleClass
    proposed_stratum: str
    source_provenance: SourceProvenance
    consent_record: ConsentRecord
    privacy_review: PrivacyReview
    document_fingerprint: str
    normalised_text_fingerprint: str
    entity_group_id: Optional[str]
    template_family_id: Optional[str]
    underlying_record_id: Optional[str]
    generator_family_id: Optional[str]
    translation_group_id: Optional[str]
    reporting_period: Optional[str]
    language: str
    media_type: str
    screening_text: Optional[str]
    eligibility_status: EligibilityStatus
    exclusion_reasons: Tuple[str, ...]
    acquisition_status: AcquisitionStatus
    annotation_status: AnnotationStatus
    adjudication_status: AdjudicationStatus
    split_eligibility: bool
    workflow_state: WorkflowState
    workflow_history: Tuple[WorkflowState, ...]
    lifecycle_transitions: Tuple[LifecycleTransition, ...] = field(
        default_factory=tuple
    )
    workflow_transition_records: Tuple[WorkflowTransitionRecord, ...] = field(
        default_factory=tuple
    )
    unresolved_grouping_fields: Tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        for name in (
            "candidate_id",
            "proposed_stratum",
            "language",
            "media_type",
        ):
            _non_blank(getattr(self, name), name)
        for name in (
            "entity_group_id",
            "template_family_id",
            "underlying_record_id",
            "generator_family_id",
            "translation_group_id",
            "reporting_period",
            "screening_text",
        ):
            _optional_text(getattr(self, name), name)
        _sha256(self.document_fingerprint, "document_fingerprint")
        _sha256(self.normalised_text_fingerprint, "normalised_text_fingerprint")
        for name, expected in (
            ("lifecycle_class", LifecycleClass),
            ("origin_lifecycle_class", LifecycleClass),
            ("eligibility_status", EligibilityStatus),
            ("acquisition_status", AcquisitionStatus),
            ("annotation_status", AnnotationStatus),
            ("adjudication_status", AdjudicationStatus),
            ("workflow_state", WorkflowState),
        ):
            if not isinstance(getattr(self, name), expected):
                raise ContractValidationError(f"{name} must be a {expected.__name__}")
        if not isinstance(self.source_provenance, SourceProvenance):
            raise ContractValidationError(
                "source_provenance must be a SourceProvenance"
            )
        if not isinstance(self.consent_record, ConsentRecord):
            raise ContractValidationError("consent_record must be a ConsentRecord")
        if not isinstance(self.privacy_review, PrivacyReview):
            raise ContractValidationError("privacy_review must be a PrivacyReview")
        if not isinstance(self.exclusion_reasons, tuple):
            object.__setattr__(
                self,
                "exclusion_reasons",
                _strings(self.exclusion_reasons, "exclusion_reasons"),
            )
        if not isinstance(self.workflow_history, tuple):
            object.__setattr__(self, "workflow_history", tuple(self.workflow_history))
        if not self.workflow_history or any(
            not isinstance(item, WorkflowState) for item in self.workflow_history
        ):
            raise ContractValidationError(
                "workflow_history must contain at least one WorkflowState"
            )
        _bool(self.split_eligibility, "split_eligibility")
        for name, expected in (
            ("lifecycle_transitions", LifecycleTransition),
            ("workflow_transition_records", WorkflowTransitionRecord),
        ):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                object.__setattr__(self, name, tuple(value))
                value = getattr(self, name)
            if any(not isinstance(item, expected) for item in value):
                raise ContractValidationError(
                    f"{name} must contain {expected.__name__} values"
                )
        if not isinstance(self.unresolved_grouping_fields, tuple):
            object.__setattr__(
                self,
                "unresolved_grouping_fields",
                _strings(
                    self.unresolved_grouping_fields,
                    "unresolved_grouping_fields",
                ),
            )
        unsupported_unresolved = set(self.unresolved_grouping_fields) - set(
            GROUPING_IDENTITY_FIELDS
        )
        if unsupported_unresolved:
            raise ContractValidationError(
                "unresolved_grouping_fields contains unsupported fields"
            )
        grouping_values = {
            "entity_group_id": self.entity_group_id,
            "template_family_id": self.template_family_id,
            "source_family_id": self.source_provenance.source_family_id,
            "underlying_record_id": self.underlying_record_id,
        }
        for name, value in grouping_values.items():
            unresolved = name in self.unresolved_grouping_fields
            if value is not None and unresolved:
                raise ContractValidationError(
                    f"{name} cannot be both known and explicitly unresolved"
                )
        if self.workflow_history[-1] is not self.workflow_state:
            raise ContractValidationError(
                "workflow_history must end at the current workflow_state"
            )
        validate_lifecycle_integrity(
            self.origin_lifecycle_class,
            self.lifecycle_class,
            self.lifecycle_transitions,
        )
        if self.workflow_transition_records:
            transition_pairs = tuple(
                (item.from_state, item.to_state)
                for item in self.workflow_transition_records
            )
            expected_pairs = tuple(zip(self.workflow_history, self.workflow_history[1:]))
            if transition_pairs != expected_pairs:
                raise ContractValidationError(
                    "workflow transition records must exactly match workflow history"
                )
            timestamps = tuple(
                item.timestamp for item in self.workflow_transition_records
            )
            if timestamps != tuple(sorted(timestamps)):
                raise ContractValidationError(
                    "workflow transition timestamps must be chronological"
                )
        validate_record_state_reconciliation(self)
        private = self.privacy_review.data_classification in (
            DataClassification.PRIVATE_CONSENTED,
            DataClassification.RESTRICTED,
        )
        if private and self.eligibility_status is EligibilityStatus.ELIGIBLE:
            if (
                not self.consent_record.consent_required
                or self.consent_record.consent_status is not ConsentStatus.GRANTED
                or self.privacy_review.decision is not ReviewDecision.APPROVED
            ):
                raise ContractValidationError(
                    "private data cannot be eligible without explicit consent and privacy approval"
                )
        if (
            self.privacy_review.redaction_required
            and self.privacy_review.redaction_status is not RedactionStatus.COMPLETED
            and self.privacy_review.approved_exception is None
            and self.eligibility_status is EligibilityStatus.ELIGIBLE
        ):
            raise ContractValidationError(
                "redaction-required records cannot be eligible before completion"
            )
        if self.eligibility_status in (
            EligibilityStatus.EXCLUDED,
            EligibilityStatus.WITHDRAWN,
        ):
            if self.split_eligibility:
                raise ContractValidationError(
                    "excluded or withdrawn records cannot be split eligible"
                )
            if not self.exclusion_reasons:
                raise ContractValidationError(
                    "excluded or withdrawn records require a recorded reason"
                )
        if self.split_eligibility:
            if self.eligibility_status is not EligibilityStatus.ELIGIBLE:
                raise ContractValidationError(
                    "split-eligible records must be eligible"
                )
            if not self.source_provenance.permission_to_analyse:
                raise ContractValidationError(
                    "split-eligible records require permission to analyse"
                )
            if self.privacy_review.decision is not ReviewDecision.APPROVED:
                raise ContractValidationError(
                    "split-eligible records require privacy approval"
                )
            if self.acquisition_status is not AcquisitionStatus.ACQUIRED:
                raise ContractValidationError(
                    "split-eligible records must be acquired"
                )
        if (
            self.privacy_review.data_classification is DataClassification.SYNTHETIC
        ) != self.source_provenance.project_generated_synthetic:
            raise ContractValidationError(
                "synthetic classification and source provenance must agree"
            )
        if (
            self.screening_text is not None
            and _normalised_text_sha256(self.screening_text)
            != self.normalised_text_fingerprint
        ):
            raise ContractValidationError(
                "normalised_text_fingerprint does not match deterministic screening text"
            )

    @property
    def related_group_ids(self) -> Tuple[str, ...]:
        values = []
        for prefix, value in (
            ("entity", self.entity_group_id),
            ("template", self.template_family_id),
            ("source", self.source_provenance.source_family_id),
            ("underlying", self.underlying_record_id),
        ):
            if value is not None:
                values.append(f"{prefix}:{value}")
        if self.generator_family_id:
            values.append(f"generator:{self.generator_family_id}")
        if self.translation_group_id:
            values.append(f"translation:{self.translation_group_id}")
        if self.reporting_period and self.entity_group_id is not None:
            values.append(
                f"period:{self.entity_group_id}:{self.reporting_period}"
            )
        return tuple(values)


@dataclass(frozen=True)
class GovernanceRegistry:
    schema_version: str
    dataset_name: str
    dataset_version: str
    status: str
    lifecycle_classes: Tuple[LifecycleClass, ...]
    created_at: datetime
    intended_uses: Tuple[str, ...]
    prohibited_uses: Tuple[str, ...]
    maintainer_role: str
    annotation_process: str
    adjudication_process: str
    retention_policy: str
    access_restrictions: Tuple[str, ...]
    redistribution_restrictions: Tuple[str, ...]
    limitations: Tuple[str, ...]
    known_biases: Tuple[str, ...]
    unresolved_fields: Tuple[str, ...]
    version_history: Tuple[str, ...]
    records: Tuple[CandidateDatasetRecord, ...]

    def __post_init__(self) -> None:
        _semver(self.schema_version, "schema_version")
        if self.schema_version not in SUPPORTED_GOVERNANCE_SCHEMA_VERSIONS:
            raise ContractValidationError("unsupported governance schema_version")
        _semver(self.dataset_version, "dataset_version")
        for name in (
            "dataset_name",
            "status",
            "maintainer_role",
            "annotation_process",
            "adjudication_process",
            "retention_policy",
        ):
            _non_blank(getattr(self, name), name)
        if (
            self.schema_version == SCHEMA_VERSION
            and self.status != "development"
        ):
            raise ContractValidationError(
                "Phase 1C governance registries must have development status"
            )
        if (
            self.schema_version
            in (
                HARDENED_GOVERNANCE_SCHEMA_VERSION,
                EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION,
            )
            and self.status not in ("development", "frozen", "released")
        ):
            raise ContractValidationError(
                "hardened governance status must be development, frozen, or released"
            )
        for name in (
            "intended_uses",
            "prohibited_uses",
            "access_restrictions",
            "redistribution_restrictions",
            "limitations",
            "known_biases",
            "unresolved_fields",
            "version_history",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        if not isinstance(self.lifecycle_classes, tuple):
            object.__setattr__(
                self, "lifecycle_classes", tuple(self.lifecycle_classes)
            )
        if any(
            not isinstance(item, LifecycleClass)
            for item in self.lifecycle_classes
        ):
            raise ContractValidationError(
                "lifecycle_classes must contain LifecycleClass values"
            )
        if not isinstance(self.records, tuple):
            object.__setattr__(self, "records", tuple(self.records))
        if any(not isinstance(item, CandidateDatasetRecord) for item in self.records):
            raise ContractValidationError(
                "records must contain CandidateDatasetRecord values"
            )
        _unique([item.candidate_id for item in self.records], "candidate IDs")
        actual_classes = {item.lifecycle_class for item in self.records}
        if actual_classes - set(self.lifecycle_classes):
            raise ContractValidationError(
                "registry lifecycle_classes must cover every record"
            )
        if self.schema_version == HARDENED_GOVERNANCE_SCHEMA_VERSION:
            for record in self.records:
                if len(record.workflow_history) > 1 and not (
                    record.workflow_transition_records
                ):
                    raise ContractValidationError(
                        "hardened governance records require documented workflow transitions"
                    )
        if self.schema_version in (
            SCHEMA_VERSION,
            HARDENED_GOVERNANCE_SCHEMA_VERSION,
        ):
            for record in self.records:
                _validate_legacy_lifecycle_policy(record)
        if self.schema_version == EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION:
            target_use_values = self.intended_uses + self.prohibited_uses
            for record in self.records:
                target_use_values += (
                    record.consent_record.permitted_research_uses
                    + record.consent_record.prohibited_uses
                )
            if any(
                not TARGET_USE_ID_PATTERN.fullmatch(value)
                for value in target_use_values
            ):
                raise ContractValidationError(
                    "evidence-bound target uses must be canonical identifiers"
                )
            for record in self.records:
                if len(record.workflow_history) > 1 and not (
                    record.workflow_transition_records
                ):
                    raise ContractValidationError(
                        "evidence-bound governance records require documented workflow transitions"
                    )
        else:
            for record in self.records:
                validate_workflow_history(record.workflow_history)


@dataclass(frozen=True)
class AnnotationAssignment:
    assignment_id: str
    record_id: str
    annotation_schema_version: str
    annotator_id: str
    assigned_at: datetime
    completed_at: Optional[datetime]
    blind: bool
    annotation_status: AnnotationStatus
    quality_control_flags: Tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("assignment_id", "record_id", "annotator_id"):
            _non_blank(getattr(self, name), name)
        _semver(self.annotation_schema_version, "annotation_schema_version")
        if self.annotation_schema_version not in SUPPORTED_ANNOTATION_SCHEMA_VERSIONS:
            raise ContractValidationError("annotation schema version mismatch")
        _bool(self.blind, "blind")
        if not isinstance(self.annotation_status, AnnotationStatus):
            raise ContractValidationError(
                "annotation_status must be an AnnotationStatus"
            )
        if not isinstance(self.quality_control_flags, tuple):
            object.__setattr__(
                self,
                "quality_control_flags",
                _strings(self.quality_control_flags, "quality_control_flags"),
            )
        if (
            self.annotation_status
            in (
                AnnotationStatus.COMPLETED,
                AnnotationStatus.QUALITY_CHECKED,
                AnnotationStatus.FROZEN,
            )
            and self.completed_at is None
        ):
            raise ContractValidationError(
                "completed annotation assignments require completed_at"
            )
        _datetime(self.assigned_at, "assigned_at")
        if self.completed_at is not None:
            _datetime(self.completed_at, "completed_at")
            if self.completed_at < self.assigned_at:
                raise ContractValidationError(
                    "completed_at cannot precede assigned_at"
                )


@dataclass(frozen=True)
class EvidenceReference:
    evidence_id: str
    document_id: str
    source_reference: str
    locator: str
    source_excerpt: str
    verification_method: str
    verified_by: str

    def __post_init__(self) -> None:
        for name in (
            "evidence_id",
            "document_id",
            "source_reference",
            "locator",
            "source_excerpt",
            "verification_method",
            "verified_by",
        ):
            _non_blank(getattr(self, name), name)
        if self.verification_method == "model_only":
            raise ContractValidationError(
                "canonical evidence cannot rely on model-only verification"
            )


@dataclass(frozen=True)
class CanonicalFact:
    fact_id: str
    fact_type: FactType
    label: str
    raw_value: str
    numeric_value: Optional[Decimal]
    unit: Optional[str]
    currency: Optional[str]
    period_or_date: Optional[str]
    evidence_ids: Tuple[str, ...]
    derivation_formula: Optional[str]
    source_fact_ids: Tuple[str, ...]
    verification_method: str

    def __post_init__(self) -> None:
        for name in ("fact_id", "label", "raw_value", "verification_method"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.fact_type, FactType):
            raise ContractValidationError("fact_type must be a FactType")
        for name in ("unit", "currency", "period_or_date", "derivation_formula"):
            _optional_text(getattr(self, name), name)
        if not isinstance(self.evidence_ids, tuple):
            object.__setattr__(
                self, "evidence_ids", _strings(self.evidence_ids, "evidence_ids")
            )
        if not isinstance(self.source_fact_ids, tuple):
            object.__setattr__(
                self,
                "source_fact_ids",
                _strings(self.source_fact_ids, "source_fact_ids"),
            )
        if not self.evidence_ids:
            raise ContractValidationError("canonical facts require source evidence")
        if self.numeric_value is not None:
            _require_decimal(self.numeric_value, "numeric_value")
        if self.fact_type in (
            FactType.MONETARY,
            FactType.PERCENTAGE,
            FactType.COUNT,
            FactType.CALCULATED,
        ) and self.numeric_value is None:
            raise ContractValidationError("numeric fact types require numeric_value")
        if self.fact_type is FactType.MONETARY and self.currency is None:
            raise ContractValidationError(
                "monetary currency must be explicit and cannot be inferred from locale"
            )
        if self.fact_type is FactType.CALCULATED and (
            not self.derivation_formula or not self.source_fact_ids
        ):
            raise ContractValidationError(
                "calculated facts require a formula and source fact IDs"
            )
        if self.verification_method == "model_only":
            raise ContractValidationError(
                "canonical facts cannot rely on model-only verification"
            )


@dataclass(frozen=True)
class ExpectedCalculation:
    calculation_id: str
    label: str
    derivation_formula: str
    source_fact_ids: Tuple[str, ...]
    expected_value: Decimal
    absolute_tolerance: Decimal
    relative_tolerance: Decimal
    unit: Optional[str]
    currency: Optional[str]

    def __post_init__(self) -> None:
        for name in ("calculation_id", "label", "derivation_formula"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.source_fact_ids, tuple):
            object.__setattr__(
                self,
                "source_fact_ids",
                _strings(self.source_fact_ids, "source_fact_ids", allow_empty=False),
            )
        if not self.source_fact_ids:
            raise ContractValidationError("calculations require source fact IDs")
        _require_decimal(self.expected_value, "expected_value")
        _require_decimal(self.absolute_tolerance, "absolute_tolerance")
        _require_decimal(self.relative_tolerance, "relative_tolerance")
        if self.absolute_tolerance < 0 or self.relative_tolerance < 0:
            raise ContractValidationError("numeric tolerances cannot be negative")
        _optional_text(self.unit, "unit")
        _optional_text(self.currency, "currency")


@dataclass(frozen=True)
class ExpectedWarning:
    warning_id: str
    condition: str
    severity: str
    evidence_ids: Tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("warning_id", "condition", "severity"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.evidence_ids, tuple):
            object.__setattr__(
                self, "evidence_ids", _strings(self.evidence_ids, "evidence_ids")
            )


@dataclass(frozen=True)
class LinkedGovernanceReference:
    reference_id: str
    description: str
    evidence_ids: Tuple[str, ...]
    fact_ids: Tuple[str, ...]
    calculation_ids: Tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("reference_id", "description"):
            _non_blank(getattr(self, name), name)
        for name in ("evidence_ids", "fact_ids", "calculation_ids"):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self,
                    name,
                    _strings(getattr(self, name), name),
                )
        if not (self.evidence_ids or self.fact_ids or self.calculation_ids):
            raise ContractValidationError(
                "linked governance references require evidence, facts, or calculations"
            )


@dataclass(frozen=True)
class AnnotationRecord:
    annotation_id: str
    assignment_id: str
    record_id: str
    annotation_schema_version: str
    annotator_id: str
    task_stratum: str
    document_type: str
    canonical_facts: Tuple[CanonicalFact, ...]
    evidence_references: Tuple[EvidenceReference, ...]
    expected_calculations: Tuple[ExpectedCalculation, ...]
    expected_warnings: Tuple[ExpectedWarning, ...]
    material_risks: Tuple[str, ...]
    ambiguity_notes: Tuple[str, ...]
    prohibited_unsupported_conclusions: Tuple[str, ...]
    acceptable_response_variations: Tuple[str, ...]
    annotation_confidence: Decimal
    reviewer_notes: Tuple[str, ...]
    source_verified: bool
    completed_at: datetime
    material_risk_references: Tuple[LinkedGovernanceReference, ...] = field(
        default_factory=tuple
    )
    unsupported_conclusion_boundaries: Tuple[
        LinkedGovernanceReference, ...
    ] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        for name in (
            "annotation_id",
            "assignment_id",
            "record_id",
            "annotator_id",
            "task_stratum",
            "document_type",
        ):
            _non_blank(getattr(self, name), name)
        _semver(self.annotation_schema_version, "annotation_schema_version")
        if self.annotation_schema_version not in SUPPORTED_ANNOTATION_SCHEMA_VERSIONS:
            raise ContractValidationError("annotation schema version mismatch")
        for name, expected in (
            ("canonical_facts", CanonicalFact),
            ("evidence_references", EvidenceReference),
            ("expected_calculations", ExpectedCalculation),
            ("expected_warnings", ExpectedWarning),
        ):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                object.__setattr__(self, name, tuple(value))
                value = getattr(self, name)
            if any(not isinstance(item, expected) for item in value):
                raise ContractValidationError(
                    f"{name} must contain {expected.__name__} values"
                )
        for name in (
            "material_risks",
            "ambiguity_notes",
            "prohibited_unsupported_conclusions",
            "acceptable_response_variations",
            "reviewer_notes",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        if not self.prohibited_unsupported_conclusions:
            raise ContractValidationError(
                "annotations require prohibited unsupported conclusion boundaries"
            )
        _bool(self.source_verified, "source_verified")
        if not self.source_verified:
            raise ContractValidationError(
                "canonical annotations require deterministic or human source verification"
            )
        _require_decimal(self.annotation_confidence, "annotation_confidence")
        _confidence(self.annotation_confidence, "annotation_confidence")
        _datetime(self.completed_at, "completed_at")
        for name in (
            "material_risk_references",
            "unsupported_conclusion_boundaries",
        ):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                object.__setattr__(self, name, tuple(value))
                value = getattr(self, name)
            if any(
                not isinstance(item, LinkedGovernanceReference) for item in value
            ):
                raise ContractValidationError(
                    f"{name} must contain LinkedGovernanceReference values"
                )
        validate_annotation_references(self)


@dataclass(frozen=True)
class AdjudicatedFieldResolution:
    field_name: str
    selected_annotation_id: str

    def __post_init__(self) -> None:
        _non_blank(self.field_name, "field_name")
        _non_blank(self.selected_annotation_id, "selected_annotation_id")


@dataclass(frozen=True)
class AdjudicationRecord:
    record_id: str
    disputed_fields: Tuple[str, ...]
    independent_annotation_ids: Tuple[str, ...]
    resolution: str
    resolution_rationale: str
    adjudicator_id: str
    escalation_status: EscalationStatus
    confidence: Decimal
    timestamp: datetime
    adjudication_id: Optional[str] = None
    annotation_schema_version: Optional[str] = None
    resolved_fields: Tuple[str, ...] = field(default_factory=tuple)
    field_resolutions: Tuple[AdjudicatedFieldResolution, ...] = field(
        default_factory=tuple
    )

    def __post_init__(self) -> None:
        _non_blank(self.record_id, "record_id")
        for name in ("disputed_fields", "independent_annotation_ids"):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self,
                    name,
                    _strings(getattr(self, name), name, allow_empty=False),
                )
        if len(self.independent_annotation_ids) < 2:
            raise ContractValidationError(
                "adjudication requires at least two independent annotations"
            )
        for name in ("resolution", "resolution_rationale", "adjudicator_id"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.escalation_status, EscalationStatus):
            raise ContractValidationError(
                "escalation_status must be an EscalationStatus"
            )
        if self.escalation_status is EscalationStatus.UNRESOLVED:
            raise ContractValidationError(
                "unresolved adjudication cannot be finalised"
            )
        _require_decimal(self.confidence, "confidence")
        _confidence(self.confidence)
        _datetime(self.timestamp, "timestamp")
        _optional_text(self.adjudication_id, "adjudication_id")
        if self.annotation_schema_version is not None:
            _semver(
                self.annotation_schema_version,
                "annotation_schema_version",
            )
            if (
                self.annotation_schema_version
                not in SUPPORTED_ANNOTATION_SCHEMA_VERSIONS
            ):
                raise ContractValidationError(
                    "annotation schema version mismatch"
                )
        if not isinstance(self.resolved_fields, tuple):
            object.__setattr__(
                self,
                "resolved_fields",
                _strings(
                    self.resolved_fields,
                    "resolved_fields",
                    allow_empty=True,
                ),
            )
        if self.resolved_fields and set(self.resolved_fields) != set(
            self.disputed_fields
        ):
            raise ContractValidationError(
                "adjudication resolved fields must exactly match disputed fields"
            )
        if not isinstance(self.field_resolutions, tuple):
            object.__setattr__(
                self,
                "field_resolutions",
                tuple(self.field_resolutions),
            )
        if any(
            not isinstance(item, AdjudicatedFieldResolution)
            for item in self.field_resolutions
        ):
            raise ContractValidationError(
                "field_resolutions must contain typed adjudication resolutions"
            )
        _unique(
            [item.field_name for item in self.field_resolutions],
            "adjudication field resolutions",
        )
        if self.field_resolutions and {
            item.field_name for item in self.field_resolutions
        } != set(self.resolved_fields):
            raise ContractValidationError(
                "adjudication field resolutions must exactly cover resolved fields"
            )


@dataclass(frozen=True)
class AgreementMetric:
    metric: str
    applicable_field: str
    sample_count: int
    value: Optional[Decimal]
    exclusions: Tuple[str, ...]
    warnings: Tuple[str, ...]
    calculation_version: str

    def __post_init__(self) -> None:
        _non_blank(self.metric, "metric")
        _non_blank(self.applicable_field, "applicable_field")
        if isinstance(self.sample_count, bool) or self.sample_count < 0:
            raise ContractValidationError("sample_count cannot be negative")
        for name in ("exclusions", "warnings"):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        _semver(self.calculation_version, "calculation_version")
        if self.value is not None:
            _require_decimal(self.value, "value")


@dataclass(frozen=True)
class GoldAnnotation:
    record_id: str
    task_stratum: str
    canonical_facts: Tuple[CanonicalFact, ...]
    evidence_references: Tuple[EvidenceReference, ...]
    expected_calculations: Tuple[ExpectedCalculation, ...]
    expected_warnings: Tuple[ExpectedWarning, ...]
    material_risks: Tuple[str, ...]
    acceptable_answer_boundaries: Tuple[str, ...]
    prohibited_unsupported_conclusions: Tuple[str, ...]
    ambiguity_notes: Tuple[str, ...]
    annotation_version: str
    annotator_ids: Tuple[str, ...]
    adjudication_status: AdjudicationStatus
    final_adjudicator_id: Optional[str]
    agreement_metrics: Tuple[AgreementMetric, ...]
    finalisation_timestamp: datetime
    quality_checked: bool
    adjudication_rationale: Optional[str]
    material_risk_references: Tuple[LinkedGovernanceReference, ...] = field(
        default_factory=tuple
    )
    unsupported_conclusion_boundaries: Tuple[
        LinkedGovernanceReference, ...
    ] = field(default_factory=tuple)
    adjudication_id: Optional[str] = None
    adjudication_digest: Optional[str] = None
    resolved_fields: Tuple[str, ...] = field(default_factory=tuple)
    document_type: Optional[str] = None

    def __post_init__(self) -> None:
        for name in ("record_id", "task_stratum"):
            _non_blank(getattr(self, name), name)
        _semver(self.annotation_version, "annotation_version")
        for name in (
            "canonical_facts",
            "evidence_references",
            "expected_calculations",
            "expected_warnings",
            "agreement_metrics",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(self, name, tuple(getattr(self, name)))
        for name in (
            "material_risks",
            "acceptable_answer_boundaries",
            "prohibited_unsupported_conclusions",
            "ambiguity_notes",
            "annotator_ids",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        if len(set(self.annotator_ids)) < 2:
            raise ContractValidationError(
                "final gold annotations require two independent annotator IDs"
            )
        if not isinstance(self.adjudication_status, AdjudicationStatus):
            raise ContractValidationError(
                "adjudication_status must be an AdjudicationStatus"
            )
        _bool(self.quality_checked, "quality_checked")
        if not self.quality_checked:
            raise ContractValidationError(
                "gold annotation finalisation requires quality control"
            )
        if self.adjudication_status is AdjudicationStatus.COMPLETED:
            if not self.final_adjudicator_id or not self.adjudication_rationale:
                raise ContractValidationError(
                    "adjudicated gold annotations require adjudicator and rationale"
                )
        if (
            self.final_adjudicator_id is not None
            and self.final_adjudicator_id in self.annotator_ids
        ):
            raise ContractValidationError(
                "adjudicator must be independent from annotators"
            )
        _optional_text(self.final_adjudicator_id, "final_adjudicator_id")
        _optional_text(self.adjudication_rationale, "adjudication_rationale")
        _optional_text(self.adjudication_id, "adjudication_id")
        _optional_text(self.document_type, "document_type")
        if self.adjudication_digest is not None:
            _sha256(self.adjudication_digest, "adjudication_digest")
        if not isinstance(self.resolved_fields, tuple):
            object.__setattr__(
                self,
                "resolved_fields",
                _strings(
                    self.resolved_fields,
                    "resolved_fields",
                    allow_empty=True,
                ),
            )
        _datetime(self.finalisation_timestamp, "finalisation_timestamp")
        if not self.acceptable_answer_boundaries:
            raise ContractValidationError(
                "gold annotations require acceptable-answer boundaries"
            )
        if not self.prohibited_unsupported_conclusions:
            raise ContractValidationError(
                "gold annotations require unsupported-conclusion boundaries"
            )
        for name in (
            "material_risk_references",
            "unsupported_conclusion_boundaries",
        ):
            value = getattr(self, name)
            if not isinstance(value, tuple):
                object.__setattr__(self, name, tuple(value))
                value = getattr(self, name)
            if any(
                not isinstance(item, LinkedGovernanceReference) for item in value
            ):
                raise ContractValidationError(
                    f"{name} must contain LinkedGovernanceReference values"
                )
        validate_annotation_references(self)


def validate_annotation_references(
    annotation: Any,
    *,
    require_hardened_boundaries: bool = False,
) -> None:
    """Resolve every evidence, fact, calculation, warning, risk, and boundary link."""
    evidence_ids = [item.evidence_id for item in annotation.evidence_references]
    fact_ids = [item.fact_id for item in annotation.canonical_facts]
    calculation_ids = [
        item.calculation_id for item in annotation.expected_calculations
    ]
    warning_ids = [item.warning_id for item in annotation.expected_warnings]
    _unique(evidence_ids, "evidence IDs")
    _unique(fact_ids, "fact IDs")
    _unique(calculation_ids, "calculation IDs")
    _unique(warning_ids, "warning IDs")
    evidence_set = set(evidence_ids)
    fact_set = set(fact_ids)
    calculation_set = set(calculation_ids)
    for fact in annotation.canonical_facts:
        missing_evidence = set(fact.evidence_ids) - evidence_set
        if missing_evidence:
            raise ContractValidationError(
                "canonical fact evidence IDs must resolve within the annotation"
            )
        missing_sources = set(fact.source_fact_ids) - fact_set
        if missing_sources:
            raise ContractValidationError(
                "canonical fact source fact IDs must resolve within the annotation"
            )
        if fact.fact_id in fact.source_fact_ids:
            raise ContractValidationError(
                "canonical fact derivations cannot reference themselves"
            )
    for calculation in annotation.expected_calculations:
        if set(calculation.source_fact_ids) - fact_set:
            raise ContractValidationError(
                "calculation source fact IDs must resolve within the annotation"
            )
    for warning in annotation.expected_warnings:
        if not warning.evidence_ids:
            raise ContractValidationError(
                "warning evidence cannot be empty"
            )
        if set(warning.evidence_ids) - evidence_set:
            raise ContractValidationError(
                "warning evidence IDs must resolve within the annotation"
            )
    for collection_name in (
        "material_risk_references",
        "unsupported_conclusion_boundaries",
    ):
        references = getattr(annotation, collection_name)
        _unique(
            [item.reference_id for item in references],
            f"{collection_name} IDs",
        )
        for reference in references:
            if set(reference.evidence_ids) - evidence_set:
                raise ContractValidationError(
                    f"{collection_name} evidence IDs must resolve"
                )
            if set(reference.fact_ids) - fact_set:
                raise ContractValidationError(
                    f"{collection_name} fact IDs must resolve"
                )
            if set(reference.calculation_ids) - calculation_set:
                raise ContractValidationError(
                    f"{collection_name} calculation IDs must resolve"
                )
    if require_hardened_boundaries:
        if annotation.material_risks and not annotation.material_risk_references:
            raise ContractValidationError(
                "material risks require machine-resolvable evidence references"
            )
        if not annotation.unsupported_conclusion_boundaries:
            raise ContractValidationError(
                "unsupported conclusions require machine-resolvable boundaries"
            )


def material_disagreement_fields(
    first: AnnotationRecord,
    second: AnnotationRecord,
    *,
    absolute_tolerance: Decimal = Decimal("0"),
    relative_tolerance: Decimal = Decimal("0"),
) -> Tuple[str, ...]:
    if first.record_id != second.record_id:
        return ("record_id",)
    fields = []
    if first.task_stratum != second.task_stratum:
        fields.append("task_stratum")
    if first.document_type != second.document_type:
        fields.append("document_type")
    left_facts = {item.label: item for item in first.canonical_facts}
    right_facts = {item.label: item for item in second.canonical_facts}
    facts_disagree = set(left_facts) != set(right_facts)
    for label in sorted(set(left_facts) & set(right_facts)):
        left = left_facts[label]
        right = right_facts[label]
        if (
            left.fact_type != right.fact_type
            or left.raw_value != right.raw_value
            or left.currency != right.currency
            or left.unit != right.unit
            or (left.numeric_value is None) != (right.numeric_value is None)
        ):
            facts_disagree = True
            continue
        if left.numeric_value is not None and right.numeric_value is not None:
            difference = abs(left.numeric_value - right.numeric_value)
            denominator = max(
                abs(left.numeric_value),
                abs(right.numeric_value),
            )
            relative = (
                Decimal("0")
                if denominator == 0
                else difference / denominator
            )
            if (
                difference > absolute_tolerance
                and relative > relative_tolerance
            ):
                facts_disagree = True
    if facts_disagree:
        fields.append("canonical_facts")
    if first.expected_calculations != second.expected_calculations:
        fields.append("expected_calculations")
    if first.expected_warnings != second.expected_warnings:
        fields.append("expected_warnings")
    if {
        item.evidence_id for item in first.evidence_references
    } != {
        item.evidence_id for item in second.evidence_references
    }:
        fields.append("evidence_references")
    if first.material_risks != second.material_risks:
        fields.append("material_risks")
    if (
        first.prohibited_unsupported_conclusions
        != second.prohibited_unsupported_conclusions
    ):
        fields.append("unsupported_conclusions")
    if set(first.acceptable_response_variations) != set(
        second.acceptable_response_variations
    ):
        fields.append("acceptable_answer_boundaries")
    return tuple(fields)


def _gold_material_state(gold: GoldAnnotation) -> Dict[str, Any]:
    return {
        "task_stratum": gold.task_stratum,
        "document_type": gold.document_type,
        "canonical_facts": dataset_contract_to_dict(gold.canonical_facts),
        "evidence_references": [
            {
                key: value
                for key, value in dataset_contract_to_dict(item).items()
                if key != "verified_by"
            }
            for item in gold.evidence_references
        ],
        "expected_calculations": dataset_contract_to_dict(
            gold.expected_calculations
        ),
        "expected_warnings": dataset_contract_to_dict(
            gold.expected_warnings
        ),
        "material_risks": list(gold.material_risks),
        "acceptable_answer_boundaries": sorted(
            gold.acceptable_answer_boundaries
        ),
        "unsupported_conclusions": list(
            gold.prohibited_unsupported_conclusions
        ),
    }


def _annotation_material_state(annotation: AnnotationRecord) -> Dict[str, Any]:
    return {
        "task_stratum": annotation.task_stratum,
        "document_type": annotation.document_type,
        "canonical_facts": dataset_contract_to_dict(
            annotation.canonical_facts
        ),
        "evidence_references": [
            {
                key: value
                for key, value in dataset_contract_to_dict(item).items()
                if key != "verified_by"
            }
            for item in annotation.evidence_references
        ],
        "expected_calculations": dataset_contract_to_dict(
            annotation.expected_calculations
        ),
        "expected_warnings": dataset_contract_to_dict(
            annotation.expected_warnings
        ),
        "material_risks": list(annotation.material_risks),
        "acceptable_answer_boundaries": sorted(
            annotation.acceptable_response_variations
        ),
        "unsupported_conclusions": list(
            annotation.prohibited_unsupported_conclusions
        ),
    }


@dataclass(frozen=True)
class AnnotationBundle:
    schema_version: str
    bundle_id: str
    lifecycle_class: LifecycleClass
    assignments: Tuple[AnnotationAssignment, ...]
    annotations: Tuple[AnnotationRecord, ...]
    adjudications: Tuple[AdjudicationRecord, ...]
    gold_annotations: Tuple[GoldAnnotation, ...]

    def __post_init__(self) -> None:
        _semver(self.schema_version, "schema_version")
        if self.schema_version not in SUPPORTED_ANNOTATION_SCHEMA_VERSIONS:
            raise ContractValidationError("annotation schema version mismatch")
        _non_blank(self.bundle_id, "bundle_id")
        if not isinstance(self.lifecycle_class, LifecycleClass):
            raise ContractValidationError(
                "lifecycle_class must be a LifecycleClass"
            )
        for name, expected in (
            ("assignments", AnnotationAssignment),
            ("annotations", AnnotationRecord),
            ("adjudications", AdjudicationRecord),
            ("gold_annotations", GoldAnnotation),
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(self, name, tuple(getattr(self, name)))
            if any(not isinstance(item, expected) for item in getattr(self, name)):
                raise ContractValidationError(
                    f"{name} must contain {expected.__name__} values"
                )
        assignment_ids = {item.assignment_id for item in self.assignments}
        _unique(
            [item.assignment_id for item in self.assignments], "assignment IDs"
        )
        _unique([item.annotation_id for item in self.annotations], "annotation IDs")
        _unique(
            [item.record_id for item in self.adjudications],
            "duplicate adjudication record IDs",
        )
        _unique(
            [item.record_id for item in self.gold_annotations],
            "gold annotation record IDs",
        )
        if any(item.assignment_id not in assignment_ids for item in self.annotations):
            raise ContractValidationError(
                "every annotation must resolve to an assignment"
            )
        assignment_by_id = {
            item.assignment_id: item for item in self.assignments
        }
        for annotation in self.annotations:
            assignment = assignment_by_id[annotation.assignment_id]
            if (
                assignment.record_id != annotation.record_id
                or assignment.annotator_id != annotation.annotator_id
            ):
                raise ContractValidationError(
                    "annotation identity must match its assignment"
                )
            if assignment.annotation_status not in (
                AnnotationStatus.COMPLETED,
                AnnotationStatus.QUALITY_CHECKED,
                AnnotationStatus.FROZEN,
            ):
                raise ContractValidationError(
                    "annotation finalisation requires a completed assignment"
                )
            if (
                annotation.annotation_schema_version != self.schema_version
                or assignment.annotation_schema_version != self.schema_version
            ):
                raise ContractValidationError(
                    "annotation schema version mismatch: bundle versions must be consistent"
                )
        by_record: Dict[str, list] = {}
        for annotation in self.annotations:
            by_record.setdefault(annotation.record_id, []).append(annotation)
        for gold in self.gold_annotations:
            if gold.annotation_version != self.schema_version:
                raise ContractValidationError(
                    "gold annotation version must match bundle schema version"
                )
            values = by_record.get(gold.record_id, [])
            if len({item.annotator_id for item in values}) < 2:
                raise ContractValidationError(
                    "gold finalisation requires completed independent annotations"
                )
            if not set(gold.annotator_ids).issubset(
                {item.annotator_id for item in values}
            ):
                raise ContractValidationError(
                    "gold annotator IDs must resolve to completed annotations"
                )
            if gold.adjudication_status is AdjudicationStatus.COMPLETED:
                decisions = [
                    item for item in self.adjudications
                    if item.record_id == gold.record_id
                ]
                if not decisions:
                    raise ContractValidationError(
                        "adjudicated gold requires an adjudication record"
                    )
        annotation_by_id = {
            item.annotation_id: item for item in self.annotations
        }
        for decision in self.adjudications:
            resolved = [
                annotation_by_id[item]
                for item in decision.independent_annotation_ids
                if item in annotation_by_id
            ]
            if len(resolved) != len(decision.independent_annotation_ids):
                raise ContractValidationError(
                    "adjudication annotation IDs must resolve within the bundle"
                )
            if any(
                annotation.record_id != decision.record_id
                for annotation in resolved
            ):
                raise ContractValidationError(
                    "every adjudication annotation must belong to the same record"
                )
            if decision.adjudicator_id in {
                item.annotator_id for item in resolved
            }:
                raise ContractValidationError(
                    "adjudicator must be independent from annotators"
                )
        if self.lifecycle_class in (
            LifecycleClass.PILOT_BENCHMARK,
            LifecycleClass.MAIN_BENCHMARK,
        ) or self.schema_version == EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION:
            benchmark_record_ids = {
                item.record_id for item in self.assignments
            } | set(by_record)
            gold_by_record = {
                item.record_id: item for item in self.gold_annotations
            }
            decisions_by_record = {
                item.record_id: item for item in self.adjudications
            }
            for record_id in sorted(benchmark_record_ids):
                values = by_record.get(record_id, [])
                if len(values) != 2 or len(
                    {item.annotator_id for item in values}
                ) != 2:
                    raise ContractValidationError(
                        f"benchmark record {record_id} requires exactly two "
                        "completed independent annotations"
                    )
                relevant_assignments = [
                    assignment_by_id[item.assignment_id] for item in values
                ]
                if any(not item.blind for item in relevant_assignments):
                    raise ContractValidationError(
                        "benchmark annotations must be blind before adjudication"
                    )
                gold = gold_by_record.get(record_id)
                if gold is None:
                    raise ContractValidationError(
                        f"benchmark record {record_id} requires a final gold annotation"
                    )
                disagreements = material_disagreement_fields(
                    values[0],
                    values[1],
                )
                decision = decisions_by_record.get(record_id)
                if disagreements and decision is None:
                    raise ContractValidationError(
                        f"benchmark record {record_id} has material disagreement "
                        "without adjudication"
                    )
                if disagreements:
                    if gold.adjudication_status is not AdjudicationStatus.COMPLETED:
                        raise ContractValidationError(
                            "material disagreement requires completed adjudication"
                        )
                    if not set(disagreements).issubset(
                        set(decision.disputed_fields)  # type: ignore[union-attr]
                    ):
                        raise ContractValidationError(
                            "adjudication must cover every material disagreement field"
                        )
                    if set(decision.disputed_fields) != set(disagreements):
                        raise ContractValidationError(
                            "adjudication disputed fields must exactly match "
                            "detected material disagreements"
                        )
                    if set(decision.independent_annotation_ids) != {
                        item.annotation_id for item in values
                    }:
                        raise ContractValidationError(
                            "adjudication must cite the intended same-record "
                            "independent annotations"
                        )
                    resolutions = {
                        item.field_name: item.selected_annotation_id
                        for item in decision.field_resolutions
                    }
                    if set(resolutions) != set(disagreements) or any(
                        selected not in decision.independent_annotation_ids
                        for selected in resolutions.values()
                    ):
                        raise ContractValidationError(
                            "adjudication field resolutions must select a "
                            "cited annotation for every disagreement"
                        )
                    decision_digest = hashlib.sha256(
                        deterministic_json(decision).encode("utf-8")
                    ).hexdigest()
                    if (
                        decision.adjudication_id is None
                        or decision.annotation_schema_version
                        != self.schema_version
                        or set(decision.resolved_fields) != set(disagreements)
                        or gold.adjudication_id != decision.adjudication_id
                        or gold.adjudication_digest != decision_digest
                        or set(gold.resolved_fields) != set(disagreements)
                    ):
                        raise ContractValidationError(
                            "gold must be cryptographically bound to the final adjudication"
                        )
                elif decision is not None:
                    raise ContractValidationError(
                        "duplicate adjudication or adjudication without a "
                        "material disagreement is invalid"
                    )
                elif (
                    gold.adjudication_id is not None
                    or gold.adjudication_digest is not None
                    or gold.resolved_fields
                ):
                    raise ContractValidationError(
                        "unadjudicated gold cannot claim adjudication binding"
                    )
                validate_annotation_references(
                    gold,
                    require_hardened_boundaries=(
                        self.schema_version
                        in (
                            HARDENED_ANNOTATION_SCHEMA_VERSION,
                            EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION,
                        )
                    ),
                )
                for value in values:
                    validate_annotation_references(
                        value,
                        require_hardened_boundaries=(
                            self.schema_version
                            in (
                                HARDENED_ANNOTATION_SCHEMA_VERSION,
                                EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION,
                            )
                        ),
                    )
                gold_state = _gold_material_state(gold)
                annotation_states = tuple(
                    _annotation_material_state(item) for item in values
                )
                if not disagreements and (
                    gold_state != annotation_states[0]
                    or gold_state != annotation_states[1]
                ):
                    raise ContractValidationError(
                        "gold content must match the unanimous annotations"
                    )
                if disagreements:
                    annotation_states_by_id = {
                        item.annotation_id: _annotation_material_state(item)
                        for item in values
                    }
                    resolutions = {
                        item.field_name: item.selected_annotation_id
                        for item in decision.field_resolutions  # type: ignore[union-attr]
                    }
                    for field, value in gold_state.items():
                        if field not in set(disagreements) and any(
                            state[field] != value
                            for state in annotation_states
                        ):
                            raise ContractValidationError(
                                "gold content for undisputed fields must match "
                                "the independent annotations"
                            )
                        if (
                            field in set(disagreements)
                            and value
                            != annotation_states_by_id[
                                resolutions[field]
                            ][field]
                        ):
                            raise ContractValidationError(
                                "gold content must correspond to the "
                                "adjudication resolution"
                            )
                if not gold.agreement_metrics:
                    raise ContractValidationError(
                        "benchmark gold requires agreement report coverage"
                    )


@dataclass(frozen=True)
class SplitAllocation:
    split_label: str
    proportion: Optional[Decimal]
    fixed_count: Optional[int]
    protected_holdout: bool
    final_evaluation: bool

    def __post_init__(self) -> None:
        _non_blank(self.split_label, "split_label")
        if self.proportion is not None:
            _require_decimal(self.proportion, "proportion")
        if self.proportion is not None and (
            self.proportion <= 0 or self.proportion > 1
        ):
            raise ContractValidationError(
                "split allocation proportion must be greater than 0 and at most 1"
            )
        if self.fixed_count is not None and (
            isinstance(self.fixed_count, bool) or self.fixed_count < 1
        ):
            raise ContractValidationError("fixed_count must be at least 1")
        if (self.proportion is None) == (self.fixed_count is None):
            raise ContractValidationError(
                "split allocation requires exactly one of proportion or fixed_count"
            )
        _bool(self.protected_holdout, "protected_holdout")
        _bool(self.final_evaluation, "final_evaluation")


@dataclass(frozen=True)
class DatasetSplitPolicy:
    policy_version: str
    allowed_lifecycle_classes: Tuple[LifecycleClass, ...]
    split_allocations: Tuple[SplitAllocation, ...]
    balancing_fields: Tuple[str, ...]
    grouping_fields: Tuple[str, ...]
    random_seed: int
    deterministic_algorithm_version: str
    protected_holdout_rules: Tuple[str, ...]
    leakage_threshold: Decimal
    amendment_process: str
    amendment_id: Optional[str]
    field_registry_version: str = "1.0.0"
    balance_tolerance: Decimal = Decimal("1")
    required_pilot_strata: Tuple[str, ...] = field(default_factory=tuple)
    amendment_reason: Optional[str] = None
    amendment_reviewer_id: Optional[str] = None
    amendment_timestamp: Optional[datetime] = None
    previous_assignment_sha256: Optional[str] = None
    previous_policy_version: Optional[str] = None
    changed_assignment_record_ids: Tuple[str, ...] = field(
        default_factory=tuple
    )
    previous_policy_sha256: Optional[str] = None
    previous_policy_semantic_sha256: Optional[str] = None
    prior_verified_state_sha256: Optional[str] = None

    def __post_init__(self) -> None:
        _semver(self.policy_version, "policy_version")
        if not isinstance(self.allowed_lifecycle_classes, tuple):
            object.__setattr__(
                self,
                "allowed_lifecycle_classes",
                tuple(self.allowed_lifecycle_classes),
            )
        if not self.allowed_lifecycle_classes or any(
            not isinstance(item, LifecycleClass)
            for item in self.allowed_lifecycle_classes
        ):
            raise ContractValidationError(
                "allowed_lifecycle_classes must contain lifecycle values"
            )
        if not isinstance(self.split_allocations, tuple):
            object.__setattr__(
                self, "split_allocations", tuple(self.split_allocations)
            )
        if not self.split_allocations or any(
            not isinstance(item, SplitAllocation)
            for item in self.split_allocations
        ):
            raise ContractValidationError(
                "split_allocations must contain SplitAllocation values"
            )
        _unique(
            [item.split_label for item in self.split_allocations], "split labels"
        )
        proportions = [
            item.proportion
            for item in self.split_allocations
            if item.proportion is not None
        ]
        if proportions and len(proportions) != len(self.split_allocations):
            raise ContractValidationError(
                "fixed-count and proportional allocations cannot be mixed"
            )
        if proportions and sum(proportions, Decimal("0")) != Decimal("1"):
            raise ContractValidationError("split proportions must sum exactly to 1")
        for name in (
            "balancing_fields",
            "grouping_fields",
            "protected_holdout_rules",
            "required_pilot_strata",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self,
                    name,
                    _strings(getattr(self, name), name, allow_empty=False),
                )
        if not self.grouping_fields:
            raise ContractValidationError("grouping_fields cannot be empty")
        _unique(self.balancing_fields, "balancing fields")
        _unique(self.grouping_fields, "grouping fields")
        unsupported_balancing = set(self.balancing_fields) - SUPPORTED_BALANCING_FIELDS
        if unsupported_balancing:
            raise ContractValidationError(
                "unsupported balancing field: "
                + ", ".join(sorted(unsupported_balancing))
            )
        unsupported_grouping = set(self.grouping_fields) - SUPPORTED_GROUPING_FIELDS
        if unsupported_grouping:
            raise ContractValidationError(
                "unsupported grouping field: "
                + ", ".join(sorted(unsupported_grouping))
            )
        if isinstance(self.random_seed, bool) or not isinstance(self.random_seed, int):
            raise ContractValidationError("random assignment requires a recorded seed")
        if self.random_seed < 0:
            raise ContractValidationError("random_seed cannot be negative")
        _semver(
            self.deterministic_algorithm_version,
            "deterministic_algorithm_version",
        )
        _require_decimal(self.leakage_threshold, "leakage_threshold")
        if self.leakage_threshold <= 0 or self.leakage_threshold > 1:
            raise ContractValidationError(
                "leakage_threshold must be greater than 0 and at most 1"
            )
        _non_blank(self.amendment_process, "amendment_process")
        _optional_text(self.amendment_id, "amendment_id")
        _semver(self.field_registry_version, "field_registry_version")
        _require_decimal(self.balance_tolerance, "balance_tolerance")
        if self.balance_tolerance < 0:
            raise ContractValidationError("balance_tolerance cannot be negative")
        for name in ("amendment_reason", "amendment_reviewer_id"):
            _optional_text(getattr(self, name), name)
        if self.amendment_timestamp is not None:
            _datetime(self.amendment_timestamp, "amendment_timestamp")
        if self.previous_assignment_sha256 is not None:
            _sha256(
                self.previous_assignment_sha256,
                "previous_assignment_sha256",
            )
        for name in (
            "previous_policy_sha256",
            "previous_policy_semantic_sha256",
            "prior_verified_state_sha256",
        ):
            value = getattr(self, name)
            if value is not None:
                _sha256(value, name)
        if self.previous_policy_version is not None:
            _semver(self.previous_policy_version, "previous_policy_version")
        if not isinstance(self.changed_assignment_record_ids, tuple):
            object.__setattr__(
                self,
                "changed_assignment_record_ids",
                _strings(
                    self.changed_assignment_record_ids,
                    "changed_assignment_record_ids",
                    allow_empty=True,
                ),
            )
        _unique(
            self.changed_assignment_record_ids,
            "changed_assignment_record_ids",
        )
        amendment_metadata = (
            self.amendment_reason,
            self.amendment_reviewer_id,
            self.amendment_timestamp,
            self.previous_assignment_sha256,
            self.previous_policy_version,
            self.previous_policy_sha256,
            self.previous_policy_semantic_sha256,
            self.prior_verified_state_sha256,
        )
        if self.amendment_id is None and any(
            item is not None for item in amendment_metadata
        ):
            raise ContractValidationError(
                "amendment metadata requires an amendment_id"
            )
        if self.amendment_id is not None and any(
            item is None for item in amendment_metadata
        ):
            raise ContractValidationError(
                "amendments require reason, reviewer, timestamp, prior policy "
                "identity, prior assignment hash, and prior verified-state identity"
            )
        if self.amendment_id is None and self.changed_assignment_record_ids:
            raise ContractValidationError(
                "changed assignment records require an amendment"
            )
        if (
            self.amendment_id is not None
            and not self.changed_assignment_record_ids
        ):
            raise ContractValidationError(
                "protected reassignment amendments require changed record IDs"
            )
        if (
            self.previous_policy_version is not None
            and self.previous_policy_version == self.policy_version
        ):
            raise ContractValidationError(
                "protected reassignment requires a new policy version"
            )
        if any(
            item.protected_holdout for item in self.split_allocations
        ) and not self.protected_holdout_rules:
            raise ContractValidationError(
                "protected holdouts require explicit rules"
            )


@dataclass(frozen=True)
class DatasetSplitAssignment:
    record_id: str
    assigned_split: str
    group_ids: Tuple[str, ...]
    assignment_reason: str
    policy_version: str
    seed: int
    assignment_digest: str
    protected_holdout: bool
    amendment_id: Optional[str]
    previous_assignment_digest: Optional[str] = None
    amendment_reason: Optional[str] = None
    amendment_reviewer_id: Optional[str] = None
    amendment_timestamp: Optional[datetime] = None

    def __post_init__(self) -> None:
        for name in ("record_id", "assigned_split", "assignment_reason"):
            _non_blank(getattr(self, name), name)
        if not isinstance(self.group_ids, tuple):
            object.__setattr__(
                self,
                "group_ids",
                _strings(self.group_ids, "group_ids", allow_empty=False),
            )
        if not self.group_ids:
            raise ContractValidationError("split assignments require group IDs")
        _semver(self.policy_version, "policy_version")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ContractValidationError("split assignment requires a valid seed")
        _sha256(self.assignment_digest, "assignment_digest")
        _bool(self.protected_holdout, "protected_holdout")
        _optional_text(self.amendment_id, "amendment_id")
        if self.previous_assignment_digest is not None:
            _sha256(
                self.previous_assignment_digest,
                "previous_assignment_digest",
            )
        for name in ("amendment_reason", "amendment_reviewer_id"):
            _optional_text(getattr(self, name), name)
        if self.amendment_timestamp is not None:
            _datetime(self.amendment_timestamp, "amendment_timestamp")


@dataclass(frozen=True)
class LeakagePair:
    first_record_id: str
    second_record_id: str
    score: Decimal
    reason: str
    crosses_split_boundary: bool

    def __post_init__(self) -> None:
        for name in ("first_record_id", "second_record_id", "reason"):
            _non_blank(getattr(self, name), name)
        if self.first_record_id == self.second_record_id:
            raise ContractValidationError("leakage pairs require distinct records")
        _require_decimal(self.score, "score")
        if self.score < 0 or self.score > 1:
            raise ContractValidationError("leakage score must be between 0 and 1")
        _bool(self.crosses_split_boundary, "crosses_split_boundary")


@dataclass(frozen=True)
class SplitLevelCount:
    split_label: str
    count: int

    def __post_init__(self) -> None:
        _non_blank(self.split_label, "split_label")
        if isinstance(self.count, bool) or not isinstance(self.count, int) or self.count < 0:
            raise ContractValidationError("split-level count cannot be negative")


@dataclass(frozen=True)
class LeakageDimensionReport:
    dimension: str
    executed: bool
    input_count: int
    inspected_count: int
    coverage: Decimal
    parameters: Tuple[str, ...]
    finding_count: int
    warnings: Tuple[str, ...]
    status: str

    def __post_init__(self) -> None:
        for name in ("dimension", "status"):
            _non_blank(getattr(self, name), name)
        _bool(self.executed, "executed")
        for name in ("input_count", "inspected_count", "finding_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ContractValidationError(f"{name} cannot be negative")
        if self.inspected_count > self.input_count:
            raise ContractValidationError(
                "dimension inspected_count cannot exceed input_count"
            )
        _require_decimal(self.coverage, "coverage")
        if self.coverage < 0 or self.coverage > 1:
            raise ContractValidationError(
                "dimension coverage must be between 0 and 1"
            )
        for name in ("parameters", "warnings"):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self,
                    name,
                    _strings(getattr(self, name), name),
                )


@dataclass(frozen=True)
class LeakageAuditResult:
    audit_id: str
    dataset_version: str
    exact_duplicates: Tuple[LeakagePair, ...]
    normalised_duplicates: Tuple[LeakagePair, ...]
    near_duplicate_pairs: Tuple[LeakagePair, ...]
    group_leakage: Tuple[str, ...]
    entity_leakage: Tuple[str, ...]
    template_leakage: Tuple[str, ...]
    source_family_leakage: Tuple[str, ...]
    reporting_period_leakage: Tuple[str, ...]
    generator_family_leakage: Tuple[str, ...]
    translation_or_reformat_leakage: Tuple[str, ...]
    split_level_counts: Tuple[SplitLevelCount, ...]
    severity: str
    passed: bool
    warnings: Tuple[str, ...]
    algorithm_version: str
    algorithm_parameters: Tuple[str, ...]
    timestamp: datetime
    audit_digest: str = "0" * 64
    registry_sha256: str = "0" * 64
    eligible_record_set_sha256: str = "0" * 64
    content_fingerprints_sha256: str = "0" * 64
    group_identifiers_sha256: str = "0" * 64
    assignments_sha256: str = "0" * 64
    normalization_version: str = "1.0.0"
    shingle_size: int = 3
    near_duplicate_threshold: Decimal = Decimal("0.80")
    exclusion_rules: Tuple[str, ...] = field(default_factory=tuple)
    eligible_record_count: int = 0
    inspected_record_count: int = 0
    uninspectable_record_count: int = 0
    coverage_ratio: Decimal = Decimal("0")
    missing_coverage_reasons: Tuple[str, ...] = field(default_factory=tuple)
    dimensions: Tuple[LeakageDimensionReport, ...] = field(default_factory=tuple)
    qualification_status: str = "qualified"
    registry_created_at: Optional[datetime] = None
    dataset_id: str = "legacy-unbound"

    def __post_init__(self) -> None:
        for name in ("audit_id", "severity"):
            _non_blank(getattr(self, name), name)
        _non_blank(self.dataset_id, "dataset_id")
        _semver(self.dataset_version, "dataset_version")
        _semver(self.algorithm_version, "algorithm_version")
        for name, expected in (
            ("exact_duplicates", LeakagePair),
            ("normalised_duplicates", LeakagePair),
            ("near_duplicate_pairs", LeakagePair),
            ("split_level_counts", SplitLevelCount),
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(self, name, tuple(getattr(self, name)))
            if any(not isinstance(item, expected) for item in getattr(self, name)):
                raise ContractValidationError(
                    f"{name} must contain {expected.__name__} values"
                )
        for name in (
            "group_leakage",
            "entity_leakage",
            "template_leakage",
            "source_family_leakage",
            "reporting_period_leakage",
            "generator_family_leakage",
            "translation_or_reformat_leakage",
            "warnings",
            "algorithm_parameters",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        _bool(self.passed, "passed")
        _datetime(self.timestamp, "timestamp")
        for name in (
            "audit_digest",
            "registry_sha256",
            "eligible_record_set_sha256",
            "content_fingerprints_sha256",
            "group_identifiers_sha256",
            "assignments_sha256",
        ):
            _sha256(getattr(self, name), name)
        _semver(self.normalization_version, "normalization_version")
        if (
            isinstance(self.shingle_size, bool)
            or not isinstance(self.shingle_size, int)
            or self.shingle_size < 1
        ):
            raise ContractValidationError("shingle_size must be positive")
        _require_decimal(
            self.near_duplicate_threshold,
            "near_duplicate_threshold",
        )
        if (
            self.near_duplicate_threshold <= 0
            or self.near_duplicate_threshold > 1
        ):
            raise ContractValidationError(
                "near_duplicate_threshold must be greater than 0 and at most 1"
            )
        for name in ("exclusion_rules", "missing_coverage_reasons"):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self,
                    name,
                    _strings(getattr(self, name), name),
                )
        for name in (
            "eligible_record_count",
            "inspected_record_count",
            "uninspectable_record_count",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ContractValidationError(f"{name} cannot be negative")
        if (
            self.inspected_record_count + self.uninspectable_record_count
            != self.eligible_record_count
        ):
            raise ContractValidationError(
                "leakage coverage counts must reconcile"
            )
        _require_decimal(self.coverage_ratio, "coverage_ratio")
        expected_coverage = (
            Decimal("1")
            if self.eligible_record_count == 0
            else Decimal(self.inspected_record_count)
            / Decimal(self.eligible_record_count)
        )
        if self.coverage_ratio != expected_coverage:
            raise ContractValidationError(
                "coverage_ratio must exactly match inspected eligibility coverage"
            )
        if not isinstance(self.dimensions, tuple):
            object.__setattr__(self, "dimensions", tuple(self.dimensions))
        if any(
            not isinstance(item, LeakageDimensionReport)
            for item in self.dimensions
        ):
            raise ContractValidationError(
                "dimensions must contain LeakageDimensionReport values"
            )
        _non_blank(self.qualification_status, "qualification_status")
        if self.registry_created_at is None:
            raise ContractValidationError(
                "registry_created_at must be recorded separately"
            )
        _datetime(self.registry_created_at, "registry_created_at")
        if self.passed and self.severity not in ("none", "warning"):
            raise ContractValidationError(
                "passing leakage audits cannot have error severity"
            )
        if (
            self.qualification_status == "unqualified_pass"
            and (not self.passed or self.coverage_ratio != Decimal("1"))
        ):
            raise ContractValidationError(
                "unqualified leakage pass requires complete coverage and no failures"
            )


@dataclass(frozen=True)
class PreregistrationSnapshot:
    snapshot_version: str
    protocol_version: str
    protocol_reference: str
    protocol_sha256: str
    protocol_semantic_sha256: str
    dataset_policy_version: str
    dataset_policy_hashes: Tuple[str, ...]
    annotation_schema_version: str
    annotation_schema_reference: str
    annotation_schema_sha256: str
    split_policy_version: str
    split_policy_reference: str
    split_policy_sha256: str
    metric_registry_sha256: str
    research_question: str
    hypotheses: Tuple[str, ...]
    primary_variants: Tuple[str, ...]
    optional_variants: Tuple[str, ...]
    primary_outcomes: Tuple[str, ...]
    comparison_regimes: Tuple[str, ...]
    pilot_documents_total: int
    pilot_documents_per_stratum: int
    main_study_power_analysis_policy: str
    statistical_plan: Tuple[str, ...]
    exclusions: Tuple[str, ...]
    failure_handling_policy: Tuple[str, ...]
    amendment_policy: str
    creation_timestamp: datetime
    status: str
    blockers: Tuple[str, ...]
    result_claims: Tuple[str, ...]
    external_registration_reference: Optional[str]

    def __post_init__(self) -> None:
        if not isinstance(self.dataset_policy_hashes, tuple):
            object.__setattr__(
                self,
                "dataset_policy_hashes",
                _strings(
                    self.dataset_policy_hashes, "dataset_policy_hashes"
                ),
            )
        for name in (
            "snapshot_version",
            "protocol_version",
            "dataset_policy_version",
            "annotation_schema_version",
            "split_policy_version",
        ):
            _semver(getattr(self, name), name)
        for name in (
            "protocol_reference",
            "annotation_schema_reference",
            "split_policy_reference",
            "research_question",
            "main_study_power_analysis_policy",
            "amendment_policy",
        ):
            _non_blank(getattr(self, name), name)
        for name in (
            "protocol_sha256",
            "protocol_semantic_sha256",
            "annotation_schema_sha256",
            "split_policy_sha256",
            "metric_registry_sha256",
        ):
            _sha256(getattr(self, name), name)
        for item in self.dataset_policy_hashes:
            parts = item.split(":", 1)
            if len(parts) != 2:
                raise ContractValidationError(
                    "dataset_policy_hashes must contain reference:sha256 entries"
                )
            _non_blank(parts[0], "dataset policy reference")
            _sha256(parts[1], "dataset policy hash")
        for name in (
            "hypotheses",
            "primary_variants",
            "optional_variants",
            "primary_outcomes",
            "comparison_regimes",
            "statistical_plan",
            "exclusions",
            "failure_handling_policy",
            "blockers",
            "result_claims",
        ):
            if not isinstance(getattr(self, name), tuple):
                object.__setattr__(
                    self, name, _strings(getattr(self, name), name)
                )
        if self.hypotheses != tuple(f"H{number}" for number in range(7)):
            raise ContractValidationError("snapshot must freeze exact H0-H6 identifiers")
        if self.primary_variants != (
            "V0_DETERMINISTIC",
            "V1_GENERIC",
            "V2_ORACLE_SPECIALIST",
            "V3_ROUTED",
            "V4_ALL_SPECIALISTS",
            "V5_ROUTED_VERIFIED",
        ):
            raise ContractValidationError("snapshot must freeze exact V0-V5 variants")
        if self.optional_variants != ("V6_RANDOM_ROUTING",):
            raise ContractValidationError("snapshot must record optional V6")
        if self.pilot_documents_total != 60 or self.pilot_documents_per_stratum != 10:
            raise ContractValidationError(
                "preregistration candidate must retain the 60-document pilot design"
            )
        if self.status != "preregistration_candidate":
            raise ContractValidationError(
                "Phase 1C status must be preregistration_candidate"
            )
        required_blockers = {
            "literature review incomplete",
            "actual pilot dataset not acquired",
            "human annotation process not yet executed",
            "final non-inferiority margin unresolved",
            "final sample size unresolved",
            "provider/model selection unresolved",
            "external registration not completed",
        }
        if not required_blockers.issubset(self.blockers):
            raise ContractValidationError(
                "preregistration candidate is missing required blockers"
            )
        if self.result_claims:
            raise ContractValidationError(
                "research result categories are not permitted in governance artefacts"
            )
        if self.external_registration_reference is not None:
            raise ContractValidationError(
                "candidate status cannot record a completed external registration"
            )
        _datetime(self.creation_timestamp, "creation_timestamp")


ALLOWED_WORKFLOW_TRANSITIONS = {
    WorkflowState.CANDIDATE: {
        WorkflowState.PRIVACY_REVIEWED,
        WorkflowState.EXCLUDED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.PRIVACY_REVIEWED: {
        WorkflowState.ELIGIBLE,
        WorkflowState.EXCLUDED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.ELIGIBLE: {
        WorkflowState.ASSIGNED,
        WorkflowState.EXCLUDED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.ASSIGNED: {
        WorkflowState.INDEPENDENTLY_ANNOTATED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.INDEPENDENTLY_ANNOTATED: {
        WorkflowState.DISAGREEMENT_REVIEW,
        WorkflowState.QUALITY_CHECKED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.DISAGREEMENT_REVIEW: {
        WorkflowState.ADJUDICATED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.ADJUDICATED: {
        WorkflowState.QUALITY_CHECKED,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.QUALITY_CHECKED: {
        WorkflowState.FROZEN,
        WorkflowState.WITHDRAWN,
    },
    WorkflowState.FROZEN: set(),
    WorkflowState.EXCLUDED: set(),
    WorkflowState.WITHDRAWN: set(),
}


def validate_lifecycle_integrity(
    origin: LifecycleClass,
    current: LifecycleClass,
    transitions: Sequence[LifecycleTransition],
) -> None:
    """Ensure immutable origin and explicit class-transition history agree."""
    if current is not origin and not transitions:
        if origin is LifecycleClass.ENGINEERING_FIXTURE:
            raise ContractValidationError(
                "engineering fixtures cannot be relabelled or promoted to "
                "calibration, pilot, or main benchmark evidence"
            )
        if (
            origin is LifecycleClass.ANNOTATION_CALIBRATION
            and current
            in (
                LifecycleClass.PILOT_BENCHMARK,
                LifecycleClass.MAIN_BENCHMARK,
            )
        ):
            raise ContractValidationError(
                "annotation calibration origins cannot be relabelled or "
                "promoted to pilot or main benchmark evidence"
            )
        raise ContractValidationError(
            "current lifecycle differs from origin without transition history"
        )
    expected = origin
    prior_timestamp = None
    for transition in transitions:
        if transition.from_lifecycle_class is not expected:
            raise ContractValidationError(
                "lifecycle transition history is not contiguous"
            )
        if prior_timestamp is not None and transition.timestamp < prior_timestamp:
            raise ContractValidationError(
                "lifecycle transition timestamps must be chronological"
            )
        expected = transition.to_lifecycle_class
        prior_timestamp = transition.timestamp
    if expected is not current:
        raise ContractValidationError(
            "current lifecycle must agree with lifecycle transition history"
        )


def _validate_legacy_lifecycle_policy(record: CandidateDatasetRecord) -> None:
    """Retain schema-2 transition semantics outside schema-3 policy execution."""
    forbidden_targets = {
        LifecycleClass.ENGINEERING_FIXTURE: {
            LifecycleClass.ANNOTATION_CALIBRATION,
            LifecycleClass.PILOT_BENCHMARK,
            LifecycleClass.MAIN_BENCHMARK,
        },
        LifecycleClass.ANNOTATION_CALIBRATION: {
            LifecycleClass.PILOT_BENCHMARK,
            LifecycleClass.MAIN_BENCHMARK,
        },
        LifecycleClass.PILOT_BENCHMARK: {
            LifecycleClass.MAIN_BENCHMARK,
        },
        LifecycleClass.MAIN_BENCHMARK: set(),
    }
    for transition in record.lifecycle_transitions:
        if (
            transition.to_lifecycle_class
            not in forbidden_targets[record.origin_lifecycle_class]
        ):
            continue
        if record.origin_lifecycle_class is LifecycleClass.ENGINEERING_FIXTURE:
            raise ContractValidationError(
                "engineering fixtures cannot be promoted to calibration, "
                "pilot, or main benchmark evidence"
            )
        if (
            record.origin_lifecycle_class
            is LifecycleClass.ANNOTATION_CALIBRATION
        ):
            raise ContractValidationError(
                "annotation calibration origins cannot be promoted to "
                "pilot or main benchmark evidence"
            )
        raise ContractValidationError(
            "pilot benchmark origins cannot silently become main benchmark evidence"
        )


def validate_record_state_reconciliation(
    record: CandidateDatasetRecord,
) -> None:
    """Reject workflow, eligibility, and completion states that cannot coexist."""
    pre_eligible = (
        WorkflowState.CANDIDATE,
        WorkflowState.PRIVACY_REVIEWED,
    )
    if record.workflow_state in pre_eligible:
        if record.eligibility_status is not EligibilityStatus.PENDING:
            raise ContractValidationError(
                "candidate or privacy-reviewed workflow cannot be eligible"
            )
        if record.split_eligibility:
            raise ContractValidationError(
                "candidate or privacy-reviewed workflow cannot be split-ready"
            )
    elif record.workflow_state is WorkflowState.EXCLUDED:
        if record.eligibility_status is not EligibilityStatus.EXCLUDED:
            raise ContractValidationError(
                "excluded workflow requires excluded eligibility"
            )
    elif record.workflow_state is WorkflowState.WITHDRAWN:
        if record.eligibility_status is not EligibilityStatus.WITHDRAWN:
            raise ContractValidationError(
                "withdrawn workflow requires withdrawn eligibility"
            )
    elif record.eligibility_status is not EligibilityStatus.ELIGIBLE:
        if record.split_eligibility:
            raise ContractValidationError(
                "excluded or withdrawn records cannot be split eligible"
            )
        raise ContractValidationError(
            "post-review active workflow requires eligible status"
        )
    if (
        record.eligibility_status is EligibilityStatus.ELIGIBLE
        and record.acquisition_status is not AcquisitionStatus.ACQUIRED
    ):
        raise ContractValidationError(
            "eligible records must have completed acquisition"
        )

    if record.workflow_state is WorkflowState.CANDIDATE:
        if record.acquisition_status is not AcquisitionStatus.PROPOSED:
            raise ContractValidationError(
                "candidate workflow requires proposed acquisition"
            )
        if record.annotation_status is not AnnotationStatus.UNASSIGNED:
            raise ContractValidationError(
                "candidate workflow cannot have annotation progress"
            )
    if record.workflow_state in (
        WorkflowState.INDEPENDENTLY_ANNOTATED,
        WorkflowState.DISAGREEMENT_REVIEW,
        WorkflowState.ADJUDICATED,
    ) and record.annotation_status not in (
        AnnotationStatus.COMPLETED,
        AnnotationStatus.QUALITY_CHECKED,
        AnnotationStatus.FROZEN,
    ):
        raise ContractValidationError(
            "annotated workflow requires completed annotations"
        )
    if (
        record.workflow_state is WorkflowState.DISAGREEMENT_REVIEW
        and record.adjudication_status
        not in (AdjudicationStatus.PENDING, AdjudicationStatus.IN_PROGRESS)
    ):
        raise ContractValidationError(
            "disagreement review requires pending or in-progress adjudication"
        )
    if (
        record.workflow_state is WorkflowState.ADJUDICATED
        and record.adjudication_status is not AdjudicationStatus.COMPLETED
    ):
        raise ContractValidationError(
            "adjudicated workflow requires completed adjudication"
        )
    if record.workflow_state is WorkflowState.QUALITY_CHECKED:
        if record.annotation_status not in (
            AnnotationStatus.QUALITY_CHECKED,
            AnnotationStatus.FROZEN,
        ):
            raise ContractValidationError(
                "quality-checked workflow requires quality-checked annotations"
            )
    if record.workflow_state is WorkflowState.FROZEN:
        if record.annotation_status is not AnnotationStatus.FROZEN:
            raise ContractValidationError(
                "frozen workflow requires frozen annotations"
            )
        if not record.split_eligibility:
            raise ContractValidationError(
                "frozen benchmark records must remain split eligible"
            )


def validate_workflow_transition(
    current: WorkflowState, target: WorkflowState
) -> None:
    if target not in ALLOWED_WORKFLOW_TRANSITIONS[current]:
        raise ContractValidationError(
            f"invalid lifecycle transition: {current.value} -> {target.value}"
        )


def validate_workflow_history(history: Sequence[WorkflowState]) -> None:
    if history[0] is not WorkflowState.CANDIDATE:
        raise ContractValidationError("workflow history must begin at candidate")
    for current, target in zip(history, history[1:]):
        validate_workflow_transition(current, target)


def _source_from_dict(data: Any) -> SourceProvenance:
    raw = _strict(data, SourceProvenance)
    return SourceProvenance(
        source_id=raw["source_id"],
        source_type=raw["source_type"],
        source_title=raw["source_title"],
        source_organisation=raw["source_organisation"],
        source_reference=raw["source_reference"],
        acquisition_date=_date(raw["acquisition_date"], "acquisition_date"),
        source_version=raw["source_version"],
        licence_identifier=raw["licence_identifier"],
        licence_reference=raw["licence_reference"],
        ownership_status=_enum(
            raw["ownership_status"], OwnershipStatus, "ownership_status"
        ),
        provenance_notes=raw["provenance_notes"],
        source_fingerprint=raw["source_fingerprint"],
        reviewer_id=raw["reviewer_id"],
        reviewed_at=_datetime(raw["reviewed_at"], "reviewed_at"),
        project_generated_synthetic=raw["project_generated_synthetic"],
        source_family_id=raw["source_family_id"],
        permission_to_analyse=raw["permission_to_analyse"],
        permission_to_redistribute=raw["permission_to_redistribute"],
        permission_to_publish_annotations=raw[
            "permission_to_publish_annotations"
        ],
        derivative_work_status=raw["derivative_work_status"],
        citation_requirement=raw["citation_requirement"],
    )


def _consent_from_dict(data: Any) -> ConsentRecord:
    raw = _strict(data, ConsentRecord)
    return ConsentRecord(
        consent_required=raw["consent_required"],
        consent_status=_enum(raw["consent_status"], ConsentStatus, "consent_status"),
        consent_scope=raw["consent_scope"],
        consent_authority=raw["consent_authority"],
        permitted_research_uses=_strings(
            raw["permitted_research_uses"], "permitted_research_uses"
        ),
        prohibited_uses=_strings(raw["prohibited_uses"], "prohibited_uses"),
        expiration_date=_optional_date(raw["expiration_date"], "expiration_date"),
        evidence_reference=raw["evidence_reference"],
        reviewer_id=raw["reviewer_id"],
        reviewed_at=_datetime(raw["reviewed_at"], "reviewed_at"),
    )


def _privacy_from_dict(
    data: Any,
    *,
    allow_legacy_defaults: bool = True,
) -> PrivacyReview:
    if allow_legacy_defaults and isinstance(data, Mapping):
        data = dict(data)
        data.setdefault("approved_exception", None)
    raw = _strict(data, PrivacyReview)
    try:
        classification = DataClassification(raw["data_classification"])
    except (TypeError, ValueError) as exc:
        raise ContractValidationError(
            "data_classification has an invalid enum value"
        ) from exc
    return PrivacyReview(
        data_classification=classification,
        pii_presence=_enum(raw["pii_presence"], PresenceStatus, "pii_presence"),
        sensitive_financial_information_presence=_enum(
            raw["sensitive_financial_information_presence"],
            PresenceStatus,
            "sensitive_financial_information_presence",
        ),
        redaction_required=raw["redaction_required"],
        redaction_status=_enum(
            raw["redaction_status"], RedactionStatus, "redaction_status"
        ),
        provider_processing_permission=raw["provider_processing_permission"],
        retention_policy=raw["retention_policy"],
        deletion_deadline=_optional_date(
            raw["deletion_deadline"], "deletion_deadline"
        ),
        reviewer_id=raw["reviewer_id"],
        decision=_enum(raw["decision"], ReviewDecision, "decision"),
        rationale=raw["rationale"],
        reviewed_at=_datetime(raw["reviewed_at"], "reviewed_at"),
        screening_flags=_strings(raw["screening_flags"], "screening_flags"),
        human_review_completed=raw["human_review_completed"],
        approved_exception=(
            None
            if raw["approved_exception"] is None
            else _privacy_exception_from_dict(raw["approved_exception"])
        ),
    )


def _privacy_exception_from_dict(data: Any) -> PrivacyException:
    raw = _strict(data, PrivacyException)
    return PrivacyException(
        exception_id=raw["exception_id"],
        authority=raw["authority"],
        rationale=raw["rationale"],
        reviewer_id=raw["reviewer_id"],
        approved_at=_datetime(raw["approved_at"], "approved_at"),
        policy_version=raw["policy_version"],
        provider_processing_approved=raw["provider_processing_approved"],
    )


def _lifecycle_transition_from_dict(data: Any) -> LifecycleTransition:
    raw = _strict(data, LifecycleTransition)
    return LifecycleTransition(
        from_lifecycle_class=_enum(
            raw["from_lifecycle_class"],
            LifecycleClass,
            "from_lifecycle_class",
        ),
        to_lifecycle_class=_enum(
            raw["to_lifecycle_class"],
            LifecycleClass,
            "to_lifecycle_class",
        ),
        reason=raw["reason"],
        actor_id=raw["actor_id"],
        reviewer_id=raw["reviewer_id"],
        timestamp=_datetime(raw["timestamp"], "timestamp"),
        policy_version=raw["policy_version"],
        supporting_artifact_reference=raw["supporting_artifact_reference"],
        amendment_id=raw["amendment_id"],
    )


def _workflow_transition_from_dict(data: Any) -> WorkflowTransitionRecord:
    raw = _strict(data, WorkflowTransitionRecord)
    return WorkflowTransitionRecord(
        from_state=_enum(raw["from_state"], WorkflowState, "from_state"),
        to_state=_enum(raw["to_state"], WorkflowState, "to_state"),
        reason=raw["reason"],
        actor_id=raw["actor_id"],
        reviewer_id=raw["reviewer_id"],
        timestamp=_datetime(raw["timestamp"], "timestamp"),
        policy_version=raw["policy_version"],
        supporting_artifact_reference=raw["supporting_artifact_reference"],
        amendment_id=raw["amendment_id"],
    )


def candidate_record_from_dict(
    data: Any,
    *,
    schema_version: str = SCHEMA_VERSION,
) -> CandidateDatasetRecord:
    if (
        schema_version
        in (SCHEMA_VERSION, HARDENED_GOVERNANCE_SCHEMA_VERSION)
        and isinstance(data, Mapping)
    ):
        data = dict(data)
        data.setdefault("lifecycle_transitions", [])
        data.setdefault("workflow_transition_records", [])
        data.setdefault("unresolved_grouping_fields", [])
    raw = _strict(data, CandidateDatasetRecord)
    return CandidateDatasetRecord(
        candidate_id=raw["candidate_id"],
        lifecycle_class=_enum(
            raw["lifecycle_class"], LifecycleClass, "lifecycle_class"
        ),
        origin_lifecycle_class=_enum(
            raw["origin_lifecycle_class"], LifecycleClass, "origin_lifecycle_class"
        ),
        proposed_stratum=raw["proposed_stratum"],
        source_provenance=_source_from_dict(raw["source_provenance"]),
        consent_record=_consent_from_dict(raw["consent_record"]),
        privacy_review=_privacy_from_dict(
            raw["privacy_review"],
            allow_legacy_defaults=(
                schema_version
                in (SCHEMA_VERSION, HARDENED_GOVERNANCE_SCHEMA_VERSION)
            ),
        ),
        document_fingerprint=raw["document_fingerprint"],
        normalised_text_fingerprint=raw["normalised_text_fingerprint"],
        entity_group_id=raw["entity_group_id"],
        template_family_id=raw["template_family_id"],
        underlying_record_id=raw["underlying_record_id"],
        generator_family_id=raw["generator_family_id"],
        translation_group_id=raw["translation_group_id"],
        reporting_period=raw["reporting_period"],
        language=raw["language"],
        media_type=raw["media_type"],
        screening_text=raw["screening_text"],
        eligibility_status=_enum(
            raw["eligibility_status"], EligibilityStatus, "eligibility_status"
        ),
        exclusion_reasons=_strings(raw["exclusion_reasons"], "exclusion_reasons"),
        acquisition_status=_enum(
            raw["acquisition_status"], AcquisitionStatus, "acquisition_status"
        ),
        annotation_status=_enum(
            raw["annotation_status"], AnnotationStatus, "annotation_status"
        ),
        adjudication_status=_enum(
            raw["adjudication_status"], AdjudicationStatus, "adjudication_status"
        ),
        split_eligibility=raw["split_eligibility"],
        workflow_state=_enum(
            raw["workflow_state"], WorkflowState, "workflow_state"
        ),
        workflow_history=tuple(
            _enum(item, WorkflowState, "workflow_history")
            for item in raw["workflow_history"]
        ),
        lifecycle_transitions=tuple(
            _lifecycle_transition_from_dict(item)
            for item in raw["lifecycle_transitions"]
        ),
        workflow_transition_records=tuple(
            _workflow_transition_from_dict(item)
            for item in raw["workflow_transition_records"]
        ),
        unresolved_grouping_fields=_strings(
            raw["unresolved_grouping_fields"],
            "unresolved_grouping_fields",
        ),
    )


def governance_registry_from_dict(data: Any) -> GovernanceRegistry:
    _no_absolute_local_path(data)
    raw = _strict(data, GovernanceRegistry)
    if not isinstance(raw["records"], list):
        raise ContractValidationError("records must be an array")
    if raw["schema_version"] != EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION:
        for record in raw["records"]:
            if not isinstance(record, Mapping):
                raise ContractValidationError(
                    "governance records must be objects"
                )
            history = tuple(
                _enum(item, WorkflowState, "workflow_history")
                for item in record.get("workflow_history", ())
            )
            if history:
                validate_workflow_history(history)
    return GovernanceRegistry(
        schema_version=raw["schema_version"],
        dataset_name=raw["dataset_name"],
        dataset_version=raw["dataset_version"],
        status=raw["status"],
        lifecycle_classes=tuple(
            _enum(item, LifecycleClass, "lifecycle_classes")
            for item in raw["lifecycle_classes"]
        ),
        created_at=_datetime(raw["created_at"], "created_at"),
        intended_uses=_strings(raw["intended_uses"], "intended_uses"),
        prohibited_uses=_strings(raw["prohibited_uses"], "prohibited_uses"),
        maintainer_role=raw["maintainer_role"],
        annotation_process=raw["annotation_process"],
        adjudication_process=raw["adjudication_process"],
        retention_policy=raw["retention_policy"],
        access_restrictions=_strings(
            raw["access_restrictions"], "access_restrictions"
        ),
        redistribution_restrictions=_strings(
            raw["redistribution_restrictions"], "redistribution_restrictions"
        ),
        limitations=_strings(raw["limitations"], "limitations"),
        known_biases=_strings(raw["known_biases"], "known_biases"),
        unresolved_fields=_strings(raw["unresolved_fields"], "unresolved_fields"),
        version_history=_strings(raw["version_history"], "version_history"),
        records=tuple(
            candidate_record_from_dict(
                item,
                schema_version=raw["schema_version"],
            )
            for item in raw["records"]
        ),
    )


def _evidence_from_dict(data: Any) -> EvidenceReference:
    raw = _strict(data, EvidenceReference)
    return EvidenceReference(**raw)


def _fact_from_dict(data: Any) -> CanonicalFact:
    raw = _strict(data, CanonicalFact)
    return CanonicalFact(
        fact_id=raw["fact_id"],
        fact_type=_enum(raw["fact_type"], FactType, "fact_type"),
        label=raw["label"],
        raw_value=raw["raw_value"],
        numeric_value=_optional_decimal(raw["numeric_value"], "numeric_value"),
        unit=raw["unit"],
        currency=raw["currency"],
        period_or_date=raw["period_or_date"],
        evidence_ids=_strings(raw["evidence_ids"], "evidence_ids"),
        derivation_formula=raw["derivation_formula"],
        source_fact_ids=_strings(raw["source_fact_ids"], "source_fact_ids"),
        verification_method=raw["verification_method"],
    )


def _calculation_from_dict(data: Any) -> ExpectedCalculation:
    raw = _strict(data, ExpectedCalculation)
    return ExpectedCalculation(
        calculation_id=raw["calculation_id"],
        label=raw["label"],
        derivation_formula=raw["derivation_formula"],
        source_fact_ids=_strings(
            raw["source_fact_ids"], "source_fact_ids", allow_empty=False
        ),
        expected_value=_decimal(raw["expected_value"], "expected_value"),
        absolute_tolerance=_decimal(
            raw["absolute_tolerance"], "absolute_tolerance"
        ),
        relative_tolerance=_decimal(
            raw["relative_tolerance"], "relative_tolerance"
        ),
        unit=raw["unit"],
        currency=raw["currency"],
    )


def _warning_from_dict(data: Any) -> ExpectedWarning:
    raw = _strict(data, ExpectedWarning)
    return ExpectedWarning(
        warning_id=raw["warning_id"],
        condition=raw["condition"],
        severity=raw["severity"],
        evidence_ids=_strings(raw["evidence_ids"], "evidence_ids"),
    )


def _linked_reference_from_dict(data: Any) -> LinkedGovernanceReference:
    raw = _strict(data, LinkedGovernanceReference)
    return LinkedGovernanceReference(
        reference_id=raw["reference_id"],
        description=raw["description"],
        evidence_ids=_strings(raw["evidence_ids"], "evidence_ids"),
        fact_ids=_strings(raw["fact_ids"], "fact_ids"),
        calculation_ids=_strings(
            raw["calculation_ids"],
            "calculation_ids",
        ),
    )


def _assignment_from_dict(data: Any) -> AnnotationAssignment:
    raw = _strict(data, AnnotationAssignment)
    return AnnotationAssignment(
        assignment_id=raw["assignment_id"],
        record_id=raw["record_id"],
        annotation_schema_version=raw["annotation_schema_version"],
        annotator_id=raw["annotator_id"],
        assigned_at=_datetime(raw["assigned_at"], "assigned_at"),
        completed_at=(
            None
            if raw["completed_at"] is None
            else _datetime(raw["completed_at"], "completed_at")
        ),
        blind=raw["blind"],
        annotation_status=_enum(
            raw["annotation_status"], AnnotationStatus, "annotation_status"
        ),
        quality_control_flags=_strings(
            raw["quality_control_flags"], "quality_control_flags"
        ),
    )


def _annotation_from_dict(
    data: Any,
    *,
    allow_legacy_defaults: bool = True,
) -> AnnotationRecord:
    if allow_legacy_defaults and isinstance(data, Mapping):
        data = dict(data)
        data.setdefault("material_risk_references", [])
        data.setdefault("unsupported_conclusion_boundaries", [])
    raw = _strict(data, AnnotationRecord)
    return AnnotationRecord(
        annotation_id=raw["annotation_id"],
        assignment_id=raw["assignment_id"],
        record_id=raw["record_id"],
        annotation_schema_version=raw["annotation_schema_version"],
        annotator_id=raw["annotator_id"],
        task_stratum=raw["task_stratum"],
        document_type=raw["document_type"],
        canonical_facts=tuple(_fact_from_dict(item) for item in raw["canonical_facts"]),
        evidence_references=tuple(
            _evidence_from_dict(item) for item in raw["evidence_references"]
        ),
        expected_calculations=tuple(
            _calculation_from_dict(item) for item in raw["expected_calculations"]
        ),
        expected_warnings=tuple(
            _warning_from_dict(item) for item in raw["expected_warnings"]
        ),
        material_risks=_strings(raw["material_risks"], "material_risks"),
        ambiguity_notes=_strings(raw["ambiguity_notes"], "ambiguity_notes"),
        prohibited_unsupported_conclusions=_strings(
            raw["prohibited_unsupported_conclusions"],
            "prohibited_unsupported_conclusions",
        ),
        acceptable_response_variations=_strings(
            raw["acceptable_response_variations"],
            "acceptable_response_variations",
        ),
        annotation_confidence=_confidence(
            raw["annotation_confidence"], "annotation_confidence"
        ),
        reviewer_notes=_strings(raw["reviewer_notes"], "reviewer_notes"),
        source_verified=raw["source_verified"],
        completed_at=_datetime(raw["completed_at"], "completed_at"),
        material_risk_references=tuple(
            _linked_reference_from_dict(item)
            for item in raw["material_risk_references"]
        ),
        unsupported_conclusion_boundaries=tuple(
            _linked_reference_from_dict(item)
            for item in raw["unsupported_conclusion_boundaries"]
        ),
    )


def _agreement_from_dict(data: Any) -> AgreementMetric:
    raw = _strict(data, AgreementMetric)
    return AgreementMetric(
        metric=raw["metric"],
        applicable_field=raw["applicable_field"],
        sample_count=raw["sample_count"],
        value=_optional_decimal(raw["value"], "value"),
        exclusions=_strings(raw["exclusions"], "exclusions"),
        warnings=_strings(raw["warnings"], "warnings"),
        calculation_version=raw["calculation_version"],
    )


def _adjudicated_field_resolution_from_dict(
    data: Any,
) -> AdjudicatedFieldResolution:
    raw = _strict(data, AdjudicatedFieldResolution)
    return AdjudicatedFieldResolution(
        field_name=raw["field_name"],
        selected_annotation_id=raw["selected_annotation_id"],
    )


def _adjudication_from_dict(
    data: Any,
    *,
    allow_legacy_defaults: bool = True,
) -> AdjudicationRecord:
    if allow_legacy_defaults and isinstance(data, Mapping):
        data = dict(data)
        data.setdefault("adjudication_id", None)
        data.setdefault("annotation_schema_version", None)
        data.setdefault("resolved_fields", [])
        data.setdefault("field_resolutions", [])
    raw = _strict(data, AdjudicationRecord)
    return AdjudicationRecord(
        record_id=raw["record_id"],
        disputed_fields=_strings(
            raw["disputed_fields"], "disputed_fields", allow_empty=False
        ),
        independent_annotation_ids=_strings(
            raw["independent_annotation_ids"],
            "independent_annotation_ids",
            allow_empty=False,
        ),
        resolution=raw["resolution"],
        resolution_rationale=raw["resolution_rationale"],
        adjudicator_id=raw["adjudicator_id"],
        escalation_status=_enum(
            raw["escalation_status"], EscalationStatus, "escalation_status"
        ),
        confidence=_confidence(raw["confidence"]),
        timestamp=_datetime(raw["timestamp"], "timestamp"),
        adjudication_id=raw["adjudication_id"],
        annotation_schema_version=raw["annotation_schema_version"],
        resolved_fields=_strings(
            raw["resolved_fields"], "resolved_fields", allow_empty=True
        ),
        field_resolutions=tuple(
            _adjudicated_field_resolution_from_dict(item)
            for item in raw["field_resolutions"]
        ),
    )


def _gold_from_dict(
    data: Any,
    *,
    allow_legacy_defaults: bool = True,
) -> GoldAnnotation:
    if allow_legacy_defaults and isinstance(data, Mapping):
        data = dict(data)
        data.setdefault("material_risk_references", [])
        data.setdefault("unsupported_conclusion_boundaries", [])
        data.setdefault("adjudication_id", None)
        data.setdefault("adjudication_digest", None)
        data.setdefault("resolved_fields", [])
        data.setdefault("document_type", None)
    raw = _strict(data, GoldAnnotation)
    return GoldAnnotation(
        record_id=raw["record_id"],
        task_stratum=raw["task_stratum"],
        canonical_facts=tuple(_fact_from_dict(item) for item in raw["canonical_facts"]),
        evidence_references=tuple(
            _evidence_from_dict(item) for item in raw["evidence_references"]
        ),
        expected_calculations=tuple(
            _calculation_from_dict(item) for item in raw["expected_calculations"]
        ),
        expected_warnings=tuple(
            _warning_from_dict(item) for item in raw["expected_warnings"]
        ),
        material_risks=_strings(raw["material_risks"], "material_risks"),
        acceptable_answer_boundaries=_strings(
            raw["acceptable_answer_boundaries"], "acceptable_answer_boundaries"
        ),
        prohibited_unsupported_conclusions=_strings(
            raw["prohibited_unsupported_conclusions"],
            "prohibited_unsupported_conclusions",
        ),
        ambiguity_notes=_strings(raw["ambiguity_notes"], "ambiguity_notes"),
        annotation_version=raw["annotation_version"],
        annotator_ids=_strings(raw["annotator_ids"], "annotator_ids"),
        adjudication_status=_enum(
            raw["adjudication_status"], AdjudicationStatus, "adjudication_status"
        ),
        final_adjudicator_id=raw["final_adjudicator_id"],
        agreement_metrics=tuple(
            _agreement_from_dict(item) for item in raw["agreement_metrics"]
        ),
        finalisation_timestamp=_datetime(
            raw["finalisation_timestamp"], "finalisation_timestamp"
        ),
        quality_checked=raw["quality_checked"],
        adjudication_rationale=raw["adjudication_rationale"],
        material_risk_references=tuple(
            _linked_reference_from_dict(item)
            for item in raw["material_risk_references"]
        ),
        unsupported_conclusion_boundaries=tuple(
            _linked_reference_from_dict(item)
            for item in raw["unsupported_conclusion_boundaries"]
        ),
        adjudication_id=raw["adjudication_id"],
        adjudication_digest=raw["adjudication_digest"],
        resolved_fields=_strings(
            raw["resolved_fields"], "resolved_fields", allow_empty=True
        ),
        document_type=raw["document_type"],
    )


def annotation_bundle_from_dict(data: Any) -> AnnotationBundle:
    _no_absolute_local_path(data)
    raw = _strict(data, AnnotationBundle)
    if raw["schema_version"] == EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION:
        for name, values, expected in (
            ("assignments", raw["assignments"], set(AnnotationAssignment.__dataclass_fields__)),
            ("annotations", raw["annotations"], set(AnnotationRecord.__dataclass_fields__)),
            ("adjudications", raw["adjudications"], set(AdjudicationRecord.__dataclass_fields__)),
            ("gold records", raw["gold_annotations"], set(GoldAnnotation.__dataclass_fields__)),
        ):
            for item in values:
                if not isinstance(item, Mapping) or set(item) != expected:
                    raise ContractValidationError(
                        f"schema 3.0.0 {name} require every evidence-binding field"
                    )
    legacy = raw["schema_version"] != EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION
    return AnnotationBundle(
        schema_version=raw["schema_version"],
        bundle_id=raw["bundle_id"],
        lifecycle_class=_enum(
            raw["lifecycle_class"], LifecycleClass, "lifecycle_class"
        ),
        assignments=tuple(_assignment_from_dict(item) for item in raw["assignments"]),
        annotations=tuple(
            _annotation_from_dict(item, allow_legacy_defaults=legacy)
            for item in raw["annotations"]
        ),
        adjudications=tuple(
            _adjudication_from_dict(item, allow_legacy_defaults=legacy)
            for item in raw["adjudications"]
        ),
        gold_annotations=tuple(
            _gold_from_dict(item, allow_legacy_defaults=legacy)
            for item in raw["gold_annotations"]
        ),
    )


def _split_allocation_from_dict(data: Any) -> SplitAllocation:
    raw = _strict(data, SplitAllocation)
    return SplitAllocation(
        split_label=raw["split_label"],
        proportion=_optional_decimal(raw["proportion"], "proportion"),
        fixed_count=raw["fixed_count"],
        protected_holdout=raw["protected_holdout"],
        final_evaluation=raw["final_evaluation"],
    )


def split_policy_from_dict(data: Any) -> DatasetSplitPolicy:
    _no_absolute_local_path(data)
    if isinstance(data, Mapping):
        data = dict(data)
        if data.get("policy_version") == "1.0.0":
            data.setdefault("field_registry_version", "1.0.0")
            data.setdefault("balance_tolerance", "1")
            data.setdefault("required_pilot_strata", [])
            data.setdefault("amendment_reason", None)
            data.setdefault("amendment_reviewer_id", None)
            data.setdefault("amendment_timestamp", None)
            data.setdefault("previous_assignment_sha256", None)
        if data.get("policy_version") in ("1.0.0", "2.0.0"):
            data.setdefault("previous_policy_version", None)
            data.setdefault("changed_assignment_record_ids", [])
            data.setdefault("previous_policy_sha256", None)
            data.setdefault("previous_policy_semantic_sha256", None)
            data.setdefault("prior_verified_state_sha256", None)
    raw = _strict(data, DatasetSplitPolicy)
    policy = DatasetSplitPolicy(
        policy_version=raw["policy_version"],
        allowed_lifecycle_classes=tuple(
            _enum(item, LifecycleClass, "allowed_lifecycle_classes")
            for item in raw["allowed_lifecycle_classes"]
        ),
        split_allocations=tuple(
            _split_allocation_from_dict(item) for item in raw["split_allocations"]
        ),
        balancing_fields=_strings(raw["balancing_fields"], "balancing_fields"),
        grouping_fields=_strings(raw["grouping_fields"], "grouping_fields"),
        random_seed=raw["random_seed"],
        deterministic_algorithm_version=raw[
            "deterministic_algorithm_version"
        ],
        protected_holdout_rules=_strings(
            raw["protected_holdout_rules"], "protected_holdout_rules"
        ),
        leakage_threshold=_decimal(
            raw["leakage_threshold"], "leakage_threshold"
        ),
        amendment_process=raw["amendment_process"],
        amendment_id=raw["amendment_id"],
        field_registry_version=raw["field_registry_version"],
        balance_tolerance=_decimal(
            raw["balance_tolerance"],
            "balance_tolerance",
        ),
        required_pilot_strata=_strings(
            raw["required_pilot_strata"],
            "required_pilot_strata",
        ),
        amendment_reason=raw["amendment_reason"],
        amendment_reviewer_id=raw["amendment_reviewer_id"],
        amendment_timestamp=(
            None
            if raw["amendment_timestamp"] is None
            else _datetime(raw["amendment_timestamp"], "amendment_timestamp")
        ),
        previous_assignment_sha256=raw["previous_assignment_sha256"],
        previous_policy_version=raw["previous_policy_version"],
        changed_assignment_record_ids=_strings(
            raw["changed_assignment_record_ids"],
            "changed_assignment_record_ids",
            allow_empty=True,
        ),
        previous_policy_sha256=raw["previous_policy_sha256"],
        previous_policy_semantic_sha256=raw[
            "previous_policy_semantic_sha256"
        ],
        prior_verified_state_sha256=raw["prior_verified_state_sha256"],
    )
    if (
        policy.deterministic_algorithm_version == "2.0.0"
        and any(item.protected_holdout for item in policy.split_allocations)
    ):
        if policy.balancing_fields != REQUIRED_PROTECTED_BALANCING_FIELDS:
            raise ContractValidationError(
                "protected split policy is missing the mandatory balancing profile"
            )
        if policy.grouping_fields != REQUIRED_PROTECTED_GROUPING_FIELDS:
            raise ContractValidationError(
                "protected split policy is missing the mandatory grouping profile"
            )
    return policy


def split_assignment_from_dict(
    data: Any,
    *,
    schema_version: str = SCHEMA_VERSION,
) -> DatasetSplitAssignment:
    if (
        schema_version
        in (SCHEMA_VERSION, HARDENED_GOVERNANCE_SCHEMA_VERSION)
        and isinstance(data, Mapping)
    ):
        data = dict(data)
        data.setdefault("previous_assignment_digest", None)
        data.setdefault("amendment_reason", None)
        data.setdefault("amendment_reviewer_id", None)
        data.setdefault("amendment_timestamp", None)
    raw = _strict(data, DatasetSplitAssignment)
    return DatasetSplitAssignment(
        record_id=raw["record_id"],
        assigned_split=raw["assigned_split"],
        group_ids=_strings(raw["group_ids"], "group_ids", allow_empty=False),
        assignment_reason=raw["assignment_reason"],
        policy_version=raw["policy_version"],
        seed=raw["seed"],
        assignment_digest=raw["assignment_digest"],
        protected_holdout=raw["protected_holdout"],
        amendment_id=raw["amendment_id"],
        previous_assignment_digest=raw["previous_assignment_digest"],
        amendment_reason=raw["amendment_reason"],
        amendment_reviewer_id=raw["amendment_reviewer_id"],
        amendment_timestamp=(
            None
            if raw["amendment_timestamp"] is None
            else _datetime(raw["amendment_timestamp"], "amendment_timestamp")
        ),
    )


def _leakage_pair_from_dict(data: Any) -> LeakagePair:
    raw = _strict(data, LeakagePair)
    return LeakagePair(
        first_record_id=raw["first_record_id"],
        second_record_id=raw["second_record_id"],
        score=_decimal(raw["score"], "score"),
        reason=raw["reason"],
        crosses_split_boundary=raw["crosses_split_boundary"],
    )


def _split_level_count_from_dict(data: Any) -> SplitLevelCount:
    raw = _strict(data, SplitLevelCount)
    return SplitLevelCount(
        split_label=raw["split_label"],
        count=raw["count"],
    )


def _leakage_dimension_from_dict(data: Any) -> LeakageDimensionReport:
    raw = _strict(data, LeakageDimensionReport)
    return LeakageDimensionReport(
        dimension=raw["dimension"],
        executed=raw["executed"],
        input_count=raw["input_count"],
        inspected_count=raw["inspected_count"],
        coverage=_decimal(raw["coverage"], "coverage"),
        parameters=_strings(raw["parameters"], "parameters"),
        finding_count=raw["finding_count"],
        warnings=_strings(raw["warnings"], "warnings"),
        status=raw["status"],
    )


def leakage_audit_from_dict(data: Any) -> LeakageAuditResult:
    """Strictly parse every material field of a persisted leakage result."""
    raw = _strict(data, LeakageAuditResult)
    return LeakageAuditResult(
        audit_id=raw["audit_id"],
        dataset_version=raw["dataset_version"],
        exact_duplicates=tuple(
            _leakage_pair_from_dict(item) for item in raw["exact_duplicates"]
        ),
        normalised_duplicates=tuple(
            _leakage_pair_from_dict(item)
            for item in raw["normalised_duplicates"]
        ),
        near_duplicate_pairs=tuple(
            _leakage_pair_from_dict(item)
            for item in raw["near_duplicate_pairs"]
        ),
        group_leakage=_strings(raw["group_leakage"], "group_leakage"),
        entity_leakage=_strings(raw["entity_leakage"], "entity_leakage"),
        template_leakage=_strings(
            raw["template_leakage"], "template_leakage"
        ),
        source_family_leakage=_strings(
            raw["source_family_leakage"], "source_family_leakage"
        ),
        reporting_period_leakage=_strings(
            raw["reporting_period_leakage"], "reporting_period_leakage"
        ),
        generator_family_leakage=_strings(
            raw["generator_family_leakage"], "generator_family_leakage"
        ),
        translation_or_reformat_leakage=_strings(
            raw["translation_or_reformat_leakage"],
            "translation_or_reformat_leakage",
        ),
        split_level_counts=tuple(
            _split_level_count_from_dict(item)
            for item in raw["split_level_counts"]
        ),
        severity=raw["severity"],
        passed=raw["passed"],
        warnings=_strings(raw["warnings"], "warnings"),
        algorithm_version=raw["algorithm_version"],
        algorithm_parameters=_strings(
            raw["algorithm_parameters"], "algorithm_parameters"
        ),
        timestamp=_datetime(raw["timestamp"], "timestamp"),
        audit_digest=raw["audit_digest"],
        registry_sha256=raw["registry_sha256"],
        eligible_record_set_sha256=raw["eligible_record_set_sha256"],
        content_fingerprints_sha256=raw["content_fingerprints_sha256"],
        group_identifiers_sha256=raw["group_identifiers_sha256"],
        assignments_sha256=raw["assignments_sha256"],
        normalization_version=raw["normalization_version"],
        shingle_size=raw["shingle_size"],
        near_duplicate_threshold=_decimal(
            raw["near_duplicate_threshold"],
            "near_duplicate_threshold",
        ),
        exclusion_rules=_strings(raw["exclusion_rules"], "exclusion_rules"),
        eligible_record_count=raw["eligible_record_count"],
        inspected_record_count=raw["inspected_record_count"],
        uninspectable_record_count=raw["uninspectable_record_count"],
        coverage_ratio=_decimal(raw["coverage_ratio"], "coverage_ratio"),
        missing_coverage_reasons=_strings(
            raw["missing_coverage_reasons"],
            "missing_coverage_reasons",
        ),
        dimensions=tuple(
            _leakage_dimension_from_dict(item)
            for item in raw["dimensions"]
        ),
        qualification_status=raw["qualification_status"],
        registry_created_at=_datetime(
            raw["registry_created_at"], "registry_created_at"
        ),
        dataset_id=raw["dataset_id"],
    )


def preregistration_snapshot_from_dict(data: Any) -> PreregistrationSnapshot:
    _no_absolute_local_path(data)
    raw = _strict(data, PreregistrationSnapshot)
    return PreregistrationSnapshot(
        snapshot_version=raw["snapshot_version"],
        protocol_version=raw["protocol_version"],
        protocol_reference=raw["protocol_reference"],
        protocol_sha256=raw["protocol_sha256"],
        protocol_semantic_sha256=raw["protocol_semantic_sha256"],
        dataset_policy_version=raw["dataset_policy_version"],
        dataset_policy_hashes=_strings(
            raw["dataset_policy_hashes"], "dataset_policy_hashes"
        ),
        annotation_schema_version=raw["annotation_schema_version"],
        annotation_schema_reference=raw["annotation_schema_reference"],
        annotation_schema_sha256=raw["annotation_schema_sha256"],
        split_policy_version=raw["split_policy_version"],
        split_policy_reference=raw["split_policy_reference"],
        split_policy_sha256=raw["split_policy_sha256"],
        metric_registry_sha256=raw["metric_registry_sha256"],
        research_question=raw["research_question"],
        hypotheses=_strings(raw["hypotheses"], "hypotheses"),
        primary_variants=_strings(raw["primary_variants"], "primary_variants"),
        optional_variants=_strings(raw["optional_variants"], "optional_variants"),
        primary_outcomes=_strings(raw["primary_outcomes"], "primary_outcomes"),
        comparison_regimes=_strings(
            raw["comparison_regimes"], "comparison_regimes"
        ),
        pilot_documents_total=raw["pilot_documents_total"],
        pilot_documents_per_stratum=raw["pilot_documents_per_stratum"],
        main_study_power_analysis_policy=raw[
            "main_study_power_analysis_policy"
        ],
        statistical_plan=_strings(raw["statistical_plan"], "statistical_plan"),
        exclusions=_strings(raw["exclusions"], "exclusions"),
        failure_handling_policy=_strings(
            raw["failure_handling_policy"], "failure_handling_policy"
        ),
        amendment_policy=raw["amendment_policy"],
        creation_timestamp=_datetime(
            raw["creation_timestamp"], "creation_timestamp"
        ),
        status=raw["status"],
        blockers=_strings(raw["blockers"], "blockers"),
        result_claims=_strings(raw["result_claims"], "result_claims"),
        external_registration_reference=raw["external_registration_reference"],
    )


DATASET_CONTRACT_TYPES = (
    SourceProvenance,
    LifecycleTransition,
    WorkflowTransitionRecord,
    ConsentRecord,
    PrivacyException,
    PrivacyReview,
    CandidateDatasetRecord,
    GovernanceRegistry,
    AnnotationAssignment,
    EvidenceReference,
    CanonicalFact,
    ExpectedCalculation,
    ExpectedWarning,
    LinkedGovernanceReference,
    AnnotationRecord,
    AdjudicatedFieldResolution,
    AdjudicationRecord,
    AgreementMetric,
    GoldAnnotation,
    AnnotationBundle,
    SplitAllocation,
    DatasetSplitPolicy,
    DatasetSplitAssignment,
    LeakagePair,
    SplitLevelCount,
    LeakageDimensionReport,
    LeakageAuditResult,
    PreregistrationSnapshot,
)


def dataset_contract_to_dict(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple):
        return [dataset_contract_to_dict(item) for item in value]
    if isinstance(value, list):
        return [dataset_contract_to_dict(item) for item in value]
    if isinstance(value, Mapping):
        return {
            str(key): dataset_contract_to_dict(item)
            for key, item in value.items()
        }
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, DATASET_CONTRACT_TYPES):
        return {
            item.name: dataset_contract_to_dict(getattr(value, item.name))
            for item in fields(value)
        }
    raise TypeError(f"unsupported dataset contract value: {type(value).__name__}")


def deterministic_json(value: Any) -> str:
    return json.dumps(
        dataset_contract_to_dict(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _load_json(path: Path, description: str) -> Any:
    try:
        payload = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ContractValidationError(f"{description} was not found") from exc
    except (OSError, UnicodeError) as exc:
        raise ContractValidationError(
            f"{description} could not be read safely"
        ) from exc
    try:
        return json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ContractValidationError(f"{description} contains invalid JSON") from exc


def load_governance_registry(path: Path) -> GovernanceRegistry:
    return governance_registry_from_dict(_load_json(path, "governance registry"))


def load_annotation_bundle(path: Path) -> AnnotationBundle:
    return annotation_bundle_from_dict(_load_json(path, "annotation bundle"))


def load_split_policy(path: Path) -> DatasetSplitPolicy:
    return split_policy_from_dict(_load_json(path, "split policy"))


def load_split_assignments(path: Path) -> Tuple[DatasetSplitAssignment, ...]:
    data = _load_json(path, "split assignments")
    _no_absolute_local_path(data)
    legacy_fields = {"schema_version", "assignments", "balance_report"}
    evidence_bound_fields = {
        "schema_version",
        "dataset_id",
        "dataset_version",
        "policy_version",
        "field_registry_version",
        "algorithm_version",
        "generated_at",
        "target_record_ids",
        "assignment_set_sha256",
        "assignments",
        "balance_report",
    }
    if (
        not isinstance(data, Mapping)
        or (
            not set(data).issubset(legacy_fields)
            and set(data) != evidence_bound_fields
        )
        or not {"schema_version", "assignments"}.issubset(data)
    ):
        raise ContractValidationError(
            "split assignments have invalid top-level fields"
        )
    if data["schema_version"] not in SUPPORTED_GOVERNANCE_SCHEMA_VERSIONS:
        raise ContractValidationError("unsupported split assignment schema_version")
    if not isinstance(data["assignments"], list):
        raise ContractValidationError("assignments must be an array")
    assignments = tuple(
        split_assignment_from_dict(
            item,
            schema_version=data["schema_version"],
        )
        for item in data["assignments"]
    )
    _unique([item.record_id for item in assignments], "split assignment record IDs")
    return assignments


def load_leakage_audit(path: Path) -> LeakageAuditResult:
    return leakage_audit_from_dict(_load_json(path, "leakage audit"))


def load_preregistration_snapshot(path: Path) -> PreregistrationSnapshot:
    return preregistration_snapshot_from_dict(
        _load_json(path, "preregistration snapshot")
    )
