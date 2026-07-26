"""Deterministic, leakage-aware, group-first dataset split planning."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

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


ALGORITHM_VERSION = "1.0.0"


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
    records: Sequence[CandidateDatasetRecord], threshold: Decimal
) -> Tuple[Tuple[CandidateDatasetRecord, ...], ...]:
    ordered = sorted(records, key=lambda item: item.candidate_id)
    groups = _UnionFind(item.candidate_id for item in ordered)
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            if related_pair_reasons(
                first, second, near_duplicate_threshold=threshold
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
    payload = {
        "record_id": record.candidate_id,
        "assigned_split": split_label,
        "group_ids": list(record.related_group_ids),
        "assignment_reason": (
            "deterministic group-first assignment; all related identifiers remain together"
        ),
        "policy_version": policy.policy_version,
        "seed": policy.random_seed,
        "protected_holdout": protected,
        "amendment_id": policy.amendment_id,
    }
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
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
    return values[field]


def _balance_report(
    records: Sequence[CandidateDatasetRecord],
    split_by_record: Mapping[str, str],
) -> dict:
    fields = (
        "stratum",
        "media_type",
        "source_type",
        "data_classification",
        "entity_group",
        "template_family",
    )
    report = {}
    for field in fields:
        counts: Dict[str, Counter] = defaultdict(Counter)
        for record in records:
            counts[split_by_record[record.candidate_id]][
                _field_value(record, field)
            ] += 1
        report[field] = {
            split: dict(sorted(counter.items()))
            for split, counter in sorted(counts.items())
        }
    return report


def plan_split(
    registry: GovernanceRegistry, policy: DatasetSplitPolicy
) -> Tuple[Tuple[DatasetSplitAssignment, ...], dict]:
    if policy.deterministic_algorithm_version != ALGORITHM_VERSION:
        raise ContractValidationError(
            f"unsupported split algorithm version: {policy.deterministic_algorithm_version}"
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
        if len(records) != 60 or set(strata.values()) != {10} or len(strata) != 6:
            raise ContractValidationError(
                "a frozen pilot requires exactly 10 records in each of six strata"
            )
    targets = _target_counts(len(records), allocations)
    components = sorted(
        _related_components(records, policy.leakage_threshold),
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
    assignments = tuple(
        DatasetSplitAssignment(
            record_id=record.candidate_id,
            assigned_split=split_by_record[record.candidate_id],
            group_ids=record.related_group_ids,
            assignment_reason=(
                "deterministic group-first assignment; all related identifiers remain together"
            ),
            policy_version=policy.policy_version,
            seed=policy.random_seed,
            assignment_digest=_assignment_digest(
                record,
                split_by_record[record.candidate_id],
                policy,
                allocation_by_label[
                    split_by_record[record.candidate_id]
                ].protected_holdout,
            ),
            protected_holdout=allocation_by_label[
                split_by_record[record.candidate_id]
            ].protected_holdout,
            amendment_id=policy.amendment_id,
        )
        for record in sorted(records, key=lambda item: item.candidate_id)
    )
    return assignments, {
        "algorithm_version": ALGORITHM_VERSION,
        "policy_version": policy.policy_version,
        "seed": policy.random_seed,
        "target_counts": dict(sorted(targets.items())),
        "actual_counts": dict(sorted(assigned_counts.items())),
        "related_component_count": len(components),
        "balance": _balance_report(records, split_by_record),
    }


def validate_protected_reassignment(
    previous: Sequence[DatasetSplitAssignment],
    current: Sequence[DatasetSplitAssignment],
) -> None:
    current_by_record = {item.record_id: item for item in current}
    for old in previous:
        new = current_by_record.get(old.record_id)
        if (
            old.protected_holdout
            and new is not None
            and old.assigned_split != new.assigned_split
            and (
                new.amendment_id is None
                or new.policy_version == old.policy_version
            )
        ):
            raise ContractValidationError(
                "protected holdout assignments require a versioned amendment"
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
