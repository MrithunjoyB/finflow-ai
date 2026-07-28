"""Transparent duplicate, related-group, and cross-split leakage auditing."""

from __future__ import annotations

import hashlib
import itertools
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Iterable, Optional, Sequence, Set, Tuple

from finflow_core.dataset_contracts import (
    CandidateDatasetRecord,
    DatasetSplitAssignment,
    GovernanceRegistry,
    LeakageDimensionReport,
    LeakageAuditResult,
    LeakagePair,
    SplitLevelCount,
    dataset_contract_to_dict,
)
from finflow_core.text_normalization import (
    NORMALIZATION_VERSION,
    normalise_text,
    normalised_text_sha256,
)


ALGORITHM_VERSION = "2.0.0"
TOKEN_SHINGLE_SIZE = 3
DEFAULT_NEAR_DUPLICATE_THRESHOLD = Decimal("0.80")
UNRESOLVED_IDENTITY_VALUES = {
    "unknown",
    "unresolved",
    "__unknown__",
    "__unresolved__",
    "not_known",
    "pending",
    "tbd",
}


def token_shingles(text: str, size: int = TOKEN_SHINGLE_SIZE) -> Set[Tuple[str, ...]]:
    if size < 1:
        raise ValueError("shingle size must be positive")
    tokens = normalise_text(text).split()
    if not tokens:
        return set()
    if len(tokens) < size:
        return {tuple(tokens)}
    return {tuple(tokens[index : index + size]) for index in range(len(tokens) - size + 1)}


def jaccard_similarity(first: str, second: str, size: int = TOKEN_SHINGLE_SIZE) -> Decimal:
    left = token_shingles(first, size)
    right = token_shingles(second, size)
    if not left and not right:
        return Decimal("1")
    if not left or not right:
        return Decimal("0")
    return Decimal(len(left & right)) / Decimal(len(left | right))


def related_pair_reasons(
    first: CandidateDatasetRecord,
    second: CandidateDatasetRecord,
    *,
    near_duplicate_threshold: Decimal = DEFAULT_NEAR_DUPLICATE_THRESHOLD,
) -> Tuple[str, ...]:
    reasons = []
    if first.document_fingerprint == second.document_fingerprint:
        reasons.append("exact_document_hash")
    if first.normalised_text_fingerprint == second.normalised_text_fingerprint:
        reasons.append("normalised_text_hash")
    if (
        first.entity_group_id is not None
        and first.entity_group_id == second.entity_group_id
    ):
        reasons.append("entity_group")
    if (
        first.template_family_id is not None
        and first.template_family_id == second.template_family_id
    ):
        reasons.append("template_family")
    if (
        first.source_provenance.source_family_id is not None
        and first.source_provenance.source_family_id
        == second.source_provenance.source_family_id
    ):
        reasons.append("source_family")
    if (
        first.underlying_record_id is not None
        and first.underlying_record_id == second.underlying_record_id
    ):
        reasons.append("underlying_record")
    if (
        first.reporting_period
        and first.entity_group_id is not None
        and first.reporting_period == second.reporting_period
        and first.entity_group_id == second.entity_group_id
    ):
        reasons.append("reporting_period")
    if (
        first.generator_family_id
        and first.generator_family_id == second.generator_family_id
    ):
        reasons.append("generator_family")
    if (
        first.translation_group_id
        and first.translation_group_id == second.translation_group_id
    ):
        reasons.append("translation_or_reformat")
    if first.screening_text and second.screening_text:
        similarity = jaccard_similarity(first.screening_text, second.screening_text)
        if (
            similarity >= near_duplicate_threshold
            and "normalised_text_hash" not in reasons
        ):
            reasons.append("near_duplicate_text")
    return tuple(reasons)


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        dataset_contract_to_dict(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _dimension(
    name: str,
    *,
    executed: bool,
    input_count: int,
    inspected_count: int,
    finding_count: int,
    parameters: Sequence[str] = (),
    warnings: Sequence[str] = (),
    failed: bool = False,
) -> LeakageDimensionReport:
    coverage = (
        Decimal("1")
        if input_count == 0
        else Decimal(inspected_count) / Decimal(input_count)
    )
    if not executed:
        status = "skipped"
    elif failed:
        status = "fail"
    elif coverage < Decimal("1"):
        status = "qualified"
    else:
        status = "pass"
    return LeakageDimensionReport(
        dimension=name,
        executed=executed,
        input_count=input_count,
        inspected_count=inspected_count,
        coverage=coverage,
        parameters=tuple(parameters),
        finding_count=finding_count,
        warnings=tuple(warnings),
        status=status,
    )


def _split_map(
    assignments: Sequence[DatasetSplitAssignment],
) -> Dict[str, str]:
    return {item.record_id: item.assigned_split for item in assignments}


def _crosses(
    first: str, second: str, split_by_record: Dict[str, str]
) -> bool:
    left = split_by_record.get(first)
    right = split_by_record.get(second)
    return left is not None and right is not None and left != right


def _group_leaks(
    records: Sequence[CandidateDatasetRecord],
    split_by_record: Dict[str, str],
    value_getter,
    label: str,
) -> Tuple[str, ...]:
    grouped: Dict[str, Set[str]] = defaultdict(set)
    members: Dict[str, Set[str]] = defaultdict(set)
    for record in records:
        value = value_getter(record)
        if value:
            split = split_by_record.get(record.candidate_id)
            if split is not None:
                grouped[str(value)].add(split)
                members[str(value)].add(record.candidate_id)
    return tuple(
        f"{label}:{group_id}:{','.join(sorted(members[group_id]))}"
        for group_id in sorted(grouped)
        if len(grouped[group_id]) > 1
    )


def audit_leakage(
    registry: GovernanceRegistry,
    assignments: Sequence[DatasetSplitAssignment] = (),
    *,
    near_duplicate_threshold: Decimal = DEFAULT_NEAR_DUPLICATE_THRESHOLD,
    executed_at: Optional[datetime] = None,
    shingle_size: int = TOKEN_SHINGLE_SIZE,
    exclusion_rules: Sequence[str] = (),
) -> LeakageAuditResult:
    if shingle_size < 1:
        raise ValueError("shingle size must be positive")
    execution_timestamp = executed_at or datetime.now(timezone.utc)
    if (
        execution_timestamp.tzinfo is None
        or execution_timestamp.utcoffset() is None
    ):
        raise ValueError("leakage execution timestamp must be timezone-aware")
    split_by_record = _split_map(assignments)
    exact = []
    normalised = []
    near = []
    records = sorted(
        (item for item in registry.records if item.split_eligibility),
        key=lambda item: item.candidate_id,
    )
    screened_records = [item for item in records if item.screening_text is not None]
    eligible_ids = {item.candidate_id for item in records}
    assigned_ids = set(split_by_record)
    missing_assignment_ids = sorted(eligible_ids - assigned_ids)
    unexpected_assignment_ids = sorted(assigned_ids - eligible_ids)
    for first, second in itertools.combinations(records, 2):
        crosses = _crosses(first.candidate_id, second.candidate_id, split_by_record)
        if first.document_fingerprint == second.document_fingerprint:
            exact.append(
                LeakagePair(
                    first.candidate_id,
                    second.candidate_id,
                    Decimal("1"),
                    "identical SHA-256 document fingerprint",
                    crosses,
                )
            )
        if first.normalised_text_fingerprint == second.normalised_text_fingerprint:
            normalised.append(
                LeakagePair(
                    first.candidate_id,
                    second.candidate_id,
                    Decimal("1"),
                    "identical deterministic normalised-text fingerprint",
                    crosses,
                )
            )
        if first.screening_text and second.screening_text:
            score = jaccard_similarity(
                first.screening_text,
                second.screening_text,
                shingle_size,
            )
            if (
                score >= near_duplicate_threshold
                and first.normalised_text_fingerprint
                != second.normalised_text_fingerprint
            ):
                near.append(
                    LeakagePair(
                        first.candidate_id,
                        second.candidate_id,
                        score,
                        f"token {shingle_size}-shingle Jaccard similarity meets threshold",
                        crosses,
                    )
                )

    entity = _group_leaks(
        records, split_by_record, lambda item: item.entity_group_id, "entity"
    )
    template = _group_leaks(
        records,
        split_by_record,
        lambda item: item.template_family_id,
        "template",
    )
    source = _group_leaks(
        records,
        split_by_record,
        lambda item: item.source_provenance.source_family_id,
        "source_family",
    )
    period = _group_leaks(
        records,
        split_by_record,
        lambda item: (
            f"{item.entity_group_id}:{item.reporting_period}"
            if item.reporting_period
            else None
        ),
        "reporting_period",
    )
    generator = _group_leaks(
        records,
        split_by_record,
        lambda item: item.generator_family_id,
        "generator_family",
    )
    translation = _group_leaks(
        records,
        split_by_record,
        lambda item: item.translation_group_id,
        "translation_or_reformat",
    )
    underlying = _group_leaks(
        records,
        split_by_record,
        lambda item: item.underlying_record_id,
        "underlying_record",
    )
    group_leakage = tuple(
        sorted(set(entity + template + source + period + generator + translation + underlying))
    )
    pair_boundary_leakage = any(
        item.crosses_split_boundary for item in exact + normalised + near
    )
    failed = bool(exact or normalised or group_leakage or pair_boundary_leakage)
    warning_messages = [
        (
            "Near-duplicate detection is a transparent screening aid based on "
            "normalisation and token shingles; it is not complete or perfect."
        )
    ]
    if not assignments:
        warning_messages.append(
            "No split assignments supplied; duplicate candidates were audited but cross-split leakage was not applicable."
        )
    missing_screening = [
        item.candidate_id
        for item in records
        if item.screening_text is None
    ]
    screening_coverage_reasons = tuple(
        f"{record_id}: screening text unavailable"
        for record_id in missing_screening
    )
    assignment_coverage_reasons = tuple(
        [
            *(
                f"{record_id}: eligible record lacks a split assignment"
                for record_id in missing_assignment_ids
            ),
            *(
                f"{record_id}: split assignment is outside the eligible set"
                for record_id in unexpected_assignment_ids
            ),
        ]
    )
    underlying_coverage_reasons = tuple(
        f"{item.candidate_id}: underlying_record_id unresolved"
        for item in records
        if (
            item.underlying_record_id is None
            or item.underlying_record_id.strip().casefold()
            in UNRESOLVED_IDENTITY_VALUES
            or "underlying_record_id" in item.unresolved_grouping_fields
        )
    )
    missing_coverage_reasons = (
        screening_coverage_reasons
        + assignment_coverage_reasons
        + underlying_coverage_reasons
    )
    if screening_coverage_reasons:
        warning_messages.append(
            "Near-duplicate coverage is incomplete; the audit cannot receive "
            "an unqualified clean pass."
        )
    if assignment_coverage_reasons:
        warning_messages.append(
            "Split-assignment coverage does not match the eligible record set."
        )
    if underlying_coverage_reasons:
        warning_messages.append(
            "Underlying-record leakage coverage is incomplete."
        )
    counts = Counter(split_by_record.values())
    eligible_record_set_sha256 = _canonical_sha256(
        [item.candidate_id for item in records]
    )
    content_fingerprints_sha256 = _canonical_sha256(
        [
            {
                "record_id": item.candidate_id,
                "document_fingerprint": item.document_fingerprint,
                "normalised_text_fingerprint": item.normalised_text_fingerprint,
            }
            for item in records
        ]
    )
    group_identifiers_sha256 = _canonical_sha256(
        [
            {
                "record_id": item.candidate_id,
                "entity_group_id": item.entity_group_id,
                "template_family_id": item.template_family_id,
                "source_family_id": item.source_provenance.source_family_id,
                "underlying_record_id": item.underlying_record_id,
                "reporting_period": item.reporting_period,
                "generator_family_id": item.generator_family_id,
                "translation_group_id": item.translation_group_id,
                "unresolved_grouping_fields": list(
                    item.unresolved_grouping_fields
                ),
            }
            for item in records
        ]
    )
    registry_sha256 = _canonical_sha256(registry)
    assignments_sha256 = _canonical_sha256(tuple(assignments))
    def group_inspected(*field_names: str) -> int:
        return sum(
            not set(field_names).intersection(
                record.unresolved_grouping_fields
            )
            for record in records
        )

    dimensions = (
        _dimension(
            "exact_hash",
            executed=True,
            input_count=len(records),
            inspected_count=len(records),
            finding_count=len(exact),
            parameters=("SHA-256 document fingerprint",),
            failed=bool(exact),
        ),
        _dimension(
            "normalised_text",
            executed=True,
            input_count=len(records),
            inspected_count=len(records),
            finding_count=len(normalised),
            parameters=(f"normalization_version={NORMALIZATION_VERSION}",),
            failed=bool(normalised),
        ),
        _dimension(
            "near_duplicate",
            executed=True,
            input_count=len(records),
            inspected_count=len(screened_records),
            finding_count=len(near),
            parameters=(
                f"normalization_version={NORMALIZATION_VERSION}",
                f"shingle_size={shingle_size}",
                f"threshold={near_duplicate_threshold}",
            ),
            warnings=(
                "Heuristic screening is not complete.",
                *screening_coverage_reasons,
            ),
            failed=any(item.crosses_split_boundary for item in near),
        ),
        _dimension(
            "entity",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=(
                group_inspected("entity_group_id") if assignments else 0
            ),
            finding_count=len(entity),
            failed=bool(entity),
        ),
        _dimension(
            "template",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=(
                group_inspected("template_family_id") if assignments else 0
            ),
            finding_count=len(template),
            failed=bool(template),
        ),
        _dimension(
            "source_family",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=(
                group_inspected("source_family_id") if assignments else 0
            ),
            finding_count=len(source),
            failed=bool(source),
        ),
        _dimension(
            "underlying_record",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=(
                len(records) - len(underlying_coverage_reasons)
                if assignments
                else 0
            ),
            finding_count=len(underlying),
            warnings=underlying_coverage_reasons,
            failed=bool(underlying),
        ),
        _dimension(
            "reporting_period",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=(
                group_inspected("entity_group_id") if assignments else 0
            ),
            finding_count=len(period),
            failed=bool(period),
        ),
        _dimension(
            "synthetic_generator_family",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=len(records) if assignments else 0,
            finding_count=len(generator),
            failed=bool(generator),
        ),
        _dimension(
            "translation_reformat_family",
            executed=bool(assignments),
            input_count=len(records),
            inspected_count=len(records) if assignments else 0,
            finding_count=len(translation),
            failed=bool(translation),
        ),
    )
    audit_basis = {
        "registry_sha256": registry_sha256,
        "eligible_record_set_sha256": eligible_record_set_sha256,
        "content_fingerprints_sha256": content_fingerprints_sha256,
        "group_identifiers_sha256": group_identifiers_sha256,
        "assignments_sha256": assignments_sha256,
        "normalization_version": NORMALIZATION_VERSION,
        "shingle_size": shingle_size,
        "near_duplicate_threshold": str(near_duplicate_threshold),
        "algorithm_version": ALGORITHM_VERSION,
        "exclusion_rules": list(exclusion_rules),
        "screening_coverage": [
            item.candidate_id for item in screened_records
        ],
    }
    audit_digest = _canonical_sha256(audit_basis)
    qualified = bool(
        missing_coverage_reasons
        or not assignments
        or not records
        or any(
            item.status in ("skipped", "qualified")
            for item in dimensions
        )
    )
    qualification_status = (
        "failed"
        if failed
        else ("qualified_pass" if qualified else "unqualified_pass")
    )
    coverage_ratio = (
        Decimal("1")
        if not records
        else Decimal(len(screened_records)) / Decimal(len(records))
    )
    return LeakageAuditResult(
        audit_id="leakage-" + audit_digest[:16],
        dataset_version=registry.dataset_version,
        exact_duplicates=tuple(exact),
        normalised_duplicates=tuple(normalised),
        near_duplicate_pairs=tuple(near),
        group_leakage=group_leakage,
        entity_leakage=entity,
        template_leakage=template,
        source_family_leakage=source,
        reporting_period_leakage=period,
        generator_family_leakage=generator,
        translation_or_reformat_leakage=translation,
        split_level_counts=tuple(
            SplitLevelCount(label, counts[label]) for label in sorted(counts)
        ),
        severity="error" if failed else ("warning" if qualified else "none"),
        passed=not failed,
        warnings=tuple(warning_messages),
        algorithm_version=ALGORITHM_VERSION,
        algorithm_parameters=(
            "Unicode NFKC and casefold",
            "punctuation replaced by spaces",
            "whitespace collapsed",
            f"normalization_version={NORMALIZATION_VERSION}",
            f"token_shingle_size={shingle_size}",
            f"near_duplicate_threshold={near_duplicate_threshold}",
        ),
        timestamp=execution_timestamp,
        audit_digest=audit_digest,
        registry_sha256=registry_sha256,
        eligible_record_set_sha256=eligible_record_set_sha256,
        content_fingerprints_sha256=content_fingerprints_sha256,
        group_identifiers_sha256=group_identifiers_sha256,
        assignments_sha256=assignments_sha256,
        normalization_version=NORMALIZATION_VERSION,
        shingle_size=shingle_size,
        near_duplicate_threshold=near_duplicate_threshold,
        exclusion_rules=tuple(exclusion_rules),
        eligible_record_count=len(records),
        inspected_record_count=len(screened_records),
        uninspectable_record_count=len(records) - len(screened_records),
        coverage_ratio=coverage_ratio,
        missing_coverage_reasons=missing_coverage_reasons,
        dimensions=dimensions,
        qualification_status=qualification_status,
        registry_created_at=registry.created_at,
        dataset_id=registry.dataset_name,
    )
