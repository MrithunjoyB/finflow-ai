import json
from copy import deepcopy
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    governance_registry_from_dict,
    split_policy_from_dict,
)
from finflow_experiments.splits import plan_split


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"


def registry_data():
    return json.loads((ROOT / "valid-registry.json").read_text(encoding="utf-8"))


def policy_data():
    return json.loads(
        (ROOT / "fixture-split-policy.json").read_text(encoding="utf-8")
    )


def test_engineering_and_calibration_origins_cannot_be_promoted():
    engineering = registry_data()
    engineering["records"][1]["lifecycle_class"] = "main_benchmark"
    engineering["lifecycle_classes"].append("main_benchmark")
    with pytest.raises(ContractValidationError, match="cannot be relabelled"):
        governance_registry_from_dict(engineering)

    calibration = registry_data()
    calibration["records"][0]["lifecycle_class"] = "main_benchmark"
    calibration["lifecycle_classes"].append("main_benchmark")
    with pytest.raises(ContractValidationError, match="calibration origins"):
        governance_registry_from_dict(calibration)


def test_candidate_cannot_be_eligible_or_split_ready():
    payload = registry_data()
    record = payload["records"][0]
    record["workflow_state"] = "candidate"
    record["workflow_history"] = ["candidate"]

    with pytest.raises(ContractValidationError, match="cannot be eligible"):
        governance_registry_from_dict(payload)


def test_current_workflow_must_match_complete_valid_history():
    mismatch = registry_data()
    mismatch["records"][0]["workflow_state"] = "assigned"
    with pytest.raises(ContractValidationError, match="must end"):
        governance_registry_from_dict(mismatch)

    invalid = registry_data()
    invalid["records"][0]["workflow_history"] = ["candidate", "assigned"]
    invalid["records"][0]["workflow_state"] = "assigned"
    with pytest.raises(ContractValidationError, match="invalid lifecycle transition"):
        governance_registry_from_dict(invalid)


def test_terminal_records_cannot_be_silently_reactivated_or_mutated():
    excluded = registry_data()
    excluded["records"][0]["workflow_history"] = [
        "candidate",
        "excluded",
        "privacy_reviewed",
    ]
    excluded["records"][0]["workflow_state"] = "privacy_reviewed"
    with pytest.raises(ContractValidationError, match="invalid lifecycle transition"):
        governance_registry_from_dict(excluded)

    frozen = registry_data()
    frozen["records"][0]["workflow_history"] = [
        "candidate",
        "privacy_reviewed",
        "eligible",
        "assigned",
        "independently_annotated",
        "quality_checked",
        "frozen",
        "withdrawn",
    ]
    frozen["records"][0]["workflow_state"] = "withdrawn"
    frozen["records"][0]["eligibility_status"] = "withdrawn"
    frozen["records"][0]["split_eligibility"] = False
    frozen["records"][0]["exclusion_reasons"] = ["post-freeze mutation"]
    with pytest.raises(ContractValidationError, match="invalid lifecycle transition"):
        governance_registry_from_dict(frozen)


def test_unknown_group_identity_is_explicit_and_blocks_protected_split():
    payload = registry_data()
    record = payload["records"][0]
    record["entity_group_id"] = None
    record["unresolved_grouping_fields"] = ["entity_group_id"]
    registry = governance_registry_from_dict(payload)
    assert registry.records[0].entity_group_id is None
    assert registry.records[0].unresolved_grouping_fields == ("entity_group_id",)

    policy_payload = policy_data()
    policy_payload["grouping_fields"] = ["entity_group_id"]
    policy_payload["split_allocations"][0]["protected_holdout"] = True
    policy = split_policy_from_dict(policy_payload)
    with pytest.raises(ContractValidationError, match="unresolved grouping"):
        plan_split(registry, policy)


def test_known_group_cannot_also_be_marked_unresolved():
    payload = registry_data()
    payload["records"][0]["unresolved_grouping_fields"] = ["entity_group_id"]

    with pytest.raises(ContractValidationError, match="both known"):
        governance_registry_from_dict(payload)
