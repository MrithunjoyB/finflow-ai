"""Deterministic, leakage-aware, group-first dataset split planning."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, fields
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple
from weakref import WeakKeyDictionary

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    CandidateDatasetRecord,
    DatasetSplitAssignment,
    DatasetSplitPolicy,
    GovernanceRegistry,
    LifecycleClass,
    SplitAllocation,
    dataset_contract_to_dict,
    load_split_policy,
)

from .leakage import related_pair_reasons


ALGORITHM_VERSION = "2.0.0"
LEGACY_ALGORITHM_VERSION = "1.0.0"
PROTOCOL_PILOT_STRATA = (
    "revenue_performance",
    "expense_cost_control",
    "invoice_payables",
    "cashflow_liquidity",
    "marketing_finance",
    "mixed_ambiguous",
)
UNRESOLVED_IDENTITY_VALUES = {
    "unknown",
    "unresolved",
    "__unknown__",
    "__unresolved__",
    "not_known",
    "pending",
    "tbd",
}


@dataclass(frozen=True, eq=False)
class _PriorVerifiedStateProof:
    dataset_id: str
    dataset_version: str
    target_lifecycle: str
    target_mode: str
    target_use: str
    execution_mode: str
    target_record_ids: Tuple[str, ...]
    registry_sha256: str
    registry_semantic_sha256: str
    split_policy_version: str
    split_policy_sha256: str
    split_policy_semantic_sha256: str
    field_registry_version: str
    field_registry_sha256: str
    field_registry_semantic_sha256: str
    assignment_artifact_sha256: str
    assignment_set_sha256: str
    manifest_sha256: str
    readiness_digest: str
    evaluation_timestamp: str
    runtime_commit_sha: str
    runtime_source_sha256: str
    runtime_source_files: Tuple[str, ...]
    claim_artifact_sha256: str


_ISSUED_PRIOR_STATE_PROOFS: "WeakKeyDictionary[_PriorVerifiedStateProof, str]" = (
    WeakKeyDictionary()
)


def _prior_proof_identity(proof: _PriorVerifiedStateProof) -> str:
    payload = {
        definition.name: dataset_contract_to_dict(
            getattr(proof, definition.name)
        )
        for definition in fields(proof)
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def _issue_prior_verified_state_proof(
    **bindings: Any,
) -> _PriorVerifiedStateProof:
    """Issue an out-of-object capability after evaluator-owned verification."""
    proof = _PriorVerifiedStateProof(**bindings)
    _ISSUED_PRIOR_STATE_PROOFS[proof] = _prior_proof_identity(proof)
    return proof


def _require_prior_verified_state_proof(
    proof: Any,
) -> _PriorVerifiedStateProof:
    if (
        type(proof) is not _PriorVerifiedStateProof
        or _ISSUED_PRIOR_STATE_PROOFS.get(proof)
        != _prior_proof_identity(proof)
    ):
        raise ContractValidationError(
            "protected reassignment requires an evaluator-issued prior "
            "verified-state proof"
        )
    return proof

_GROUP_REASON_BY_FIELD = {
    "document_fingerprint": "exact_document_hash",
    "normalised_text_fingerprint": "normalised_text_hash",
    "near_duplicate_text": "near_duplicate_text",
    "entity_group_id": "entity_group",
    "template_family_id": "template_family",
    "source_family_id": "source_family",
    "underlying_record_id": "underlying_record",
    "reporting_period_with_entity": "reporting_period",
    "generator_family_id": "generator_family",
    "translation_group_id": "translation_or_reformat",
}


class _UnionFind:
    def __init__(self, identifiers: Iterable[str]) -> None:
        self.parent = {identifier: identifier for identifier in identifiers}

    def find(self, item: str) -> str:
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, first: str, second: str) -> None:
        left = self.find(first)
        right = self.find(second)
        if left != right:
            self.parent[max(left, right)] = min(left, right)


def _related_components(
    records: Sequence[CandidateDatasetRecord],
    threshold: Decimal,
    grouping_fields: Sequence[str],
) -> Tuple[Tuple[CandidateDatasetRecord, ...], ...]:
    ordered = sorted(records, key=lambda item: item.candidate_id)
    groups = _UnionFind(item.candidate_id for item in ordered)
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            reasons = set(
                related_pair_reasons(
                    first,
                    second,
                    near_duplicate_threshold=threshold,
                )
            )
            if any(
                _GROUP_REASON_BY_FIELD[field] in reasons
                for field in grouping_fields
            ):
                groups.union(first.candidate_id, second.candidate_id)
    components: Dict[str, List[CandidateDatasetRecord]] = defaultdict(list)
    for record in ordered:
        components[groups.find(record.candidate_id)].append(record)
    return tuple(
        tuple(components[key])
        for key in sorted(components)
    )


def _stable_rank(seed: int, component: Sequence[CandidateDatasetRecord]) -> str:
    identity = ",".join(item.candidate_id for item in component)
    return hashlib.sha256(f"{seed}:{identity}".encode("utf-8")).hexdigest()


def _target_counts(
    total: int, allocations: Sequence[SplitAllocation]
) -> Dict[str, int]:
    if all(item.fixed_count is not None for item in allocations):
        targets = {
            item.split_label: int(item.fixed_count)  # type: ignore[arg-type]
            for item in allocations
        }
        if sum(targets.values()) != total:
            raise ContractValidationError(
                "fixed split counts must equal the eligible record count"
            )
        return targets
    targets: Dict[str, int] = {}
    remaining = total
    for allocation in allocations[:-1]:
        count = int(
            (Decimal(total) * allocation.proportion).to_integral_value(
                rounding="ROUND_FLOOR"
            )
        )
        targets[allocation.split_label] = count
        remaining -= count
    targets[allocations[-1].split_label] = remaining
    return targets


def _assignment_digest(
    record: CandidateDatasetRecord,
    split_label: str,
    policy: DatasetSplitPolicy,
    protected: bool,
) -> str:
    if policy.deterministic_algorithm_version == LEGACY_ALGORITHM_VERSION:
        payload = {
            "record_id": record.candidate_id,
            "assigned_split": split_label,
            "group_ids": list(record.related_group_ids),
            "assignment_reason": (
                "deterministic group-first assignment; all related identifiers remain together"
            ),
            "policy_version": policy.policy_version,
            "field_registry_version": policy.field_registry_version,
            "balancing_fields": list(policy.balancing_fields),
            "grouping_fields": list(policy.grouping_fields),
            "balance_tolerance": str(policy.balance_tolerance),
            "seed": policy.random_seed,
            "protected_holdout": protected,
            "amendment_id": policy.amendment_id,
        }
    else:
        payload = {
            "record_id": record.candidate_id,
            "lifecycle_class": record.lifecycle_class.value,
            "origin_lifecycle_class": record.origin_lifecycle_class.value,
            "stratum": record.proposed_stratum,
            "media_type": record.media_type,
            "source_type": record.source_provenance.source_type,
            "data_classification": (
                record.privacy_review.data_classification.value
            ),
            "entity_group_id": record.entity_group_id,
            "template_family_id": record.template_family_id,
            "source_family_id": record.source_provenance.source_family_id,
            "underlying_record_id": record.underlying_record_id,
            "reporting_period": record.reporting_period,
            "generator_family_id": record.generator_family_id,
            "translation_group_id": record.translation_group_id,
            "document_fingerprint": record.document_fingerprint,
            "normalised_text_fingerprint": (
                record.normalised_text_fingerprint
            ),
            "declared_balancing_values": {
                field: _field_value(record, field)
                for field in policy.balancing_fields
            },
            "declared_grouping_values": {
                field: _group_value(record, field)
                for field in policy.grouping_fields
            },
            "unresolved_grouping_fields": list(
                record.unresolved_grouping_fields
            ),
            "assigned_split": split_label,
            "group_ids": list(
                _declared_group_ids(record, policy.grouping_fields)
            ),
            "assignment_reason": (
                "deterministic group-first assignment; all related identifiers remain together"
            ),
            "policy_version": policy.policy_version,
            "field_registry_version": policy.field_registry_version,
            "algorithm_version": policy.deterministic_algorithm_version,
            "allowed_lifecycle_classes": [
                item.value for item in policy.allowed_lifecycle_classes
            ],
            "balancing_fields": list(policy.balancing_fields),
            "grouping_fields": list(policy.grouping_fields),
            "split_allocations": dataset_contract_to_dict(
                policy.split_allocations
            ),
            "balance_tolerance": str(policy.balance_tolerance),
            "leakage_threshold": str(policy.leakage_threshold),
            "protected_holdout_rules": list(
                policy.protected_holdout_rules
            ),
            "required_pilot_strata": list(policy.required_pilot_strata),
            "seed": policy.random_seed,
            "protected_holdout": protected,
            "amendment_id": policy.amendment_id,
            "previous_assignment_sha256": (
                policy.previous_assignment_sha256
            ),
            "previous_policy_version": policy.previous_policy_version,
            "previous_policy_sha256": policy.previous_policy_sha256,
            "previous_policy_semantic_sha256": (
                policy.previous_policy_semantic_sha256
            ),
            "prior_verified_state_sha256": (
                policy.prior_verified_state_sha256
            ),
            "changed_assignment_record_ids": list(
                policy.changed_assignment_record_ids
            ),
        }
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def assignment_set_digest(
    assignments: Sequence[DatasetSplitAssignment],
) -> str:
    payload = [
        dataset_contract_to_dict(item)
        for item in sorted(assignments, key=lambda item: item.record_id)
    ]
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _field_value(record: CandidateDatasetRecord, field: str) -> str:
    values = {
        "stratum": record.proposed_stratum,
        "media_type": record.media_type,
        "source_type": record.source_provenance.source_type,
        "data_classification": record.privacy_review.data_classification.value,
        "entity_group": record.entity_group_id,
        "template_family": record.template_family_id,
    }
    if field not in values:
        raise ContractValidationError(f"unsupported balancing field: {field}")
    value = values[field]
    if value is not None:
        return value
    source_field = {
        "entity_group": "entity_group_id",
        "template_family": "template_family_id",
    }.get(field)
    if source_field in record.unresolved_grouping_fields:
        return "__unknown__"
    return "__not_applicable__"


def _balance_report(
    records: Sequence[CandidateDatasetRecord],
    split_by_record: Mapping[str, str],
    policy: DatasetSplitPolicy,
    targets: Mapping[str, int],
) -> dict:
    report = {}
    total = len(records)
    for field in policy.balancing_fields:
        counts: Dict[str, Counter] = defaultdict(Counter)
        overall = Counter()
        for record in records:
            value = _field_value(record, field)
            counts[split_by_record[record.candidate_id]][
                value
            ] += 1
            overall[value] += 1
        deviations = {}
        for split, target in sorted(targets.items()):
            deviations[split] = {}
            for value, count in sorted(overall.items()):
                expected = (
                    Decimal(count) * Decimal(target) / Decimal(total)
                )
                deviations[split][value] = str(
                    abs(Decimal(counts[split][value]) - expected)
                )
        report[field] = {
            "counts": {
                split: dict(sorted(counter.items()))
                for split, counter in sorted(counts.items())
            },
            "absolute_deviations": deviations,
            "tolerance": str(policy.balance_tolerance),
        }
    return report


def _validate_balance_tolerance(report: Mapping[str, dict]) -> None:
    for field, details in report.items():
        tolerance = Decimal(details["tolerance"])
        for deviations in details["absolute_deviations"].values():
            for deviation in deviations.values():
                if Decimal(deviation) > tolerance:
                    raise ContractValidationError(
                        f"split balance tolerance exceeded for {field}"
                    )


def _group_value(
    record: CandidateDatasetRecord,
    field: str,
) -> Optional[str]:
    values = {
        "document_fingerprint": record.document_fingerprint,
        "normalised_text_fingerprint": record.normalised_text_fingerprint,
        "near_duplicate_text": (
            record.screening_text if record.screening_text is not None else None
        ),
        "entity_group_id": record.entity_group_id,
        "template_family_id": record.template_family_id,
        "source_family_id": record.source_provenance.source_family_id,
        "underlying_record_id": record.underlying_record_id,
        "reporting_period_with_entity": (
            f"{record.entity_group_id}:{record.reporting_period}"
            if record.entity_group_id is not None
            and record.reporting_period is not None
            else None
        ),
        "generator_family_id": record.generator_family_id,
        "translation_group_id": record.translation_group_id,
    }
    return values[field]


def _declared_group_ids(
    record: CandidateDatasetRecord,
    grouping_fields: Sequence[str],
) -> Tuple[str, ...]:
    values = []
    for name in grouping_fields:
        value = _group_value(record, name)
        if value is not None:
            if name == "near_duplicate_text":
                value = record.normalised_text_fingerprint
            values.append(f"{name}:{value}")
    return tuple(values)


def plan_split(
    registry: GovernanceRegistry,
    policy: DatasetSplitPolicy,
    *,
    previous_assignments: Sequence[DatasetSplitAssignment] = (),
    prior_verified_state: Optional[Any] = None,
    prior_verified_state_artifact_sha256: Optional[str] = None,
    target_use: Optional[str] = None,
    execution_mode: Optional[str] = None,
    registry_artifact_sha256: Optional[str] = None,
    field_registry_artifact_sha256: Optional[str] = None,
) -> Tuple[Tuple[DatasetSplitAssignment, ...], dict]:
    if policy.deterministic_algorithm_version not in (
        LEGACY_ALGORITHM_VERSION,
        ALGORITHM_VERSION,
    ):
        raise ContractValidationError(
            f"unsupported split algorithm version: {policy.deterministic_algorithm_version}"
        )
    replacement_evidence_declared = any(
        value is not None
        for value in (
            policy.amendment_id,
            policy.amendment_reason,
            policy.amendment_reviewer_id,
            policy.amendment_timestamp,
            policy.previous_assignment_sha256,
            policy.previous_policy_version,
        )
    ) or bool(policy.changed_assignment_record_ids)
    if replacement_evidence_declared and not previous_assignments:
        raise ContractValidationError(
            "protected replacement intent requires the previous assignment artefact"
        )
    records = [
        record
        for record in registry.records
        if record.split_eligibility
        and record.lifecycle_class in policy.allowed_lifecycle_classes
    ]
    if not records:
        raise ContractValidationError(
            "no split-eligible records match the policy lifecycle classes"
        )
    allowed_ids = {item.candidate_id for item in records}
    disallowed_eligible = [
        item.candidate_id
        for item in registry.records
        if item.split_eligibility and item.candidate_id not in allowed_ids
    ]
    if disallowed_eligible:
        raise ContractValidationError(
            "registry contains split-eligible records outside policy lifecycle classes"
        )
    allocations = tuple(policy.split_allocations)
    protected_plan = any(item.protected_holdout for item in allocations)
    if protected_plan:
        for record in records:
            unresolved = set(record.unresolved_grouping_fields)
            underlying = record.underlying_record_id
            if (
                underlying is None
                or underlying.strip().casefold() in UNRESOLVED_IDENTITY_VALUES
                or "underlying_record_id" in unresolved
            ):
                raise ContractValidationError(
                    "protected split assignment requires a resolved "
                    "underlying_record_id"
                )
            for field in policy.grouping_fields:
                value = _group_value(record, field)
                placeholder = (
                    isinstance(value, str)
                    and value.strip().casefold()
                    in UNRESOLVED_IDENTITY_VALUES
                )
                if (
                    field in unresolved
                    or placeholder
                    or (
                        field == "near_duplicate_text"
                        and record.screening_text is None
                    )
                ):
                    raise ContractValidationError(
                        "protected split assignment is blocked by unresolved "
                        f"grouping identity: {field}"
                    )
            for field in policy.balancing_fields:
                value = _field_value(record, field)
                if value.strip().casefold() in UNRESOLVED_IDENTITY_VALUES:
                    raise ContractValidationError(
                        "protected split assignment is blocked by unresolved "
                        f"balancing identity: {field}"
                    )
    for allocation in allocations:
        if allocation.final_evaluation and any(
            item.lifecycle_class
            in (
                LifecycleClass.ENGINEERING_FIXTURE,
                LifecycleClass.ANNOTATION_CALIBRATION,
            )
            for item in records
        ):
            raise ContractValidationError(
                "engineering fixtures and calibration records cannot enter final evaluation splits"
            )
    if any(item.lifecycle_class is LifecycleClass.PILOT_BENCHMARK for item in records):
        strata = Counter(item.proposed_stratum for item in records)
        declared_strata = (
            policy.required_pilot_strata or PROTOCOL_PILOT_STRATA
        )
        if tuple(declared_strata) != PROTOCOL_PILOT_STRATA:
            raise ContractValidationError(
                "pilot policy must declare the exact six protocol strata by identity"
            )
        if (
            len(records) != 60
            or set(strata) != set(PROTOCOL_PILOT_STRATA)
            or any(strata[item] != 10 for item in PROTOCOL_PILOT_STRATA)
        ):
            raise ContractValidationError(
                "a frozen pilot requires exactly 10 records in each exact protocol stratum"
            )
    targets = _target_counts(len(records), allocations)
    components = sorted(
        _related_components(
            records,
            policy.leakage_threshold,
            policy.grouping_fields,
        ),
        key=lambda item: _stable_rank(policy.random_seed, item),
    )
    allocation_by_label = {item.split_label: item for item in allocations}
    assigned_counts = Counter()
    split_by_record: Dict[str, str] = {}
    for component in components:
        ranked_splits = sorted(
            targets,
            key=lambda label: (
                -(targets[label] - assigned_counts[label]),
                hashlib.sha256(
                    f"{policy.random_seed}:{label}:{component[0].candidate_id}".encode(
                        "utf-8"
                    )
                ).hexdigest(),
            ),
        )
        chosen = ranked_splits[0]
        for record in component:
            split_by_record[record.candidate_id] = chosen
            assigned_counts[chosen] += 1
    actual_counts = {
        label: assigned_counts[label] for label in targets
    }
    if actual_counts != targets:
        raise ContractValidationError(
            "grouped allocation is infeasible: actual counts violate the "
            "fixed split target or proportional allocation target"
        )
    if previous_assignments:
        if {item.record_id for item in previous_assignments} != allowed_ids:
            raise ContractValidationError(
                "previous assignment artefact must exactly cover the prior "
                "target records in the same dataset lineage"
            )
        if policy.previous_assignment_sha256 != assignment_set_digest(
            previous_assignments
        ):
            raise ContractValidationError(
                "split policy previous assignment hash does not match supplied artefact"
            )
        from .evidence_contracts import canonical_sha256

        prior_proof = _require_prior_verified_state_proof(
            prior_verified_state
        )
        if (
            not isinstance(prior_verified_state_artifact_sha256, str)
            or len(prior_verified_state_artifact_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for character in prior_verified_state_artifact_sha256
            )
            or prior_verified_state_artifact_sha256
            != policy.prior_verified_state_sha256
            or prior_verified_state_artifact_sha256
            != prior_proof.claim_artifact_sha256
        ):
            raise ContractValidationError(
                "protected reassignment requires the exact prior "
                "verified-state artifact identity"
            )
        if not isinstance(target_use, str) or not target_use.strip():
            raise ContractValidationError(
                "protected reassignment requires the exact target use"
            )
        if not isinstance(execution_mode, str) or not execution_mode.strip():
            raise ContractValidationError(
                "protected reassignment requires the exact execution mode"
            )
        if (
            prior_proof.dataset_id != registry.dataset_name
            or prior_proof.dataset_version != registry.dataset_version
            or prior_proof.target_use != target_use
            or prior_proof.execution_mode != execution_mode
            or prior_proof.registry_semantic_sha256
            != canonical_sha256(registry)
            or prior_proof.registry_sha256 != registry_artifact_sha256
            or prior_proof.field_registry_sha256
            != field_registry_artifact_sha256
            or prior_proof.target_record_ids
            != tuple(sorted(allowed_ids))
            or prior_proof.assignment_set_sha256
            != assignment_set_digest(previous_assignments)
            or prior_proof.split_policy_version
            != policy.previous_policy_version
            or prior_proof.split_policy_sha256
            != policy.previous_policy_sha256
            or prior_proof.split_policy_semantic_sha256
            != policy.previous_policy_semantic_sha256
            or prior_proof.field_registry_version
            != policy.field_registry_version
        ):
            raise ContractValidationError(
                "evaluator-issued prior-state proof does not bind the supplied "
                "dataset, target coverage, policy, assignments, and artefact bytes"
            )
    previous_by_record = {
        item.record_id: item for item in previous_assignments
    }
    created = []
    for record in sorted(records, key=lambda item: item.candidate_id):
        split_label = split_by_record[record.candidate_id]
        protected = allocation_by_label[split_label].protected_holdout
        old = previous_by_record.get(record.candidate_id)
        protected_change = bool(
            old is not None
            and old.protected_holdout
            and old.assigned_split != split_label
        )
        created.append(
            DatasetSplitAssignment(
                record_id=record.candidate_id,
                assigned_split=split_label,
                group_ids=_declared_group_ids(
                    record,
                    policy.grouping_fields,
                ),
                assignment_reason=(
                    "deterministic group-first assignment; all related identifiers remain together"
                ),
                policy_version=policy.policy_version,
                seed=policy.random_seed,
                assignment_digest=_assignment_digest(
                    record,
                    split_label,
                    policy,
                    protected,
                ),
                protected_holdout=protected,
                amendment_id=(
                    policy.amendment_id if protected_change else None
                ),
                previous_assignment_digest=(
                    old.assignment_digest if protected_change else None
                ),
                amendment_reason=(
                    policy.amendment_reason if protected_change else None
                ),
                amendment_reviewer_id=(
                    policy.amendment_reviewer_id
                    if protected_change
                    else None
                ),
                amendment_timestamp=(
                    policy.amendment_timestamp if protected_change else None
                ),
            )
        )
    assignments = tuple(created)
    if previous_assignments:
        previous_by_id = {
            item.record_id: item for item in previous_assignments
        }
        changed_ids = tuple(
            sorted(
                item.record_id
                for item in assignments
                if previous_by_id[item.record_id].assigned_split
                != item.assigned_split
            )
        )
        if changed_ids != tuple(
            sorted(policy.changed_assignment_record_ids)
        ):
            raise ContractValidationError(
                "protected reassignment changed record IDs do not match the amendment"
            )
        validate_protected_reassignment(previous_assignments, assignments)
    balance = _balance_report(records, split_by_record, policy, targets)
    _validate_balance_tolerance(balance)
    return assignments, {
        "algorithm_version": policy.deterministic_algorithm_version,
        "policy_version": policy.policy_version,
        "field_registry_version": policy.field_registry_version,
        "seed": policy.random_seed,
        "target_counts": dict(sorted(targets.items())),
        "actual_counts": dict(sorted(assigned_counts.items())),
        "related_component_count": len(components),
        "balance": balance,
        "balance_tolerance_enforced": True,
    }


def validate_protected_reassignment(
    previous: Sequence[DatasetSplitAssignment],
    current: Sequence[DatasetSplitAssignment],
) -> None:
    current_by_record = {item.record_id: item for item in current}
    for old in previous:
        new = current_by_record.get(old.record_id)
        if old.protected_holdout and new is None:
            raise ContractValidationError(
                "protected holdout records cannot disappear from a replacement plan"
            )
        if (
            old.protected_holdout
            and new is not None
            and old.assigned_split != new.assigned_split
        ):
            if (
                new.amendment_id is None
                or new.policy_version == old.policy_version
                or new.previous_assignment_digest != old.assignment_digest
                or not new.amendment_reason
                or not new.amendment_reviewer_id
                or new.amendment_timestamp is None
                or new.assignment_digest == old.assignment_digest
            ):
                raise ContractValidationError(
                    "protected holdout assignments require the previous plan, "
                    "a versioned amendment, reason, reviewer, timestamp, and "
                    "new assignment digest"
                )


def load_policy(path: Path) -> DatasetSplitPolicy:
    return load_split_policy(path)


def split_plan_to_dict(
    assignments: Sequence[DatasetSplitAssignment], report: dict
) -> dict:
    return {
        "schema_version": "1.0.0",
        "assignments": [
            dataset_contract_to_dict(item) for item in assignments
        ],
        "balance_report": report,
    }
