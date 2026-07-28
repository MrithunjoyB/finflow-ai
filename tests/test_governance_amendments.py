import hashlib
import json
from pathlib import Path

from finflow_experiments.evidence_contracts import (
    governance_amendment_from_dict,
)

ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE = ROOT / "research" / "dataset-governance"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_governance_semantic_changes_are_versioned():
    assert load(GOVERNANCE / "lifecycle-policy.json")["policy_version"] == "3.0.0"
    assert load(GOVERNANCE / "privacy-policy.json")["policy_version"] == "3.0.0"
    assert load(GOVERNANCE / "licence-policy.json")["policy_version"] == "3.0.0"
    assert load(GOVERNANCE / "annotation-schema.json")["schema_version"] == "3.0.0"
    assert load(GOVERNANCE / "split-policy.json")["policy_version"] == "3.0.0"
    assert (
        load(GOVERNANCE / "split-field-registry.json")["registry_version"]
        == "3.0.0"
    )


def test_amendment_records_old_new_versions_and_compatibility():
    amendment = load(
        GOVERNANCE
        / "amendments"
        / "phase1d-a-governance-hardening.json"
    )

    assert amendment["amendment_id"] == "phase1d-a-governance-hardening"
    assert amendment["previous_versions"]["lifecycle_policy"] == "1.0.0"
    assert amendment["new_versions"]["lifecycle_policy"] == "2.0.0"
    assert amendment["changed_invariants"]
    assert "historical development evidence" in amendment["compatibility_impact"]
    assert amendment["real_data_admitted"] is False
    assert amendment["research_results_added"] is False
    correction = load(
        GOVERNANCE
        / "amendments"
        / "phase1d-a1-evidence-binding.json"
    )
    assert correction["previous_versions"]["lifecycle_policy"] == "2.0.0"
    assert correction["new_versions"]["lifecycle_policy"] == "3.0.0"


def test_protocol_remains_unamended_draft_and_preregistration_remains_candidate():
    protocol_path = ROOT / "research" / "protocol.json"
    protocol = load(protocol_path)
    preregistration = load(GOVERNANCE / "preregistration-candidate.json")

    assert protocol["protocol_version"] == "0.1.0"
    assert protocol["status"] == "draft_pre_registration"
    assert hashlib.sha256(protocol_path.read_bytes()).hexdigest() == (
        "56bdab28b6ae2d253ce53c5318a56e8b2a202535a8a650cf33573e5763d2e1ca"
    )
    assert preregistration["status"] == "preregistration_candidate"
    assert preregistration["protocol_version"] == "0.1.0"
    assert preregistration["result_claims"] == []


def test_preregistration_hashes_reference_hardened_policies():
    preregistration = load(GOVERNANCE / "preregistration-candidate.json")
    policy_hashes = {
        item.rsplit(":", 1)[0]: item.rsplit(":", 1)[1]
        for item in preregistration["dataset_policy_hashes"]
    }
    for name in (
        "licence-policy.json",
        "lifecycle-policy.json",
        "privacy-policy.json",
        "split-field-registry.json",
    ):
        reference = f"research/dataset-governance/{name}"
        assert policy_hashes[reference] == hashlib.sha256(
            (GOVERNANCE / name).read_bytes()
        ).hexdigest()
    assert preregistration["annotation_schema_sha256"] == hashlib.sha256(
        (GOVERNANCE / "annotation-schema.json").read_bytes()
    ).hexdigest()
    assert preregistration["split_policy_sha256"] == hashlib.sha256(
        (GOVERNANCE / "split-policy.json").read_bytes()
    ).hexdigest()


def test_phase1d_a3_amendment_versions_prior_authority_change():
    amendment = load(
        GOVERNANCE
        / "amendments"
        / "phase1d-a3-prior-authority-readiness.json"
    )

    parsed = governance_amendment_from_dict(amendment)

    assert parsed.amendment_id == "phase1d-a3-prior-authority-readiness"
    assert parsed.previous_versions["prior_verified_state"] == "1.0.0"
    assert "evaluator-issued-proof" in parsed.new_versions[
        "prior_verified_state"
    ]
    assert "3.0.2" in parsed.new_versions["split_policy"]
    assert parsed.real_data_admitted is False
    assert parsed.research_results_added is False
