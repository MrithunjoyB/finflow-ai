import json
from copy import deepcopy
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    annotation_bundle_from_dict,
    load_annotation_bundle,
)
from finflow_experiments.annotation import agreement_report


PHASE1C = (
    Path(__file__).parent / "fixtures" / "research" / "phase1c"
)
READY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1d_a"
    / "valid_bundle"
    / "annotation-bundle.json"
)


def data(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_benchmark_freeze_requires_gold_and_qc():
    payload = data(PHASE1C / "annotations.json")
    payload["lifecycle_class"] = "main_benchmark"
    with pytest.raises(ContractValidationError, match="final gold"):
        annotation_bundle_from_dict(payload)

    payload = data(READY)
    payload["gold_annotations"][0]["quality_checked"] = False
    with pytest.raises(ContractValidationError, match="quality control"):
        annotation_bundle_from_dict(payload)


def test_material_disagreement_requires_adjudication():
    payload = data(READY)
    payload["annotations"][1]["task_stratum"] = "mixed_ambiguous"

    with pytest.raises(ContractValidationError, match="without adjudication"):
        annotation_bundle_from_dict(payload)


def test_benchmark_requires_two_distinct_completed_blind_annotators():
    payload = data(READY)
    second_assignment = payload["assignments"][1]
    second_annotation = payload["annotations"][1]
    second_assignment["annotator_id"] = "fixture-annotator-a"
    second_annotation["annotator_id"] = "fixture-annotator-a"

    with pytest.raises(
        ContractValidationError,
        match="completed independent|exactly two",
    ):
        annotation_bundle_from_dict(payload)

    payload = data(READY)
    payload["assignments"][1]["blind"] = False
    with pytest.raises(ContractValidationError, match="must be blind"):
        annotation_bundle_from_dict(payload)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("calculation", "calculation source fact"),
        ("warning", "warning evidence"),
        ("boundary", "boundaries evidence"),
    ],
)
def test_all_annotation_reference_types_must_resolve(mutation, message):
    if mutation in ("calculation", "warning"):
        payload = data(PHASE1C / "annotations.json")
        annotation = payload["annotations"][0]
        if mutation == "calculation":
            annotation["expected_calculations"][0]["source_fact_ids"] = [
                "missing-fact"
            ]
        else:
            annotation["expected_warnings"][0]["evidence_ids"] = [
                "missing-evidence"
            ]
    else:
        payload = data(READY)
        payload["annotations"][0]["unsupported_conclusion_boundaries"][0][
            "evidence_ids"
        ] = ["missing-evidence"]

    with pytest.raises(ContractValidationError, match=message):
        annotation_bundle_from_dict(payload)


def test_hardened_material_risks_require_resolvable_evidence():
    payload = data(READY)
    for annotation in payload["annotations"]:
        annotation["material_risks"] = ["fictional material risk"]
    payload["gold_annotations"][0]["material_risks"] = [
        "fictional material risk"
    ]

    with pytest.raises(ContractValidationError, match="material risks"):
        annotation_bundle_from_dict(payload)


def test_gold_annotation_references_are_independently_validated():
    payload = data(READY)
    payload["gold_annotations"][0]["expected_warnings"][0]["evidence_ids"] = [
        "dangling"
    ]

    with pytest.raises(ContractValidationError, match="warning evidence"):
        annotation_bundle_from_dict(payload)


def test_calibration_reduced_rules_remain_calibration_only():
    bundle = load_annotation_bundle(PHASE1C / "annotations.json")
    report = agreement_report(bundle)

    assert report["synthetic_or_calibration_only"] is True
    assert not bundle.gold_annotations
