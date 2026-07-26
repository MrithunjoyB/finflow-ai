"""Human-annotation validation, disagreement detection, and agreement metrics."""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from finflow_core.dataset_contracts import (
    CALCULATION_VERSION,
    AgreementMetric,
    AnnotationBundle,
    AnnotationRecord,
    CanonicalFact,
    load_annotation_bundle,
)


def validate_annotations(path: Path) -> AnnotationBundle:
    """Strictly validate an annotation bundle without changing the source file."""
    return load_annotation_bundle(path)


def _categorical_exact(first: Sequence[str], second: Sequence[str]) -> Decimal:
    if len(first) != len(second) or not first:
        return Decimal("0")
    matches = sum(left == right for left, right in zip(first, second))
    return Decimal(matches) / Decimal(len(first))


def cohens_kappa(
    first: Sequence[str], second: Sequence[str]
) -> Tuple[Optional[Decimal], Tuple[str, ...]]:
    """Compute two-rater categorical kappa, preserving undefined edge cases."""
    if len(first) != len(second):
        raise ValueError("rater arrays must have the same length")
    if not first:
        return None, ("zero applicable samples; Cohen's kappa is undefined",)
    observed = _categorical_exact(first, second)
    count = Decimal(len(first))
    left = Counter(first)
    right = Counter(second)
    labels = set(left) | set(right)
    expected = sum(
        (Decimal(left[label]) / count) * (Decimal(right[label]) / count)
        for label in labels
    )
    if expected == 1:
        return None, (
            "all ratings occupy one category; Cohen's kappa is undefined",
        )
    return (observed - expected) / (Decimal("1") - expected), ()


def set_agreement(
    reference: Iterable[str], comparison: Iterable[str]
) -> Tuple[Decimal, Decimal, Decimal]:
    expected = set(reference)
    actual = set(comparison)
    true_positive = len(expected & actual)
    precision = (
        Decimal(true_positive) / Decimal(len(actual))
        if actual
        else (Decimal("1") if not expected else Decimal("0"))
    )
    recall = (
        Decimal(true_positive) / Decimal(len(expected))
        if expected
        else (Decimal("1") if not actual else Decimal("0"))
    )
    f1 = (
        Decimal("0")
        if precision + recall == 0
        else Decimal("2") * precision * recall / (precision + recall)
    )
    return precision, recall, f1


def numeric_agreement(
    left: Decimal,
    right: Decimal,
    absolute_tolerance: Decimal,
    relative_tolerance: Decimal,
) -> Tuple[bool, Decimal, Decimal]:
    absolute_difference = abs(left - right)
    denominator = max(abs(left), abs(right))
    relative_difference = (
        Decimal("0")
        if denominator == 0
        else absolute_difference / denominator
    )
    agrees = (
        absolute_difference <= absolute_tolerance
        or relative_difference <= relative_tolerance
    )
    return agrees, absolute_difference, relative_difference


def _facts_by_label(annotation: AnnotationRecord) -> Dict[str, CanonicalFact]:
    return {item.label: item for item in annotation.canonical_facts}


def detect_material_disagreements(
    first: AnnotationRecord,
    second: AnnotationRecord,
    *,
    absolute_tolerance: Decimal = Decimal("0"),
    relative_tolerance: Decimal = Decimal("0"),
) -> Tuple[str, ...]:
    disagreements: List[str] = []
    if first.record_id != second.record_id:
        return ("record_id",)
    if first.task_stratum != second.task_stratum:
        disagreements.append("task_stratum")
    if first.document_type != second.document_type:
        disagreements.append("document_type")
    left_facts = _facts_by_label(first)
    right_facts = _facts_by_label(second)
    if set(left_facts) != set(right_facts):
        disagreements.append("canonical_fact_set")
    for label in sorted(set(left_facts) & set(right_facts)):
        left = left_facts[label]
        right = right_facts[label]
        if left.fact_type != right.fact_type or left.raw_value != right.raw_value:
            disagreements.append(f"canonical_fact:{label}")
            continue
        if (left.numeric_value is None) != (right.numeric_value is None):
            disagreements.append(f"numeric_fact:{label}")
        elif left.numeric_value is not None and right.numeric_value is not None:
            agrees, _, _ = numeric_agreement(
                left.numeric_value,
                right.numeric_value,
                absolute_tolerance,
                relative_tolerance,
            )
            if not agrees:
                disagreements.append(f"numeric_fact:{label}")
        if left.currency != right.currency or left.unit != right.unit:
            disagreements.append(f"unit_or_currency:{label}")
    if {item.warning_id for item in first.expected_warnings} != {
        item.warning_id for item in second.expected_warnings
    }:
        disagreements.append("expected_warnings")
    if set(first.material_risks) != set(second.material_risks):
        disagreements.append("material_risks")
    if {
        item.evidence_id for item in first.evidence_references
    } != {item.evidence_id for item in second.evidence_references}:
        disagreements.append("evidence_references")
    return tuple(dict.fromkeys(disagreements))


def _metric(
    name: str,
    field: str,
    count: int,
    value: Optional[Decimal],
    *,
    exclusions: Sequence[str] = (),
    warnings: Sequence[str] = (),
) -> AgreementMetric:
    return AgreementMetric(
        metric=name,
        applicable_field=field,
        sample_count=count,
        value=value,
        exclusions=tuple(exclusions),
        warnings=tuple(warnings),
        calculation_version=CALCULATION_VERSION,
    )


def agreement_report(
    bundle: AnnotationBundle,
    *,
    absolute_tolerance: Decimal = Decimal("0.01"),
    relative_tolerance: Decimal = Decimal("0.001"),
) -> dict:
    """Use field-appropriate statistics for the first two independent raters."""
    by_record: Dict[str, List[AnnotationRecord]] = defaultdict(list)
    for annotation in bundle.annotations:
        by_record[annotation.record_id].append(annotation)
    pairs = []
    exclusions = []
    for record_id in sorted(by_record):
        values = sorted(by_record[record_id], key=lambda item: item.annotation_id)
        independent = []
        seen_annotators = set()
        for value in values:
            if value.annotator_id not in seen_annotators:
                independent.append(value)
                seen_annotators.add(value.annotator_id)
        if len(independent) < 2:
            exclusions.append(f"{record_id}: fewer than two independent annotations")
            continue
        pairs.append((independent[0], independent[1]))

    metrics: List[AgreementMetric] = []
    left_strata = [left.task_stratum for left, _ in pairs]
    right_strata = [right.task_stratum for _, right in pairs]
    metrics.append(
        _metric(
            "exact_agreement",
            "task_stratum",
            len(pairs),
            _categorical_exact(left_strata, right_strata) if pairs else None,
            exclusions=exclusions,
            warnings=(
                () if pairs else ("zero applicable samples",)
            ),
        )
    )
    kappa, kappa_warnings = cohens_kappa(left_strata, right_strata)
    metrics.append(
        _metric(
            "cohens_kappa",
            "task_stratum",
            len(pairs),
            kappa,
            exclusions=exclusions,
            warnings=kappa_warnings,
        )
    )
    left_types = [left.document_type for left, _ in pairs]
    right_types = [right.document_type for _, right in pairs]
    metrics.append(
        _metric(
            "exact_agreement",
            "document_type",
            len(pairs),
            _categorical_exact(left_types, right_types) if pairs else None,
            exclusions=exclusions,
            warnings=(() if pairs else ("zero applicable samples",)),
        )
    )

    evidence_scores = []
    warning_scores = []
    disagreements = 0
    numeric_samples = 0
    numeric_matches = 0
    absolute_differences: List[Decimal] = []
    relative_differences: List[Decimal] = []
    numeric_missing = 0
    for left, right in pairs:
        evidence_scores.append(
            set_agreement(
                (item.evidence_id for item in left.evidence_references),
                (item.evidence_id for item in right.evidence_references),
            )
        )
        warning_scores.append(
            set_agreement(
                (item.warning_id for item in left.expected_warnings),
                (item.warning_id for item in right.expected_warnings),
            )
        )
        disagreements += len(
            detect_material_disagreements(
                left,
                right,
                absolute_tolerance=absolute_tolerance,
                relative_tolerance=relative_tolerance,
            )
        )
        left_facts = _facts_by_label(left)
        right_facts = _facts_by_label(right)
        labels = set(left_facts) | set(right_facts)
        for label in labels:
            left_value = left_facts.get(label)
            right_value = right_facts.get(label)
            if (
                left_value is None
                or right_value is None
                or left_value.numeric_value is None
                or right_value.numeric_value is None
            ):
                numeric_missing += 1
                continue
            agrees, absolute, relative = numeric_agreement(
                left_value.numeric_value,
                right_value.numeric_value,
                absolute_tolerance,
                relative_tolerance,
            )
            numeric_samples += 1
            numeric_matches += int(agrees)
            absolute_differences.append(absolute)
            relative_differences.append(relative)

    for index, metric_name in enumerate(("set_precision", "set_recall", "set_f1")):
        for field, scores in (
            ("evidence_references", evidence_scores),
            ("expected_warnings", warning_scores),
        ):
            metrics.append(
                _metric(
                    metric_name,
                    field,
                    len(scores),
                    (
                        sum((score[index] for score in scores), Decimal("0"))
                        / Decimal(len(scores))
                        if scores
                        else None
                    ),
                    warnings=(() if scores else ("zero applicable samples",)),
                )
            )
    numeric_warnings = []
    if numeric_missing:
        numeric_warnings.append(
            f"{numeric_missing} missing or unmatched numeric fields excluded"
        )
    if not numeric_samples:
        numeric_warnings.append("zero applicable numeric samples")
    metrics.extend(
        [
            _metric(
                "within_tolerance_agreement",
                "canonical_facts.numeric_value",
                numeric_samples,
                (
                    Decimal(numeric_matches) / Decimal(numeric_samples)
                    if numeric_samples
                    else None
                ),
                warnings=numeric_warnings,
            ),
            _metric(
                "mean_absolute_difference",
                "canonical_facts.numeric_value",
                numeric_samples,
                (
                    sum(absolute_differences, Decimal("0"))
                    / Decimal(numeric_samples)
                    if numeric_samples
                    else None
                ),
                warnings=numeric_warnings,
            ),
            _metric(
                "mean_relative_difference",
                "canonical_facts.numeric_value",
                numeric_samples,
                (
                    sum(relative_differences, Decimal("0"))
                    / Decimal(numeric_samples)
                    if numeric_samples
                    else None
                ),
                warnings=numeric_warnings,
            ),
            _metric(
                "disagreement_count",
                "material_fields",
                len(pairs),
                Decimal(disagreements),
            ),
            _metric(
                "field_missingness_count",
                "canonical_facts.numeric_value",
                len(pairs),
                Decimal(numeric_missing),
                warnings=numeric_warnings,
            ),
        ]
    )
    return {
        "bundle_id": bundle.bundle_id,
        "synthetic_or_calibration_only": bundle.lifecycle_class.value
        in ("engineering_fixture", "annotation_calibration"),
        "record_pair_count": len(pairs),
        "metrics": metrics,
        "warnings": (
            "Agreement from fixtures or calibration is process evidence, not a research result.",
        ),
    }
