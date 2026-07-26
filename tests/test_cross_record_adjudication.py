from copy import deepcopy
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import annotation_bundle_from_dict

from phase1d_a1_helpers import (
    READY,
    adjudicated_annotation_payload,
    read_json,
)


def test_cross_record_adjudication_is_rejected():
    payload = read_json(READY / "annotation-bundle.json")
    payload["adjudications"] = [
        {
            "record_id": "different-record",
            "disputed_fields": ["task_stratum"],
            "independent_annotation_ids": [
                "annotation-ready-a",
                "annotation-ready-b",
            ],
            "resolution": "use source-grounded value",
            "resolution_rationale": "fixture adversarial construction",
            "adjudicator_id": "fixture-independent-adjudicator",
            "escalation_status": "resolved",
            "confidence": "1",
            "timestamp": "2026-07-26T05:30:00+00:00",
            "adjudication_id": "adjudication-cross-record",
                "annotation_schema_version": "3.0.0",
                "resolved_fields": ["task_stratum"],
                "field_resolutions": [
                    {
                        "field_name": "task_stratum",
                        "selected_annotation_id": "annotation-ready-a",
                    }
                ],
        }
    ]

    with pytest.raises(ContractValidationError, match="same record"):
        annotation_bundle_from_dict(payload)


def test_duplicate_adjudication_for_one_record_is_rejected():
    payload = read_json(READY / "annotation-bundle.json")
    decision = {
        "record_id": "phase1d-a-ready-001",
        "disputed_fields": ["task_stratum"],
        "independent_annotation_ids": [
            "annotation-ready-a",
            "annotation-ready-b",
        ],
        "resolution": "use source-grounded value",
        "resolution_rationale": "fixture adversarial construction",
        "adjudicator_id": "fixture-independent-adjudicator",
        "escalation_status": "resolved",
        "confidence": "1",
        "timestamp": "2026-07-26T05:30:00+00:00",
        "adjudication_id": "adjudication-duplicate",
        "annotation_schema_version": "3.0.0",
        "resolved_fields": ["task_stratum"],
        "field_resolutions": [
            {
                "field_name": "task_stratum",
                "selected_annotation_id": "annotation-ready-a",
            }
        ],
    }
    payload["adjudications"] = [decision, deepcopy(decision)]

    with pytest.raises(ContractValidationError, match="duplicate adjudication"):
        annotation_bundle_from_dict(payload)


def test_gold_content_must_match_unanimous_annotations():
    payload = read_json(READY / "annotation-bundle.json")
    payload["gold_annotations"][0]["canonical_facts"][0]["raw_value"] = "USD 999"
    payload["gold_annotations"][0]["canonical_facts"][0]["numeric_value"] = "999"

    with pytest.raises(ContractValidationError, match="gold.*resolution|gold.*annotations"):
        annotation_bundle_from_dict(payload)


def test_valid_same_record_adjudication_and_bound_gold_pass():
    payload = adjudicated_annotation_payload(
        "2026-07-26T05:30:00+00:00"
    )

    bundle = annotation_bundle_from_dict(payload)

    assert bundle.adjudications[0].record_id == bundle.gold_annotations[0].record_id
    assert (
        bundle.adjudications[0].adjudication_id
        == bundle.gold_annotations[0].adjudication_id
    )


def test_gold_must_match_the_selected_field_resolution():
    payload = adjudicated_annotation_payload(
        "2026-07-26T05:30:00+00:00",
        selected_annotation_id="annotation-ready-b",
    )

    with pytest.raises(
        ContractValidationError,
        match="correspond to the adjudication resolution",
    ):
        annotation_bundle_from_dict(payload)
