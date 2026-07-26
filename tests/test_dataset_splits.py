import json
from dataclasses import replace
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    DatasetSplitAssignment,
    load_governance_registry,
    load_split_policy,
    split_policy_from_dict,
)
from finflow_experiments.splits import (
    plan_split,
    validate_protected_reassignment,
)


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"
REGISTRY = ROOT / "valid-registry.json"
POLICY = ROOT / "fixture-split-policy.json"


def policy_data():
    return json.loads(POLICY.read_text(encoding="utf-8"))


def test_same_seed_produces_identical_deterministic_assignments():
    registry = load_governance_registry(REGISTRY)
    policy = load_split_policy(POLICY)

    first, first_report = plan_split(registry, policy)
    second, second_report = plan_split(registry, policy)

    assert first == second
    assert first_report == second_report
    assert [item.assignment_digest for item in first] == [
        item.assignment_digest for item in second
    ]


def test_different_seed_is_recorded():
    registry = load_governance_registry(REGISTRY)
    payload = policy_data()
    payload["random_seed"] = 1733
    assignments, report = plan_split(registry, split_policy_from_dict(payload))

    assert report["seed"] == 1733
    assert {item.seed for item in assignments} == {1733}


def test_balance_report_contains_all_required_fields():
    _, report = plan_split(
        load_governance_registry(REGISTRY), load_split_policy(POLICY)
    )

    assert set(report["balance"]) == {
        "stratum",
        "media_type",
        "source_type",
        "data_classification",
        "entity_group",
        "template_family",
    }


def test_related_entity_and_template_group_never_crosses_a_boundary():
    registry = load_governance_registry(ROOT / "leakage-registry.json")
    assignments, _ = plan_split(registry, load_split_policy(POLICY))

    assert len({item.assigned_split for item in assignments}) == 1


def test_calibration_cannot_enter_final_evaluation():
    payload = policy_data()
    payload["split_allocations"][1]["final_evaluation"] = True
    policy = split_policy_from_dict(payload)

    with pytest.raises(ContractValidationError, match="cannot enter final"):
        plan_split(load_governance_registry(REGISTRY), policy)


def test_protected_holdout_cannot_be_silently_reassigned():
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
    new = replace(
        old,
        assigned_split="development",
        assignment_digest="b" * 64,
        protected_holdout=False,
    )

    with pytest.raises(ContractValidationError, match="versioned amendment"):
        validate_protected_reassignment((old,), (new,))
