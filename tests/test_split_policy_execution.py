import hashlib
import json
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    DatasetSplitAssignment,
    governance_registry_from_dict,
    load_governance_registry,
    split_policy_from_dict,
)
from finflow_experiments.splits import (
    PROTOCOL_PILOT_STRATA,
    plan_split,
    validate_protected_reassignment,
)


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"


def registry_data():
    return json.loads((ROOT / "valid-registry.json").read_text(encoding="utf-8"))


def policy_data():
    return json.loads(
        (ROOT / "fixture-split-policy.json").read_text(encoding="utf-8")
    )


@pytest.mark.parametrize(
    ("field_name", "field_value", "message"),
    [
        ("grouping_fields", ["decorative_field"], "unsupported grouping"),
        ("balancing_fields", ["decorative_field"], "unsupported balancing"),
    ],
)
def test_unsupported_split_fields_fail_at_policy_load(
    field_name,
    field_value,
    message,
):
    payload = policy_data()
    payload[field_name] = field_value
    with pytest.raises(ContractValidationError, match=message):
        split_policy_from_dict(payload)


def test_declared_grouping_field_changes_execution_constraints():
    payload = registry_data()
    payload["records"][1]["entity_group_id"] = payload["records"][0][
        "entity_group_id"
    ]
    registry = governance_registry_from_dict(payload)

    grouped_policy = policy_data()
    grouped_policy["grouping_fields"] = ["entity_group_id"]
    with pytest.raises(ContractValidationError, match="infeasible"):
        plan_split(
            registry,
            split_policy_from_dict(grouped_policy),
        )

    independent_policy = policy_data()
    independent_policy["grouping_fields"] = ["document_fingerprint"]
    independent, _ = plan_split(
        registry,
        split_policy_from_dict(independent_policy),
    )
    assert len({item.assigned_split for item in independent}) == 2


def test_exact_protocol_stratum_identities_not_only_count_are_enforced():
    payload = registry_data()
    template = payload["records"][0]
    records = []
    for index in range(60):
        record = deepcopy(template)
        record["candidate_id"] = f"pilot-{index:03d}"
        record["lifecycle_class"] = "pilot_benchmark"
        record["origin_lifecycle_class"] = "pilot_benchmark"
        record["proposed_stratum"] = f"wrong_stratum_{index // 10}"
        record["document_fingerprint"] = hashlib.sha256(
            f"document-{index}".encode()
        ).hexdigest()
        record["screening_text"] = None
        record["entity_group_id"] = f"entity-{index}"
        record["template_family_id"] = f"template-{index}"
        record["underlying_record_id"] = f"underlying-{index}"
        record["source_provenance"]["source_family_id"] = f"source-{index}"
        records.append(record)
    payload["records"] = records
    payload["lifecycle_classes"] = ["pilot_benchmark"]
    registry = governance_registry_from_dict(payload)
    policy_payload = policy_data()
    policy_payload["allowed_lifecycle_classes"] = ["pilot_benchmark"]
    policy_payload["split_allocations"] = [
        {
            "split_label": "pilot_frozen",
            "proportion": None,
            "fixed_count": 60,
            "protected_holdout": True,
            "final_evaluation": False,
        }
    ]
    policy_payload["grouping_fields"] = ["document_fingerprint"]
    policy_payload["required_pilot_strata"] = list(PROTOCOL_PILOT_STRATA)

    with pytest.raises(ContractValidationError, match="exact protocol stratum"):
        plan_split(registry, split_policy_from_dict(policy_payload))


def test_balance_tolerance_is_recorded_and_enforced():
    registry = load_governance_registry(ROOT / "leakage-registry.json")
    payload = policy_data()
    payload["balance_tolerance"] = "0"
    payload["grouping_fields"] = ["entity_group_id"]

    with pytest.raises(
        ContractValidationError,
        match="balance tolerance|allocation is infeasible",
    ):
        plan_split(registry, split_policy_from_dict(payload))


def test_protected_reassignment_requires_complete_amendment_evidence():
    old = DatasetSplitAssignment(
        record_id="record",
        assigned_split="protected",
        group_ids=("entity:one",),
        assignment_reason="frozen",
        policy_version="1.0.0",
        seed=1,
        assignment_digest="a" * 64,
        protected_holdout=True,
        amendment_id=None,
    )
    incomplete = replace(
        old,
        assigned_split="replacement",
        policy_version="2.0.0",
        assignment_digest="b" * 64,
        amendment_id="amendment-1",
        previous_assignment_digest=old.assignment_digest,
    )
    with pytest.raises(ContractValidationError, match="reason, reviewer, timestamp"):
        validate_protected_reassignment((old,), (incomplete,))

    complete = replace(
        incomplete,
        amendment_reason="documented fixture reassignment",
        amendment_reviewer_id="fixture-split-reviewer",
        amendment_timestamp=datetime(2026, 7, 26, tzinfo=timezone.utc),
    )
    validate_protected_reassignment((old,), (complete,))
    with pytest.raises(ContractValidationError, match="cannot disappear"):
        validate_protected_reassignment((old,), ())


def test_same_inputs_policy_and_seed_are_deterministic():
    registry = load_governance_registry(ROOT / "valid-registry.json")
    policy = split_policy_from_dict(policy_data())
    first = plan_split(registry, policy)
    second = plan_split(registry, policy)
    assert first == second
