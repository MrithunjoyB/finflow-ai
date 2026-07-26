"""Governance validation and privacy-screening aids for candidate datasets."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    CandidateDatasetRecord,
    ConsentStatus,
    EligibilityStatus,
    GovernanceRegistry,
    LifecycleClass,
    PresenceStatus,
    RedactionStatus,
    ReviewDecision,
    load_governance_registry,
)


PRIVACY_SCREENING_VERSION = "1.0.0"
_SCREENING_PATTERNS = (
    ("contact_email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("contact_phone", re.compile(r"(?<!\d)(?:\+\d{1,3}[- ]?)?\d{3}[- ]?\d{3}[- ]?\d{4}(?!\d)")),
    ("account_or_customer_identifier", re.compile(r"\b(?:account|customer|client)[ _-]?(?:id|number|no)\b", re.I)),
    ("employee_identifier", re.compile(r"\bemployee[ _-]?(?:id|number|no)\b", re.I)),
    ("vendor_identifier", re.compile(r"\bvendor[ _-]?(?:id|number|no)\b", re.I)),
    ("bank_or_payment_detail", re.compile(r"\b(?:iban|swift|routing number|bank account|card number)\b", re.I)),
    ("private_contract_language", re.compile(r"\b(?:confidential|non-disclosure|private contract)\b", re.I)),
)


@dataclass(frozen=True)
class PrivacyScreeningResult:
    calculation_version: str
    flags: Tuple[str, ...]
    warning: str


def screen_privacy_text(text: str) -> PrivacyScreeningResult:
    """Flag obvious sensitive markers without claiming legal or complete PII review."""
    flags = tuple(
        name for name, pattern in _SCREENING_PATTERNS if pattern.search(text or "")
    )
    return PrivacyScreeningResult(
        calculation_version=PRIVACY_SCREENING_VERSION,
        flags=flags,
        warning=(
            "Automated screening is incomplete and is not legal advice; human "
            "privacy review is required for every non-synthetic candidate."
        ),
    )


def validate_consent_at(
    record: CandidateDatasetRecord,
    evaluated_at: datetime,
    intended_use: str,
) -> None:
    """Evaluate consent at a recorded instant without consulting wall-clock time."""
    if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
        raise ContractValidationError(
            "governance evaluation timestamp must be timezone-aware"
        )
    consent = record.consent_record
    if not consent.consent_required:
        return
    if consent.consent_status is not ConsentStatus.GRANTED:
        raise ContractValidationError(
            f"record {record.candidate_id} consent status blocks eligibility"
        )
    if consent.expiration_date is None:
        raise ContractValidationError(
            f"record {record.candidate_id} required consent has unknown expiry"
        )
    expiry_exclusive = datetime.combine(
        consent.expiration_date + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )
    if evaluated_at.astimezone(timezone.utc) >= expiry_exclusive:
        raise ContractValidationError(
            f"record {record.candidate_id} consent expired before evaluation"
        )
    if intended_use not in consent.permitted_research_uses:
        raise ContractValidationError(
            f"record {record.candidate_id} consent scope does not cover target use"
        )
    if intended_use in consent.prohibited_uses:
        raise ContractValidationError(
            f"record {record.candidate_id} consent prohibits target use"
        )


def validate_privacy_eligibility(record: CandidateDatasetRecord) -> None:
    review = record.privacy_review
    if record.eligibility_status is not EligibilityStatus.ELIGIBLE:
        return
    if review.decision is not ReviewDecision.APPROVED:
        raise ContractValidationError(
            f"record {record.candidate_id} lacks privacy approval"
        )
    if (
        review.pii_presence is PresenceStatus.UNKNOWN
        or review.sensitive_financial_information_presence
        is PresenceStatus.UNKNOWN
    ):
        raise ContractValidationError(
            f"record {record.candidate_id} has unresolved privacy presence"
        )
    sensitive = (
        review.pii_presence
        in (PresenceStatus.SUSPECTED, PresenceStatus.CONFIRMED)
        or review.sensitive_financial_information_presence
        in (PresenceStatus.SUSPECTED, PresenceStatus.CONFIRMED)
    )
    redacted = (
        review.redaction_required
        and review.redaction_status is RedactionStatus.COMPLETED
    )
    if sensitive and not (redacted or review.approved_exception is not None):
        raise ContractValidationError(
            f"record {record.candidate_id} sensitive content lacks redaction "
            "or an approved exception"
        )


def validate_governance_registry_at(
    registry: GovernanceRegistry,
    *,
    evaluated_at: datetime,
    intended_use: str,
) -> GovernanceRegistry:
    if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
        raise ContractValidationError(
            "governance evaluation timestamp must be timezone-aware"
        )
    for record in registry.records:
        if record.eligibility_status is EligibilityStatus.ELIGIBLE:
            validate_consent_at(record, evaluated_at, intended_use)
            validate_privacy_eligibility(record)
    return registry


def validate_governance_temporal_authority(
    registry: GovernanceRegistry,
    *,
    evaluated_at: datetime,
    exception_authority_roles: Tuple[str, ...],
) -> None:
    """Require every registry-side supporting event to predate evaluation."""
    if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
        raise ContractValidationError(
            "governance evaluation timestamp must be timezone-aware"
        )
    if registry.created_at > evaluated_at:
        raise ContractValidationError("registry creation is future-dated")
    for record in registry.records:
        timestamped = (
            ("source review", record.source_provenance.reviewed_at),
            ("consent review", record.consent_record.reviewed_at),
            ("privacy review", record.privacy_review.reviewed_at),
        )
        for label, timestamp in timestamped:
            if timestamp > evaluated_at:
                raise ContractValidationError(
                    f"record {record.candidate_id} {label} evidence is future-dated"
                )
        acquisition_instant = datetime.combine(
            record.source_provenance.acquisition_date,
            time.min,
            tzinfo=timezone.utc,
        )
        if acquisition_instant > evaluated_at.astimezone(timezone.utc):
            raise ContractValidationError(
                f"record {record.candidate_id} acquisition evidence is future-dated"
            )
        exception = record.privacy_review.approved_exception
        if exception is not None:
            if exception.approved_at > evaluated_at:
                raise ContractValidationError(
                    f"record {record.candidate_id} privacy exception is future-dated"
                )
            if exception.authority not in exception_authority_roles:
                raise ContractValidationError(
                    f"record {record.candidate_id} privacy exception authority "
                    "is not policy-authorised"
                )
        for transition in (
            tuple(record.lifecycle_transitions)
            + tuple(record.workflow_transition_records)
        ):
            if transition.timestamp > evaluated_at:
                raise ContractValidationError(
                    f"record {record.candidate_id} lifecycle evidence is future-dated"
                )


def validate_governance(
    path: Path,
    *,
    evaluated_at: Optional[datetime] = None,
    intended_use: str = "governance_development",
) -> GovernanceRegistry:
    """Load and strictly validate a governance registry without mutating it."""
    registry = load_governance_registry(path)
    return validate_governance_registry_at(
        registry,
        evaluated_at=evaluated_at or registry.created_at,
        intended_use=intended_use,
    )


def governance_summary(registry: GovernanceRegistry) -> dict:
    lifecycle_counts = {
        item.value: sum(
            record.lifecycle_class is item for record in registry.records
        )
        for item in LifecycleClass
    }
    eligible = sum(record.split_eligibility for record in registry.records)
    return {
        "dataset_name": registry.dataset_name,
        "dataset_version": registry.dataset_version,
        "status": registry.status,
        "record_count": len(registry.records),
        "split_eligible_count": eligible,
        "lifecycle_counts": lifecycle_counts,
        "automated_privacy_screening_complete": False,
    }


def collect_screening_flags(texts: Iterable[str]) -> Tuple[str, ...]:
    return tuple(
        sorted(
            {
                flag
                for text in texts
                for flag in screen_privacy_text(text).flags
            }
        )
    )
