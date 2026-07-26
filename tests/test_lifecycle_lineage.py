import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    dataset_contract_to_dict,
    governance_registry_from_dict,
)
from finflow_experiments.evidence_contracts import (
    canonical_sha256,
    lifecycle_lineage_from_dict,
    lifecycle_policy_from_dict,
    validate_lifecycle_lineage,
)

from phase1d_a1_helpers import READY


ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_simulated_lineage_binds_origin_and_complete_history():
    registry = governance_registry_from_dict(_read(READY / "registry.json"))
    lineage = lifecycle_lineage_from_dict(
        _read(READY / "lifecycle-lineage.json")
    )
    policy = lifecycle_policy_from_dict(
        _read(ROOT / "research/dataset-governance/lifecycle-policy.json")
    )
    validate_lifecycle_lineage(
        lineage,
        registry,
        policy,
        registry_sha256=lineage.registry_sha256,
        evaluated_at=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
    )


def test_rewritten_origin_and_history_fail_lineage_binding():
    registry_payload = _read(READY / "registry.json")
    lineage = lifecycle_lineage_from_dict(
        _read(READY / "lifecycle-lineage.json")
    )
    policy = lifecycle_policy_from_dict(
        _read(ROOT / "research/dataset-governance/lifecycle-policy.json")
    )
    registry_payload["records"][0]["source_provenance"][
        "source_fingerprint"
    ] = "9" * 64
    registry = governance_registry_from_dict(registry_payload)
    with pytest.raises(ContractValidationError, match="origin"):
        validate_lifecycle_lineage(
            lineage,
            registry,
            policy,
            registry_sha256=lineage.registry_sha256,
            evaluated_at=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
        )

    registry_payload = _read(READY / "registry.json")
    registry_payload["records"][0]["workflow_history"] = registry_payload[
        "records"
    ][0]["workflow_history"][:-1]
    registry_payload["records"][0]["workflow_transition_records"] = (
        registry_payload["records"][0]["workflow_transition_records"][:-1]
    )
    registry_payload["records"][0]["workflow_state"] = "quality_checked"
    registry_payload["records"][0]["annotation_status"] = "quality_checked"
    registry = governance_registry_from_dict(registry_payload)
    with pytest.raises(ContractValidationError, match="history"):
        validate_lifecycle_lineage(
            lineage,
            registry,
            policy,
            registry_sha256=lineage.registry_sha256,
            evaluated_at=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
        )


def test_policy_forbidden_lifecycle_transition_fails():
    registry_payload = _read(READY / "registry.json")
    record = registry_payload["records"][0]
    record["lifecycle_class"] = "main_benchmark"
    record["lifecycle_transitions"] = [
        {
            "from_lifecycle_class": "engineering_fixture",
            "to_lifecycle_class": "main_benchmark",
            "reason": "adversarial promotion attempt",
            "actor_id": "fixture-data-steward",
            "reviewer_id": "fixture-governance-reviewer",
            "timestamp": "2026-07-26T05:30:00+00:00",
            "policy_version": "3.0.0",
            "supporting_artifact_reference": "fixture:forbidden-transition",
            "amendment_id": "phase1d-a1-evidence-binding",
        }
    ]
    registry_payload["lifecycle_classes"] = ["main_benchmark"]
    registry = governance_registry_from_dict(registry_payload)
    lineage = lifecycle_lineage_from_dict(
        _read(READY / "lifecycle-lineage.json")
    )
    lineage_record = replace(
        lineage.records[0],
        lifecycle_history_sha256=canonical_sha256(
            dataset_contract_to_dict(
                registry.records[0].lifecycle_transitions
            )
        ),
    )
    lineage = replace(lineage, records=(lineage_record,))
    policy = lifecycle_policy_from_dict(
        _read(ROOT / "research/dataset-governance/lifecycle-policy.json")
    )

    with pytest.raises(ContractValidationError, match="forbidden by policy"):
        validate_lifecycle_lineage(
            lineage,
            registry,
            policy,
            registry_sha256=lineage.registry_sha256,
            evaluated_at=datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
        )
