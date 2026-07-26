import json
from decimal import Decimal
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    AnnotationStatus,
    annotation_bundle_from_dict,
    load_annotation_bundle,
)


FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1c"
    / "annotations.json"
)


def data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_valid_independent_annotations_and_assignments():
    bundle = load_annotation_bundle(FIXTURE)

    assert len(bundle.annotations) == 2
    assert len({item.annotator_id for item in bundle.annotations}) == 2
    assert all(
        item.annotation_status is AnnotationStatus.COMPLETED
        for item in bundle.assignments
    )


def test_decimal_precision_is_preserved():
    fact = load_annotation_bundle(FIXTURE).annotations[0].canonical_facts[0]

    assert fact.numeric_value == Decimal("100.00")
    assert fact.numeric_value.as_tuple().exponent == -2


def test_canonical_fact_requires_source_evidence():
    payload = data()
    payload["annotations"][0]["canonical_facts"][0]["evidence_ids"] = []

    with pytest.raises(ContractValidationError, match="source evidence"):
        annotation_bundle_from_dict(payload)


def test_unsupported_conclusion_boundaries_are_required():
    payload = data()
    payload["annotations"][0]["prohibited_unsupported_conclusions"] = []

    with pytest.raises(ContractValidationError, match="unsupported conclusion"):
        annotation_bundle_from_dict(payload)


def test_model_only_verification_cannot_define_ground_truth():
    payload = data()
    payload["annotations"][0]["canonical_facts"][0][
        "verification_method"
    ] = "model_only"

    with pytest.raises(ContractValidationError, match="model-only"):
        annotation_bundle_from_dict(payload)


def test_annotation_schema_version_mismatch_is_rejected():
    payload = data()
    payload["annotations"][0]["annotation_schema_version"] = "2.0.0"

    with pytest.raises(ContractValidationError, match="schema version mismatch"):
        annotation_bundle_from_dict(payload)


def test_completed_annotation_requires_completed_assignment():
    payload = data()
    payload["assignments"][0]["annotation_status"] = "in_progress"
    payload["assignments"][0]["completed_at"] = None

    with pytest.raises(ContractValidationError, match="completed assignment"):
        annotation_bundle_from_dict(payload)
