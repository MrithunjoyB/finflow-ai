"""Transparent duplicate, related-group, and cross-split leakage auditing."""

from __future__ import annotations

import hashlib
import itertools
import re
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Dict, Iterable, Optional, Sequence, Set, Tuple

from finflow_core.dataset_contracts import (
    CandidateDatasetRecord,
    DatasetSplitAssignment,
    GovernanceRegistry,
    LeakageAuditResult,
    LeakagePair,
    SplitLevelCount,
)


ALGORITHM_VERSION = "1.0.0"
TOKEN_SHINGLE_SIZE = 3
DEFAULT_NEAR_DUPLICATE_THRESHOLD = Decimal("0.80")


def normalise_text(text: str) -> str:
    """Apply deterministic, documented normalisation without semantic claims."""
    canonical = unicodedata.normalize("NFKC", text or "").casefold()
    canonical = re.sub(r"[^\w\s]", " ", canonical, flags=re.UNICODE)
    return " ".join(canonical.split())


def normalised_text_sha256(text: str) -> str:
    return hashlib.sha256(normalise_text(text).encode("utf-8")).hexdigest()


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
    if first.entity_group_id == second.entity_group_id:
        reasons.append("entity_group")
    if first.template_family_id == second.template_family_id:
        reasons.append("template_family")
    if (
        first.source_provenance.source_family_id
        == second.source_provenance.source_family_id
    ):
        reasons.append("source_family")
    if first.underlying_record_id == second.underlying_record_id:
        reasons.append("underlying_record")
    if (
        first.reporting_period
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
) -> LeakageAuditResult:
    split_by_record = _split_map(assignments)
    exact = []
    normalised = []
    near = []
    records = sorted(registry.records, key=lambda item: item.candidate_id)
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
            score = jaccard_similarity(first.screening_text, second.screening_text)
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
                        "token 3-shingle Jaccard similarity meets threshold",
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
    counts = Counter(split_by_record.values())
    audit_basis = "|".join(
        [
            registry.dataset_name,
            registry.dataset_version,
            ",".join(item.candidate_id for item in records),
            str(near_duplicate_threshold),
        ]
    )
    audit_id = "leakage-" + hashlib.sha256(audit_basis.encode("utf-8")).hexdigest()[:16]
    return LeakageAuditResult(
        audit_id=audit_id,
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
        severity="error" if failed else ("warning" if near else "none"),
        passed=not failed,
        warnings=tuple(warning_messages),
        algorithm_version=ALGORITHM_VERSION,
        algorithm_parameters=(
            "Unicode NFKC and casefold",
            "punctuation replaced by spaces",
            "whitespace collapsed",
            f"token_shingle_size={TOKEN_SHINGLE_SIZE}",
            f"near_duplicate_threshold={near_duplicate_threshold}",
        ),
        timestamp=registry.created_at,
    )
