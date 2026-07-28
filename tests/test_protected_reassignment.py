import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    load_governance_registry,
    load_split_policy,
)
from finflow_experiments.freeze_readiness import evaluate_freeze_readiness
from finflow_experiments.splits import plan_split

from phase1d_a1_helpers import (
    READY,
    assume_manifest_code_provenance,
    bind_artifact,
    copied_ready_bundle,
    mutate_artifact,
    read_json,
    write_json,
)


def test_readiness_requires_prior_artifact_for_declared_replacement(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)

    def declare_replacement(policy):
        policy.update(
            {
                "amendment_id": "fixture-protected-replacement",
                "amendment_reason": "exercise prior plan requirement",
                "amendment_reviewer_id": "fixture-reviewer",
                "amendment_timestamp": "2026-07-26T08:00:00+00:00",
                "previous_assignment_sha256": "a" * 64,
                "previous_policy_version": "2.0.0",
                "previous_policy_sha256": "b" * 64,
                "previous_policy_semantic_sha256": "c" * 64,
                "prior_verified_state_sha256": "d" * 64,
                "changed_assignment_record_ids": [
                    "phase1d-a-ready-001"
                ],
            }
        )

    policy_path = mutate_artifact(
        bundle,
        "split_policy",
        declare_replacement,
    )
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    preregistration_path = Path(
        manifest["artifacts"]["preregistration"]["path"]
    )
    preregistration = read_json(preregistration_path)
    preregistration["split_policy_sha256"] = hashlib.sha256(
        policy_path.read_bytes()
    ).hexdigest()
    write_json(preregistration_path, preregistration)
    bind_artifact(bundle, "preregistration", preregistration_path)
    assume_manifest_code_provenance(
        monkeypatch,
        bundle / "freeze-readiness-manifest.json",
    )
    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "incomplete"
    assert any(
        "prior verified-state" in reason
        for reason in report.blocking_reasons
    )


def test_previous_assignment_digest_must_match_supplied_plan():
    registry = load_governance_registry(READY / "registry.json")
    policy = load_split_policy(READY / "split-policy.json")
    previous, _ = plan_split(registry, policy)
    replacement = replace(
        policy,
        amendment_id="fixture-protected-replacement",
        amendment_reason="exercise mismatched prior digest",
        amendment_reviewer_id="fixture-reviewer",
        amendment_timestamp=datetime(2026, 7, 26, 8, tzinfo=timezone.utc),
        previous_assignment_sha256="a" * 64,
        previous_policy_version="2.0.0",
        previous_policy_sha256="b" * 64,
        previous_policy_semantic_sha256="c" * 64,
        prior_verified_state_sha256="d" * 64,
        changed_assignment_record_ids=("phase1d-a-ready-001",),
    )

    with pytest.raises(ContractValidationError, match="hash does not match"):
        plan_split(
            registry,
            replacement,
            previous_assignments=previous,
        )
