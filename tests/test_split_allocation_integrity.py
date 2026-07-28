from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    governance_registry_from_dict,
    split_policy_from_dict,
)
from finflow_experiments.splits import plan_split

from phase1d_a1_helpers import read_json


PHASE1C = Path(__file__).parent / "fixtures" / "research" / "phase1c"


def _registry():
    payload = read_json(PHASE1C / "valid-registry.json")
    payload["records"][1]["entity_group_id"] = payload["records"][0][
        "entity_group_id"
    ]
    return governance_registry_from_dict(payload)


def _policy():
    payload = read_json(PHASE1C / "fixture-split-policy.json")
    payload["grouping_fields"] = ["entity_group_id"]
    payload["balancing_fields"] = []
    payload["balance_tolerance"] = "10"
    return payload


def test_fixed_count_group_infeasibility_fails_explicitly():
    with pytest.raises(ContractValidationError, match="fixed split target|infeasible"):
        plan_split(_registry(), split_policy_from_dict(_policy()))


def test_protected_replacement_intent_requires_previous_plan():
    payload = _policy()
    payload.update(
        {
            "amendment_id": "fixture-replacement",
            "amendment_reason": "exercise replacement evidence",
            "amendment_reviewer_id": "fixture-reviewer",
            "amendment_timestamp": "2026-07-26T12:00:00+00:00",
            "previous_assignment_sha256": "a" * 64,
            "previous_policy_version": "0.9.0",
            "previous_policy_sha256": "b" * 64,
            "previous_policy_semantic_sha256": "c" * 64,
            "prior_verified_state_sha256": "d" * 64,
            "changed_assignment_record_ids": [
                "phase1c-engineering-001"
            ],
        }
    )

    with pytest.raises(ContractValidationError, match="previous assignment"):
        plan_split(_registry(), split_policy_from_dict(payload))
