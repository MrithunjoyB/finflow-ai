import hashlib
import json
import copy
import subprocess
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

import finflow_experiments.freeze_readiness as readiness
from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    dataset_contract_to_dict,
    load_governance_registry,
    load_split_policy,
    split_policy_from_dict,
)
from finflow_experiments.evidence_contracts import (
    canonical_sha256,
    prior_verified_state_from_dict,
    split_assignment_artifact_from_dict,
    split_field_registry_from_dict,
    split_policy_semantic_sha256,
)
from finflow_experiments.freeze_context import ArtifactSnapshot
from finflow_experiments.leakage import audit_leakage
from finflow_experiments.splits import (
    _PriorVerifiedStateProof,
    _assignment_digest,
    assignment_set_digest,
    plan_split,
)

from phase1d_a1_helpers import (
    READY,
    assume_manifest_code_provenance,
    bind_artifact,
    copied_ready_bundle,
    mutate_artifact,
    read_json,
    write_json,
)


ROOT = Path(__file__).resolve().parents[1]
FIELD_REGISTRY = (
    ROOT / "research" / "dataset-governance" / "split-field-registry.json"
)
TARGET_USE = "governance_freeze_simulation"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_payload(payload) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _fabricated_prior_attestation():
    registry_path = READY / "registry.json"
    policy_path = READY / "split-policy.json"
    registry = load_governance_registry(registry_path)
    policy = load_split_policy(policy_path)
    field_registry = split_field_registry_from_dict(
        read_json(FIELD_REGISTRY)
    )
    previous, _ = plan_split(registry, policy)
    payload = {
        "attestation_version": "1.0.0",
        "dataset_id": registry.dataset_name,
        "dataset_version": registry.dataset_version,
        "target_use": TARGET_USE,
        "target_record_ids": [item.record_id for item in previous],
        "registry_sha256": _sha(registry_path),
        "registry_semantic_sha256": canonical_sha256(registry),
        "split_policy_version": policy.policy_version,
        "split_policy_sha256": _sha(policy_path),
        "split_policy_semantic_sha256": split_policy_semantic_sha256(
            policy,
            field_registry,
            target_mode="synthetic_simulation",
        ),
        "field_registry_version": field_registry.registry_version,
        "field_registry_sha256": _sha(FIELD_REGISTRY),
        "assignment_set_sha256": assignment_set_digest(previous),
        "manifest_sha256": "e" * 64,
        "readiness_report_digest": "f" * 64,
        "readiness_decision": "ready",
        "runtime_commit_sha": "1" * 40,
        "runtime_source_sha256": "2" * 64,
        "evaluated_at": "2026-07-26T07:30:00+00:00",
    }
    payload["attestation_digest"] = canonical_sha256(payload)
    return (
        registry,
        policy,
        field_registry,
        previous,
        payload,
        prior_verified_state_from_dict(payload),
    )


def _replacement_policy(policy, previous, state_payload):
    return replace(
        policy,
        policy_version="3.0.2",
        split_allocations=(
            replace(
                policy.split_allocations[0],
                split_label="fixture_replacement",
            ),
        ),
        amendment_id="fixture-protected-replacement",
        amendment_reason="exercise authoritative prior verification",
        amendment_reviewer_id="fixture-reviewer",
        amendment_timestamp=datetime(
            2026,
            7,
            26,
            8,
            tzinfo=timezone.utc,
        ),
        previous_assignment_sha256=assignment_set_digest(previous),
        previous_policy_version=policy.policy_version,
        previous_policy_sha256=state_payload["split_policy_sha256"],
        previous_policy_semantic_sha256=state_payload[
            "split_policy_semantic_sha256"
        ],
        prior_verified_state_sha256=hashlib.sha256(
            _canonical_payload(state_payload)
        ).hexdigest(),
        changed_assignment_record_ids=("phase1d-a-ready-001",),
    )


def test_direct_plan_split_rejects_caller_regenerated_prior_state():
    (
        registry,
        policy,
        _,
        previous,
        state_payload,
        prior_state,
    ) = _fabricated_prior_attestation()
    replacement = _replacement_policy(policy, previous, state_payload)

    with pytest.raises(
        ContractValidationError,
        match="evaluator|proof|verified",
    ):
        plan_split(
            registry,
            replacement,
            previous_assignments=previous,
            prior_verified_state=prior_state,
            prior_verified_state_artifact_sha256=hashlib.sha256(
                _canonical_payload(state_payload)
            ).hexdigest(),
            target_use=TARGET_USE,
        )


def test_direct_plan_split_rejects_regenerated_registry_and_readiness_hashes():
    (
        registry,
        policy,
        _,
        previous,
        state_payload,
        _,
    ) = _fabricated_prior_attestation()
    state_payload.update(
        {
            "registry_sha256": hashlib.sha256(
                b"caller-controlled-registry"
            ).hexdigest(),
            "field_registry_sha256": hashlib.sha256(
                b"caller-controlled-fields"
            ).hexdigest(),
            "manifest_sha256": hashlib.sha256(
                b"caller-controlled-manifest"
            ).hexdigest(),
            "readiness_report_digest": hashlib.sha256(
                b"caller-controlled-report"
            ).hexdigest(),
        }
    )
    state_payload["attestation_digest"] = canonical_sha256(
        {
            key: value
            for key, value in state_payload.items()
            if key != "attestation_digest"
        }
    )
    prior_state = prior_verified_state_from_dict(state_payload)
    replacement = _replacement_policy(policy, previous, state_payload)

    with pytest.raises(
        ContractValidationError,
        match="evaluator|proof|verified",
    ):
        plan_split(
            registry,
            replacement,
            previous_assignments=previous,
            prior_verified_state=prior_state,
            prior_verified_state_artifact_sha256=hashlib.sha256(
                _canonical_payload(state_payload)
            ).hexdigest(),
            target_use=TARGET_USE,
        )


def _genuine_prior_proof(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    report = readiness.evaluate_freeze_readiness(manifest_path)
    assert report.readiness_decision == "ready"
    manifest = read_json(manifest_path)
    registry_path = Path(manifest["artifacts"]["governance_registry"]["path"])
    policy_path = Path(manifest["artifacts"]["split_policy"]["path"])
    fields_path = Path(
        manifest["artifacts"]["split_field_registry"]["path"]
    )
    assignments_path = Path(
        manifest["artifacts"]["split_assignments"]["path"]
    )
    registry = load_governance_registry(registry_path)
    policy = load_split_policy(policy_path)
    field_registry = split_field_registry_from_dict(read_json(fields_path))
    assignments_artifact = split_assignment_artifact_from_dict(
        read_json(assignments_path)
    )
    claim_payload = {
        "attestation_version": "1.0.0",
        "dataset_id": report.target_dataset_id,
        "dataset_version": report.target_dataset_version,
        "target_use": report.target_use,
        "target_record_ids": list(report.target_record_ids),
        "registry_sha256": _sha(registry_path),
        "registry_semantic_sha256": canonical_sha256(registry),
        "split_policy_version": policy.policy_version,
        "split_policy_sha256": _sha(policy_path),
        "split_policy_semantic_sha256": report.policy_references[
            "split_policy_semantic_sha256"
        ],
        "field_registry_version": field_registry.registry_version,
        "field_registry_sha256": _sha(fields_path),
        "assignment_set_sha256": assignments_artifact.assignment_set_sha256,
        "manifest_sha256": _sha(manifest_path),
        "readiness_report_digest": report.readiness_digest,
        "readiness_decision": "ready",
        "runtime_commit_sha": report.code_commit_sha,
        "runtime_source_sha256": report.source_tree_sha256,
        "evaluated_at": report.evaluation_timestamp,
    }
    claim_payload["attestation_digest"] = canonical_sha256(claim_payload)
    claim_path = bundle / "prior-verified-state.json"
    write_json(claim_path, claim_payload)
    claim_snapshot = ArtifactSnapshot(
        name="prior_verified_state",
        path=claim_path,
        payload=claim_path.read_bytes(),
        sha256=_sha(claim_path),
        parsed=prior_verified_state_from_dict(claim_payload),
    )
    proof = readiness._verified_prior_state_proof(
        prior_manifest_path=manifest_path,
        claim_snapshot=claim_snapshot,
        supplied_report=report,
        repository_root=ROOT,
        visited_manifest_sha256=frozenset(),
        verification_depth=0,
    )
    return (
        proof,
        claim_snapshot,
        registry,
        policy,
        field_registry,
        assignments_artifact,
        registry_path,
        fields_path,
    )


def _genuine_replacement_policy(
    policy,
    assignments_artifact,
    claim_snapshot,
):
    return replace(
        policy,
        policy_version="3.0.2",
        split_allocations=(
            replace(
                policy.split_allocations[0],
                split_label="fixture_reassigned",
            ),
        ),
        amendment_id="fixture-protected-reassignment",
        amendment_reason="authoritative prior state was re-evaluated",
        amendment_reviewer_id="fixture-reviewer",
        amendment_timestamp=datetime(
            2026,
            7,
            26,
            13,
            tzinfo=timezone.utc,
        ),
        previous_assignment_sha256=(
            assignments_artifact.assignment_set_sha256
        ),
        previous_policy_version=policy.policy_version,
        previous_policy_sha256=(
            # Filled by the caller from the proof below.
            "0" * 64
        ),
        previous_policy_semantic_sha256="0" * 64,
        prior_verified_state_sha256=claim_snapshot.sha256,
        changed_assignment_record_ids=("phase1d-a-ready-001",),
    )


def test_genuine_evaluator_issued_proof_authorises_direct_reassignment(
    tmp_path: Path,
    monkeypatch,
):
    (
        proof,
        claim_snapshot,
        registry,
        policy,
        _,
        assignments_artifact,
        registry_path,
        fields_path,
    ) = _genuine_prior_proof(tmp_path, monkeypatch)
    replacement = replace(
        _genuine_replacement_policy(
            policy,
            assignments_artifact,
            claim_snapshot,
        ),
        previous_policy_sha256=proof.split_policy_sha256,
        previous_policy_semantic_sha256=(
            proof.split_policy_semantic_sha256
        ),
    )

    current, _ = plan_split(
        registry,
        replacement,
        previous_assignments=assignments_artifact.assignments,
        prior_verified_state=proof,
        prior_verified_state_artifact_sha256=claim_snapshot.sha256,
        target_use=TARGET_USE,
        execution_mode="local_only",
        registry_artifact_sha256=_sha(registry_path),
        field_registry_artifact_sha256=_sha(fields_path),
    )

    assert current[0].assigned_split == "fixture_reassigned"
    assert current[0].previous_assignment_digest == (
        assignments_artifact.assignments[0].assignment_digest
    )


def _genuine_reassignment_bundle(
    tmp_path: Path,
    monkeypatch,
) -> Path:
    prior_root = tmp_path / "prior"
    current_root = tmp_path / "current"
    prior_root.mkdir()
    current_root.mkdir()
    (
        proof,
        claim_snapshot,
        _,
        _,
        _,
        prior_assignments_artifact,
        _,
        _,
    ) = _genuine_prior_proof(prior_root, monkeypatch)
    prior_bundle = claim_snapshot.path.parent
    prior_manifest_path = prior_bundle / "freeze-readiness-manifest.json"
    prior_report = readiness.evaluate_freeze_readiness(prior_manifest_path)
    prior_report_path = prior_bundle / "prior-readiness-report.json"
    write_json(prior_report_path, prior_report.to_dict())

    bundle = copied_ready_bundle(current_root)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["evaluation_timestamp"] = "2026-07-26T14:00:00+00:00"
    write_json(manifest_path, manifest)
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    manifest = read_json(manifest_path)
    registry_path = Path(manifest["artifacts"]["governance_registry"]["path"])
    policy_path = Path(manifest["artifacts"]["split_policy"]["path"])
    fields_path = Path(
        manifest["artifacts"]["split_field_registry"]["path"]
    )
    registry = load_governance_registry(registry_path)
    prior_policy = load_split_policy(policy_path)
    policy_payload = read_json(policy_path)
    policy_payload.update(
        {
            "policy_version": "3.0.2",
            "amendment_id": "fixture-protected-reassignment",
            "amendment_reason": "authoritative prior state was re-evaluated",
            "amendment_reviewer_id": "fixture-reviewer",
            "amendment_timestamp": "2026-07-26T13:00:00+00:00",
            "previous_assignment_sha256": (
                prior_assignments_artifact.assignment_set_sha256
            ),
            "previous_policy_version": prior_policy.policy_version,
            "changed_assignment_record_ids": [
                "phase1d-a-ready-001"
            ],
            "previous_policy_sha256": proof.split_policy_sha256,
            "previous_policy_semantic_sha256": (
                proof.split_policy_semantic_sha256
            ),
            "prior_verified_state_sha256": claim_snapshot.sha256,
        }
    )
    policy_payload["split_allocations"][0][
        "split_label"
    ] = "fixture_reassigned"
    write_json(policy_path, policy_payload)
    bind_artifact(bundle, "split_policy", policy_path)
    policy = split_policy_from_dict(policy_payload)
    assignments, balance = plan_split(
        registry,
        policy,
        previous_assignments=prior_assignments_artifact.assignments,
        prior_verified_state=proof,
        prior_verified_state_artifact_sha256=claim_snapshot.sha256,
        target_use=TARGET_USE,
        execution_mode="local_only",
        registry_artifact_sha256=_sha(registry_path),
        field_registry_artifact_sha256=_sha(fields_path),
    )
    assignments_path = Path(
        read_json(manifest_path)["artifacts"]["split_assignments"]["path"]
    )
    write_json(
        assignments_path,
        {
            "schema_version": "3.0.0",
            "dataset_id": registry.dataset_name,
            "dataset_version": registry.dataset_version,
            "policy_version": policy.policy_version,
            "field_registry_version": policy.field_registry_version,
            "algorithm_version": policy.deterministic_algorithm_version,
            "generated_at": "2026-07-26T13:30:00+00:00",
            "target_record_ids": [
                item.record_id for item in assignments
            ],
            "assignment_set_sha256": assignment_set_digest(assignments),
            "assignments": dataset_contract_to_dict(assignments),
            "balance_report": dataset_contract_to_dict(balance),
        },
    )
    bind_artifact(bundle, "split_assignments", assignments_path)
    leakage_path = Path(
        read_json(manifest_path)["artifacts"]["leakage_audit"]["path"]
    )
    write_json(
        leakage_path,
        dataset_contract_to_dict(
            audit_leakage(
                registry,
                assignments,
                near_duplicate_threshold=policy.leakage_threshold,
                executed_at=datetime.fromisoformat(
                    "2026-07-26T14:00:00+00:00"
                ),
            )
        ),
    )
    bind_artifact(bundle, "leakage_audit", leakage_path)
    preregistration_path = Path(
        read_json(manifest_path)["artifacts"]["preregistration"]["path"]
    )
    preregistration = read_json(preregistration_path)
    preregistration["split_policy_version"] = policy.policy_version
    preregistration["split_policy_sha256"] = _sha(policy_path)
    write_json(preregistration_path, preregistration)
    bind_artifact(bundle, "preregistration", preregistration_path)
    prior_assignments_path = (
        prior_bundle / "split-assignments.json"
    )
    for name, path in (
        ("prior_split_assignments", prior_assignments_path),
        ("prior_verified_state", claim_snapshot.path),
        ("prior_freeze_manifest", prior_manifest_path),
        ("prior_readiness_report", prior_report_path),
    ):
        bind_artifact(bundle, name, path)
    return manifest_path


def test_genuine_prior_re_evaluation_allows_ready_reassignment(
    tmp_path: Path,
    monkeypatch,
):
    manifest_path = _genuine_reassignment_bundle(tmp_path, monkeypatch)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "ready"
    assert report.findings == ()


@pytest.mark.parametrize(
    "proof_factory",
    [
        lambda proof: copy.copy(proof),
        lambda proof: replace(proof),
        lambda proof: _PriorVerifiedStateProof(**vars(proof)),
    ],
)
def test_copied_reconstructed_or_direct_prior_proof_is_rejected(
    tmp_path: Path,
    monkeypatch,
    proof_factory,
):
    (
        proof,
        claim_snapshot,
        registry,
        policy,
        _,
        assignments_artifact,
        registry_path,
        fields_path,
    ) = _genuine_prior_proof(tmp_path, monkeypatch)
    replacement = replace(
        _genuine_replacement_policy(
            policy,
            assignments_artifact,
            claim_snapshot,
        ),
        previous_policy_sha256=proof.split_policy_sha256,
        previous_policy_semantic_sha256=(
            proof.split_policy_semantic_sha256
        ),
    )

    with pytest.raises(ContractValidationError, match="evaluator-issued"):
        plan_split(
            registry,
            replacement,
            previous_assignments=assignments_artifact.assignments,
            prior_verified_state=proof_factory(proof),
            prior_verified_state_artifact_sha256=claim_snapshot.sha256,
            target_use=TARGET_USE,
            execution_mode="local_only",
            registry_artifact_sha256=_sha(registry_path),
            field_registry_artifact_sha256=_sha(fields_path),
        )


def test_genuine_proof_cannot_authorise_wrong_target_or_bytes(
    tmp_path: Path,
    monkeypatch,
):
    (
        proof,
        claim_snapshot,
        registry,
        policy,
        _,
        assignments_artifact,
        registry_path,
        fields_path,
    ) = _genuine_prior_proof(tmp_path, monkeypatch)
    replacement = replace(
        _genuine_replacement_policy(
            policy,
            assignments_artifact,
            claim_snapshot,
        ),
        previous_policy_sha256=proof.split_policy_sha256,
        previous_policy_semantic_sha256=(
            proof.split_policy_semantic_sha256
        ),
    )

    with pytest.raises(ContractValidationError, match="does not bind"):
        plan_split(
            registry,
            replacement,
            previous_assignments=assignments_artifact.assignments,
            prior_verified_state=proof,
            prior_verified_state_artifact_sha256=claim_snapshot.sha256,
            target_use=TARGET_USE,
            execution_mode="local_only",
            registry_artifact_sha256=hashlib.sha256(b"wrong").hexdigest(),
            field_registry_artifact_sha256=_sha(fields_path),
        )


def _fabricated_prior_graph(
    tmp_path: Path,
    monkeypatch,
    *,
    prior_path_mode: str = "nonexistent",
) -> Path:
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    baseline_report = readiness.evaluate_freeze_readiness(manifest_path)
    assert baseline_report.readiness_decision == "ready"
    manifest = read_json(manifest_path)
    registry_path = Path(manifest["artifacts"]["governance_registry"]["path"])
    current_policy_path = Path(manifest["artifacts"]["split_policy"]["path"])
    field_registry_path = Path(
        manifest["artifacts"]["split_field_registry"]["path"]
    )
    registry = load_governance_registry(registry_path)
    current_policy = load_split_policy(current_policy_path)
    field_registry = split_field_registry_from_dict(
        read_json(field_registry_path)
    )

    prior_policy = replace(
        current_policy,
        policy_version="3.0.0",
        split_allocations=(
            replace(
                current_policy.split_allocations[0],
                split_label="fabricated_prior_protected",
            ),
        ),
    )
    prior_assignments, prior_balance = plan_split(registry, prior_policy)
    prior_policy_payload = read_json(current_policy_path)
    prior_policy_payload["policy_version"] = "3.0.0"
    prior_policy_payload["split_allocations"][0][
        "split_label"
    ] = "fabricated_prior_protected"
    prior_policy_path = bundle / "fabricated-prior-policy.json"
    write_json(prior_policy_path, prior_policy_payload)
    prior_assignments_path = bundle / "fabricated-prior-assignments.json"
    write_json(
        prior_assignments_path,
        {
            "schema_version": "3.0.0",
            "dataset_id": registry.dataset_name,
            "dataset_version": registry.dataset_version,
            "policy_version": prior_policy.policy_version,
            "field_registry_version": prior_policy.field_registry_version,
            "algorithm_version": prior_policy.deterministic_algorithm_version,
            "generated_at": "2026-07-26T07:00:00+00:00",
            "target_record_ids": [
                item.record_id for item in prior_assignments
            ],
            "assignment_set_sha256": assignment_set_digest(
                prior_assignments
            ),
            "assignments": dataset_contract_to_dict(prior_assignments),
            "balance_report": dataset_contract_to_dict(prior_balance),
        },
    )

    prior_manifest = json.loads(json.dumps(manifest))
    prior_manifest["evaluation_timestamp"] = "2026-07-26T07:30:00+00:00"
    if prior_path_mode == "nonexistent":
        for name, entry in prior_manifest["artifacts"].items():
            entry["path"] = str(
                bundle / "nonexistent-prior-artifacts" / f"{name}.json"
            )
    elif prior_path_mode == "wrong_bytes":
        prior_manifest["artifacts"]["governance_registry"]["path"] = str(
            registry_path
        )
        prior_manifest["artifacts"]["split_field_registry"]["path"] = str(
            field_registry_path
        )
        prior_manifest["artifacts"]["split_assignments"]["path"] = str(
            prior_assignments_path
        )
        wrong_policy = bundle / "wrong-prior-policy.json"
        wrong_policy.write_text("{}\n", encoding="utf-8")
        prior_manifest["artifacts"]["split_policy"]["path"] = str(
            wrong_policy
        )
    else:
        raise AssertionError(f"unsupported prior path mode: {prior_path_mode}")
    prior_manifest["artifacts"]["governance_registry"]["sha256"] = _sha(
        registry_path
    )
    prior_manifest["artifacts"]["split_policy"]["sha256"] = _sha(
        prior_policy_path
    )
    prior_manifest["artifacts"]["split_field_registry"]["sha256"] = _sha(
        field_registry_path
    )
    prior_manifest["artifacts"]["split_assignments"]["sha256"] = _sha(
        prior_assignments_path
    )
    prior_manifest_path = bundle / "fabricated-prior-manifest.json"
    write_json(prior_manifest_path, prior_manifest)
    prior_manifest_sha = _sha(prior_manifest_path)
    runtime_code = readiness._RuntimeCodeIdentity(
        commit_sha=manifest["code_commit_sha"],
        worktree_clean=True,
        source_tree_sha256=manifest["load_bearing_source_sha256"],
    )
    prior_hashes = {
        name: entry["sha256"]
        for name, entry in prior_manifest["artifacts"].items()
    }
    prior_report = readiness._report(
        manifest=prior_manifest,
        manifest_sha256=prior_manifest_sha,
        hashes=prior_hashes,
        policy_references=baseline_report.policy_references,
        passed=baseline_report.passed_checks,
        failed=(),
        warnings=(),
        blocking=(),
        coverage=baseline_report.coverage,
        decision="ready",
        runtime_code=runtime_code,
    )
    prior_report_path = bundle / "fabricated-prior-report.json"
    write_json(prior_report_path, prior_report.to_dict())
    prior_semantic = baseline_report.policy_references[
        "split_policy_semantic_sha256"
    ]
    prior_state_payload = {
        "attestation_version": "1.0.0",
        "dataset_id": registry.dataset_name,
        "dataset_version": registry.dataset_version,
        "target_use": TARGET_USE,
        "target_record_ids": [item.record_id for item in prior_assignments],
        "registry_sha256": _sha(registry_path),
        "registry_semantic_sha256": canonical_sha256(registry),
        "split_policy_version": prior_policy.policy_version,
        "split_policy_sha256": _sha(prior_policy_path),
        "split_policy_semantic_sha256": prior_semantic,
        "field_registry_version": field_registry.registry_version,
        "field_registry_sha256": _sha(field_registry_path),
        "assignment_set_sha256": assignment_set_digest(prior_assignments),
        "manifest_sha256": prior_manifest_sha,
        "readiness_report_digest": prior_report.readiness_digest,
        "readiness_decision": "ready",
        "runtime_commit_sha": manifest["code_commit_sha"],
        "runtime_source_sha256": manifest["load_bearing_source_sha256"],
        "evaluated_at": prior_manifest["evaluation_timestamp"],
    }
    prior_state_payload["attestation_digest"] = canonical_sha256(
        prior_state_payload
    )
    prior_state_path = bundle / "fabricated-prior-state.json"
    write_json(prior_state_path, prior_state_payload)
    prior_state = prior_verified_state_from_dict(prior_state_payload)

    current_policy_payload = read_json(current_policy_path)
    current_policy_payload.update(
        {
            "amendment_id": "fabricated-protected-replacement",
            "amendment_reason": "caller fabricated the complete prior graph",
            "amendment_reviewer_id": "fabricated-reviewer",
            "amendment_timestamp": "2026-07-26T08:00:00+00:00",
            "previous_assignment_sha256": assignment_set_digest(
                prior_assignments
            ),
            "previous_policy_version": prior_policy.policy_version,
            "changed_assignment_record_ids": [
                "phase1d-a-ready-001"
            ],
            "previous_policy_sha256": _sha(prior_policy_path),
            "previous_policy_semantic_sha256": prior_semantic,
            "prior_verified_state_sha256": _sha(prior_state_path),
        }
    )
    write_json(current_policy_path, current_policy_payload)
    bind_artifact(bundle, "split_policy", current_policy_path)
    current_policy = split_policy_from_dict(current_policy_payload)
    base_assignments, current_balance = plan_split(
        registry,
        load_split_policy(READY / "split-policy.json"),
    )
    current_assignments = (
        replace(
            base_assignments[0],
            assignment_digest=_assignment_digest(
                registry.records[0],
                base_assignments[0].assigned_split,
                current_policy,
                True,
            ),
            amendment_id=current_policy.amendment_id,
            previous_assignment_digest=prior_assignments[
                0
            ].assignment_digest,
            amendment_reason=current_policy.amendment_reason,
            amendment_reviewer_id=current_policy.amendment_reviewer_id,
            amendment_timestamp=current_policy.amendment_timestamp,
        ),
    )
    current_assignments_path = Path(
        read_json(manifest_path)["artifacts"]["split_assignments"]["path"]
    )
    write_json(
        current_assignments_path,
        {
            "schema_version": "3.0.0",
            "dataset_id": registry.dataset_name,
            "dataset_version": registry.dataset_version,
            "policy_version": current_policy.policy_version,
            "field_registry_version": current_policy.field_registry_version,
            "algorithm_version": current_policy.deterministic_algorithm_version,
            "generated_at": "2026-07-26T09:00:00+00:00",
            "target_record_ids": [
                item.record_id for item in current_assignments
            ],
            "assignment_set_sha256": assignment_set_digest(
                current_assignments
            ),
            "assignments": dataset_contract_to_dict(current_assignments),
            "balance_report": dataset_contract_to_dict(current_balance),
        },
    )
    bind_artifact(bundle, "split_assignments", current_assignments_path)
    leakage_path = Path(
        read_json(manifest_path)["artifacts"]["leakage_audit"]["path"]
    )
    write_json(
        leakage_path,
        dataset_contract_to_dict(
            audit_leakage(
                registry,
                current_assignments,
                near_duplicate_threshold=current_policy.leakage_threshold,
                executed_at=datetime.fromisoformat(
                    manifest["evaluation_timestamp"]
                ),
            )
        ),
    )
    bind_artifact(bundle, "leakage_audit", leakage_path)
    preregistration_path = Path(
        read_json(manifest_path)["artifacts"]["preregistration"]["path"]
    )
    preregistration = read_json(preregistration_path)
    preregistration["split_policy_sha256"] = _sha(current_policy_path)
    write_json(preregistration_path, preregistration)
    bind_artifact(bundle, "preregistration", preregistration_path)
    for name, path in (
        ("prior_split_assignments", prior_assignments_path),
        ("prior_verified_state", prior_state_path),
        ("prior_freeze_manifest", prior_manifest_path),
        ("prior_readiness_report", prior_report_path),
    ):
        bind_artifact(bundle, name, path)
    return manifest_path


def test_fabricated_prior_graph_with_nonexistent_inner_paths_is_invalid(
    tmp_path: Path,
    monkeypatch,
):
    manifest_path = _fabricated_prior_graph(tmp_path, monkeypatch)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "prior" in item.message.lower()
        and (
            "unreadable" in item.message.lower()
            or "missing" in item.message.lower()
        )
        for item in report.findings
    )


def test_fabricated_prior_graph_with_wrong_inner_bytes_is_invalid(
    tmp_path: Path,
    monkeypatch,
):
    manifest_path = _fabricated_prior_graph(
        tmp_path,
        monkeypatch,
        prior_path_mode="wrong_bytes",
    )

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "hash mismatch" in item.message.lower()
        for item in report.findings
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("registry_sha256", "1" * 64),
        ("registry_semantic_sha256", "2" * 64),
        ("field_registry_sha256", "3" * 64),
        ("split_policy_sha256", "4" * 64),
        ("split_policy_semantic_sha256", "5" * 64),
        ("manifest_sha256", "6" * 64),
        ("readiness_report_digest", "7" * 64),
        ("dataset_id", "wrong-dataset"),
        ("target_use", "wrong-target-use"),
        ("target_record_ids", ["wrong-record"]),
    ],
)
def test_prior_claim_identity_must_equal_recomputed_evidence(
    tmp_path: Path,
    monkeypatch,
    field: str,
    value,
):
    (
        _,
        claim_snapshot,
        _,
        _,
        _,
        _,
        _,
        _,
    ) = _genuine_prior_proof(tmp_path, monkeypatch)
    manifest_path = claim_snapshot.path.parent / "freeze-readiness-manifest.json"
    supplied_report = readiness.evaluate_freeze_readiness(manifest_path)
    claim_payload = read_json(claim_snapshot.path)
    claim_payload[field] = value
    claim_payload["attestation_digest"] = canonical_sha256(
        {
            key: item
            for key, item in claim_payload.items()
            if key != "attestation_digest"
        }
    )
    write_json(claim_snapshot.path, claim_payload)
    altered_snapshot = ArtifactSnapshot(
        name="prior_verified_state",
        path=claim_snapshot.path,
        payload=claim_snapshot.path.read_bytes(),
        sha256=_sha(claim_snapshot.path),
        parsed=prior_verified_state_from_dict(claim_payload),
    )

    with pytest.raises(ContractValidationError, match="differs"):
        readiness._verified_prior_state_proof(
            prior_manifest_path=manifest_path,
            claim_snapshot=altered_snapshot,
            supplied_report=supplied_report,
            repository_root=ROOT,
            visited_manifest_sha256=frozenset(),
            verification_depth=0,
        )


def test_non_ready_prior_state_cannot_issue_proof(
    tmp_path: Path,
    monkeypatch,
):
    (
        _,
        claim_snapshot,
        _,
        _,
        _,
        _,
        _,
        _,
    ) = _genuine_prior_proof(tmp_path, monkeypatch)
    manifest_path = claim_snapshot.path.parent / "freeze-readiness-manifest.json"
    mutate_artifact(
        claim_snapshot.path.parent,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(TARGET_USE),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    non_ready_report = readiness.evaluate_freeze_readiness(manifest_path)
    assert non_ready_report.readiness_decision != "ready"

    with pytest.raises(ContractValidationError, match="re-evaluation failed"):
        readiness._verified_prior_state_proof(
            prior_manifest_path=manifest_path,
            claim_snapshot=claim_snapshot,
            supplied_report=non_ready_report,
            repository_root=ROOT,
            visited_manifest_sha256=frozenset(),
            verification_depth=0,
        )


def test_prior_manifest_cycle_and_depth_are_explicit_invalid_findings(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    manifest_sha = _sha(manifest_path)

    cycle_report, _ = readiness._evaluate_internal(
        manifest_path,
        repository_root=ROOT,
        visited_manifest_sha256=frozenset({manifest_sha}),
        verification_depth=1,
    )
    depth_report, _ = readiness._evaluate_internal(
        manifest_path,
        repository_root=ROOT,
        verification_depth=readiness.MAX_PRIOR_VERIFICATION_DEPTH + 1,
    )

    assert cycle_report.readiness_decision == "invalid"
    assert cycle_report.findings[0].code == "PRIOR_STATE_CYCLE"
    assert depth_report.readiness_decision == "invalid"
    assert depth_report.findings[0].code == "PRIOR_STATE_DEPTH_EXCEEDED"


def test_invalid_split_binding_outranks_prohibited_use(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(TARGET_USE),
    )
    mutate_artifact(
        bundle,
        "split_assignments",
        lambda payload: payload.update({"dataset_id": "wrong-dataset"}),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert {item.severity for item in report.findings} >= {
        "invalid",
        "not_ready",
    }
    assert any(
        item.artifact == "split_assignments"
        and item.severity == "invalid"
        for item in report.findings
    )


def test_invalid_split_binding_outranks_missing_agreement(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"].pop("agreement_report")
    write_json(manifest_path, manifest)
    mutate_artifact(
        bundle,
        "split_assignments",
        lambda payload: payload.update({"dataset_id": "wrong-dataset"}),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert {item.severity for item in report.findings} >= {
        "invalid",
        "incomplete",
    }
    assert any(
        item.artifact == "split_assignments"
        and item.severity == "invalid"
        for item in report.findings
    )


def test_invalid_registry_binding_outranks_incomplete_evidence(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"].pop("agreement_report")
    write_json(manifest_path, manifest)
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload.update(
            {"dataset_name": "wrong-registry-dataset"}
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert {item.severity for item in report.findings} >= {
        "invalid",
        "incomplete",
    }


def test_incomplete_evidence_outranks_independent_not_ready(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"].pop("agreement_report")
    write_json(manifest_path, manifest)
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: readiness._RuntimeCodeIdentity(
            commit_sha=manifest["code_commit_sha"],
            worktree_clean=False,
            source_tree_sha256=manifest["load_bearing_source_sha256"],
        ),
    )

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "incomplete"
    assert {item.severity for item in report.findings} >= {
        "incomplete",
        "not_ready",
    }


def test_multiple_independent_malformed_artifacts_are_all_collected(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    for name in ("protocol", "agreement_report"):
        replacement = bundle / f"malformed-{name}.json"
        replacement.write_bytes(b"{not-json")
        bind_artifact(bundle, name, replacement)
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = readiness.evaluate_freeze_readiness(manifest_path)

    malformed = {
        item.artifact
        for item in report.findings
        if item.code == "ARTIFACT_SEMANTIC_INVALID"
    }
    assert report.readiness_decision == "invalid"
    assert malformed >= {"protocol", "agreement_report"}


def test_finding_order_and_readiness_digest_are_deterministic(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"].pop("agreement_report")
    write_json(manifest_path, manifest)
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(TARGET_USE),
    )
    mutate_artifact(
        bundle,
        "split_assignments",
        lambda payload: payload.update({"dataset_id": "wrong-dataset"}),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    first = readiness.evaluate_freeze_readiness(manifest_path)
    second = readiness.evaluate_freeze_readiness(manifest_path)

    assert first.findings == second.findings
    assert first.readiness_digest == second.readiness_digest
    assert first.readiness_decision == second.readiness_decision == "invalid"


def test_direct_api_and_cli_use_identical_global_reduction(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    from finflow_experiments.cli import main

    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(TARGET_USE),
    )
    mutate_artifact(
        bundle,
        "split_assignments",
        lambda payload: payload.update({"dataset_id": "wrong-dataset"}),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    direct = readiness.evaluate_freeze_readiness(manifest_path)

    exit_code = main(
        [
            "freeze-readiness",
            "--manifest",
            str(manifest_path),
            "--json",
        ]
    )
    cli_payload = json.loads(capsys.readouterr().out)

    assert exit_code != 0
    assert cli_payload["readiness_decision"] == direct.readiness_decision
    assert cli_payload["readiness_digest"] == direct.readiness_digest
    assert cli_payload["findings"] == [
        item.to_dict() for item in direct.findings
    ]


def _dynamic_repository(tmp_path: Path, expression: str) -> Path:
    repository = tmp_path / "repository"
    core = repository / "finflow_core"
    experiments = repository / "finflow_experiments"
    helpers = repository / "dynamic_helpers"
    core.mkdir(parents=True)
    experiments.mkdir()
    helpers.mkdir()
    (core / "__init__.py").write_text("", encoding="utf-8")
    (experiments / "__init__.py").write_text("", encoding="utf-8")
    (helpers / "__init__.py").write_text("", encoding="utf-8")
    (helpers / "helper.py").write_text("VALUE = 'first'\n", encoding="utf-8")
    (experiments / "entry.py").write_text(expression, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
    subprocess.run(
        ["git", "config", "user.email", "fixture@example.invalid"],
        cwd=repository,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Fixture"],
        cwd=repository,
        check=True,
    )
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        ["git", "commit", "-qm", "fixture"],
        cwd=repository,
        check=True,
    )
    return repository


def test_constructed_dynamic_local_import_fails_closed(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "suffix = 'helper'\n"
        "VALUE = importlib.import_module('dynamic_helpers.' + suffix)\n",
    )

    provenance = readiness._runtime_code_provenance(repository)

    assert provenance.provenance_errors
    assert provenance.worktree_clean is False
    assert provenance.source_tree_sha256 is None


def test_constructed_dynamic_helper_change_cannot_leave_provenance_ready(
    tmp_path: Path,
):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib as loader\n"
        "suffix = 'helper'\n"
        "VALUE = loader.import_module('dynamic_helpers.' + suffix)\n",
    )
    before = readiness._runtime_code_provenance(repository)
    (repository / "dynamic_helpers" / "helper.py").write_text(
        "VALUE = 'changed'\n",
        encoding="utf-8",
    )
    after = readiness._runtime_code_provenance(repository)

    assert before.provenance_errors
    assert after.provenance_errors
    assert before.worktree_clean is False
    assert after.worktree_clean is False


@pytest.mark.parametrize(
    "expression",
    [
        (
            "import importlib\n"
            "VALUE = importlib.import_module('dynamic_helpers.helper')\n"
        ),
        (
            "import importlib as loader\n"
            "VALUE = loader.import_module('dynamic_helpers.helper')\n"
        ),
        "VALUE = __import__('dynamic_helpers.helper')\n",
        (
            "from importlib import import_module as load\n"
            "VALUE = load('dynamic_helpers.helper')\n"
        ),
    ],
)
def test_literal_dynamic_local_import_is_in_provenance(
    tmp_path: Path,
    expression: str,
):
    repository = _dynamic_repository(tmp_path, expression)

    first = readiness._runtime_code_provenance(repository)
    repeated = readiness._runtime_code_provenance(repository)

    assert first.provenance_errors == ()
    assert first.worktree_clean is True
    assert "dynamic_helpers/helper.py" in first.source_files
    assert first.source_tree_sha256 == repeated.source_tree_sha256
    assert first.source_files == repeated.source_files


def test_dirty_literal_dynamic_helper_changes_provenance(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "VALUE = importlib.import_module('dynamic_helpers.helper')\n",
    )
    before = readiness._runtime_code_provenance(repository)
    (repository / "dynamic_helpers" / "helper.py").write_text(
        "VALUE = 'changed'\n",
        encoding="utf-8",
    )

    after = readiness._runtime_code_provenance(repository)

    assert before.source_tree_sha256 != after.source_tree_sha256
    assert after.worktree_clean is False


def test_nested_dynamic_local_helper_is_transitive(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "VALUE = importlib.import_module('dynamic_helpers.first')\n",
    )
    (repository / "dynamic_helpers" / "first.py").write_text(
        "import importlib\n"
        "VALUE = importlib.import_module('dynamic_helpers.helper')\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        ["git", "commit", "-qm", "nested helper"],
        cwd=repository,
        check=True,
    )

    provenance = readiness._runtime_code_provenance(repository)

    assert provenance.provenance_errors == ()
    assert "dynamic_helpers/first.py" in provenance.source_files
    assert "dynamic_helpers/helper.py" in provenance.source_files


def test_dynamic_import_cycle_is_deterministic(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "VALUE = importlib.import_module('dynamic_helpers.helper')\n",
    )
    (repository / "dynamic_helpers" / "helper.py").write_text(
        "import importlib\n"
        "VALUE = importlib.import_module('finflow_experiments.entry')\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(
        ["git", "commit", "-qm", "dynamic cycle"],
        cwd=repository,
        check=True,
    )

    first = readiness._runtime_code_provenance(repository)
    second = readiness._runtime_code_provenance(repository)

    assert first.provenance_errors == ()
    assert first.source_tree_sha256 == second.source_tree_sha256
    assert len(first.source_files) == len(set(first.source_files))


def test_dynamic_import_symlink_escape_is_invalid(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "VALUE = importlib.import_module('dynamic_helpers.helper')\n",
    )
    external = tmp_path / "external.py"
    external.write_text("VALUE = 'outside'\n", encoding="utf-8")
    helper = repository / "dynamic_helpers" / "helper.py"
    helper.unlink()
    helper.symlink_to(external)

    provenance = readiness._runtime_code_provenance(repository)

    assert provenance.provenance_errors
    assert any(
        "symlink" in message or "escape" in message
        for message in provenance.provenance_errors
    )
    assert provenance.worktree_clean is False


def test_literal_external_dynamic_package_is_excluded_cleanly(
    tmp_path: Path,
):
    repository = _dynamic_repository(
        tmp_path,
        "import importlib\n"
        "VALUE = importlib.import_module('external_package.helper')\n",
    )

    provenance = readiness._runtime_code_provenance(repository)

    assert provenance.provenance_errors == ()
    assert provenance.worktree_clean is True
    assert not any(
        path.startswith("external_package/") for path in provenance.source_files
    )


def test_unresolved_dunder_import_fails_closed(tmp_path: Path):
    repository = _dynamic_repository(
        tmp_path,
        "suffix = 'helper'\n"
        "VALUE = __import__('dynamic_helpers.' + suffix)\n",
    )

    provenance = readiness._runtime_code_provenance(repository)

    assert provenance.provenance_errors
    assert provenance.source_tree_sha256 is None


def test_unresolved_dynamic_import_blocks_direct_readiness(
    tmp_path: Path,
    monkeypatch,
):
    repository = _dynamic_repository(
        tmp_path / "source",
        "import importlib\n"
        "suffix = 'helper'\n"
        "VALUE = importlib.import_module('dynamic_helpers.' + suffix)\n",
    )
    invalid_provenance = readiness._runtime_code_provenance(repository)
    bundle_root = tmp_path / "evidence"
    bundle_root.mkdir()
    bundle = copied_ready_bundle(bundle_root)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: invalid_provenance,
    )

    report = readiness.evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        item.code == "RUNTIME_PROVENANCE_INVALID"
        for item in report.findings
    )
