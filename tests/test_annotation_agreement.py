from decimal import Decimal
from pathlib import Path

from finflow_core.dataset_contracts import (
    AnnotationBundle,
    LifecycleClass,
    load_annotation_bundle,
)
from finflow_experiments.annotation import (
    agreement_report,
    cohens_kappa,
    numeric_agreement,
    set_agreement,
)


FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1c"
    / "annotations.json"
)


def test_exact_categorical_agreement_and_kappa_edge_case():
    report = agreement_report(load_annotation_bundle(FIXTURE))
    exact = next(
        item
        for item in report["metrics"]
        if item.metric == "exact_agreement"
        and item.applicable_field == "task_stratum"
    )
    kappa = next(item for item in report["metrics"] if item.metric == "cohens_kappa")

    assert exact.value == Decimal("1")
    assert kappa.value is None
    assert "undefined" in kappa.warnings[0]


def test_cohens_kappa_for_non_degenerate_labels():
    value, warnings = cohens_kappa(
        ["a", "a", "b", "b"], ["a", "b", "b", "b"]
    )

    assert value == Decimal("0.5")
    assert warnings == ()


def test_evidence_set_precision_recall_and_f1():
    precision, recall, f1 = set_agreement({"a", "b"}, {"b", "c"})

    assert precision == recall == f1 == Decimal("0.5")


def test_numeric_agreement_reports_absolute_and_relative_differences():
    agrees, absolute, relative = numeric_agreement(
        Decimal("100.00"),
        Decimal("100.01"),
        Decimal("0.01"),
        Decimal("0.00001"),
    )

    assert agrees is True
    assert absolute == Decimal("0.01")
    assert relative > 0


def test_zero_applicable_samples_and_missingness_warn():
    empty = AnnotationBundle(
        schema_version="1.0.0",
        bundle_id="empty-calibration",
        lifecycle_class=LifecycleClass.ANNOTATION_CALIBRATION,
        assignments=(),
        annotations=(),
        adjudications=(),
        gold_annotations=(),
    )
    report = agreement_report(empty)

    assert report["record_pair_count"] == 0
    assert all(
        item.value is None
        for item in report["metrics"]
        if item.sample_count == 0
        and item.metric not in ("disagreement_count", "field_missingness_count")
    )
    assert any(
        "zero applicable" in warning
        for item in report["metrics"]
        for warning in item.warnings
    )
