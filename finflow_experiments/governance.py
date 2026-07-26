"""Governance validation and privacy-screening aids for candidate datasets."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Tuple

from finflow_core.dataset_contracts import (
    GovernanceRegistry,
    LifecycleClass,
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


def validate_governance(path: Path) -> GovernanceRegistry:
    """Load and strictly validate a governance registry without mutating it."""
    return load_governance_registry(path)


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
