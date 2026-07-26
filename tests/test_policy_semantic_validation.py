import json
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import split_policy_from_dict
from finflow_experiments.evidence_contracts import (
    canonical_sha256,
    governance_amendment_from_dict,
    lifecycle_policy_from_dict,
    split_field_registry_from_dict,
)


ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE = ROOT / "research" / "dataset-governance"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_policy_unknown_fields_and_unsupported_versions_fail():
    policy = _read(GOVERNANCE / "lifecycle-policy.json")
    policy["decorative"] = True
    with pytest.raises(ContractValidationError, match="unknown fields"):
        lifecycle_policy_from_dict(policy)

    policy = _read(GOVERNANCE / "lifecycle-policy.json")
    policy["policy_version"] = "4.0.0"
    with pytest.raises(ContractValidationError, match="unsupported"):
        lifecycle_policy_from_dict(policy)


def test_same_version_semantic_mutation_fails_digest_validation():
    policy = _read(GOVERNANCE / "lifecycle-policy.json")
    policy["record_state_machine"]["candidate"] = ["frozen"]
    policy["policy_semantics_sha256"] = canonical_sha256(
        {
            key: value
            for key, value in policy.items()
            if key != "policy_semantics_sha256"
        }
    )

    with pytest.raises(ContractValidationError, match="unsupported.*semantics"):
        lifecycle_policy_from_dict(policy)


def test_v2_split_policy_missing_required_field_has_no_v1_default():
    policy = _read(
        ROOT
        / "tests"
        / "fixtures"
        / "research"
        / "phase1d_a"
        / "valid_bundle"
        / "split-policy.json"
    )
    policy["policy_version"] = "2.0.0"
    policy.pop("field_registry_version")

    with pytest.raises(ContractValidationError, match="missing fields"):
        split_policy_from_dict(policy)


def test_semantically_empty_amendment_fails():
    amendment = _read(
        GOVERNANCE / "amendments" / "phase1d-a1-evidence-binding.json"
    )
    amendment["new_versions"] = dict(amendment["previous_versions"])

    with pytest.raises(ContractValidationError, match="semantically empty"):
        governance_amendment_from_dict(amendment)

    amendment = _read(
        GOVERNANCE / "amendments" / "phase1d-a1-evidence-binding.json"
    )
    amendment["previous_versions"]["privacy_policy"] = "1.0.0"
    with pytest.raises(
        ContractValidationError,
        match="old and new policy objects",
    ):
        governance_amendment_from_dict(amendment)


def test_split_field_registry_is_typed_and_digest_bound():
    registry = split_field_registry_from_dict(
        _read(GOVERNANCE / "split-field-registry.json")
    )
    assert registry.by_id["entity_group_id"].behaviour == "grouping"
    assert registry.by_id["stratum"].behaviour == "balancing"

    mutated = _read(GOVERNANCE / "split-field-registry.json")
    mutated["fields"][0]["unknown"] = "decorative"
    with pytest.raises(ContractValidationError, match="unknown fields"):
        split_field_registry_from_dict(mutated)

    mutated = _read(GOVERNANCE / "split-field-registry.json")
    mutated["fields"][0]["missing_value_policy"] = "silently accept"
    mutated["registry_semantics_sha256"] = canonical_sha256(
        {
            key: value
            for key, value in mutated.items()
            if key != "registry_semantics_sha256"
        }
    )
    with pytest.raises(
        ContractValidationError,
        match="unsupported split field registry semantics",
    ):
        split_field_registry_from_dict(mutated)
