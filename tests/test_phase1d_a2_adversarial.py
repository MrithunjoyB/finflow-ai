import hashlib
import json
import copy
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import finflow_experiments.freeze_readiness as readiness
from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    governance_registry_from_dict,
    load_governance_registry,
    load_split_policy,
    split_policy_from_dict,
)
from finflow_experiments.dataset_card import render_dataset_card
from finflow_experiments.evidence_contracts import (
    canonical_sha256,
    licence_policy_from_dict,
    prior_verified_state_from_dict,
    processing_rights_from_dict,
    split_field_registry_from_dict,
    split_policy_semantic_sha256,
)
from finflow_experiments.freeze_context import (
    VerifiedFreezeContext,
    _create_verified_freeze_context,
)
from finflow_experiments.freeze_readiness import (
    build_verified_freeze_context,
    evaluate_freeze_readiness,
)
from finflow_experiments.splits import assignment_set_digest, plan_split

from phase1d_a1_helpers import (
    READY,
    assume_manifest_code_provenance,
    bind_artifact,
    adjudicated_annotation_payload,
    copied_ready_bundle,
    mutate_artifact,
    read_json,
    refresh_agreement_report,
    refresh_annotation_sidecars,
    write_json,
)


ROOT = Path(__file__).resolve().parents[1]
GOVERNANCE = ROOT / "research" / "dataset-governance"


def _ready_context(tmp_path: Path, monkeypatch) -> VerifiedFreezeContext:
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    return build_verified_freeze_context(manifest_path)


def _refresh_agreement_identity(bundle: Path) -> None:
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    path = Path(manifest["artifacts"]["agreement_report"]["path"])
    payload = read_json(path)
    stable = {
        key: value
        for key, value in payload.items()
        if key not in ("report_id", "report_digest")
    }
    payload["report_digest"] = canonical_sha256(stable)
    payload["report_id"] = "agreement-" + payload["report_digest"][:16]
    write_json(path, payload)
    bind_artifact(bundle, "agreement_report", path)


def _replace_with_invalid_json(bundle: Path, artifact_name: str) -> None:
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    original = Path(manifest["artifacts"][artifact_name]["path"])
    replacement = bundle / f"invalid-{artifact_name}.json"
    replacement.write_bytes(b"{not-json")
    bind_artifact(bundle, artifact_name, replacement)


def test_simple_namespace_cannot_impersonate_verified_context(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)
    forged = SimpleNamespace(**vars(context))

    with pytest.raises(ContractValidationError, match="verified|attest|context"):
        render_dataset_card(mode="frozen", verified_context=forged)


def test_direct_verified_context_construction_is_rejected(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)

    with pytest.raises((ContractValidationError, TypeError)):
        VerifiedFreezeContext(**vars(context))


def test_internal_sealer_rejects_manufactured_evaluation_state(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)

    with pytest.raises(ContractValidationError, match="evaluation proof"):
        _create_verified_freeze_context(
            evaluation_state=SimpleNamespace(),
            readiness_report=context.readiness_report,
        )


def test_copied_verified_context_lacks_factory_attestation(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)

    with pytest.raises(ContractValidationError, match="attest|verified"):
        render_dataset_card(
            mode="frozen",
            verified_context=copy.copy(context),
        )


def test_verified_context_nested_state_is_immutable(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)
    protocol = context.artifact("protocol").parsed

    with pytest.raises(TypeError):
        protocol["research_question"] = "forged after verification"


def test_in_memory_target_mutation_breaks_context_attestation(
    tmp_path: Path,
    monkeypatch,
):
    context = _ready_context(tmp_path, monkeypatch)
    object.__setattr__(context, "target_use", "forged-target-use")

    with pytest.raises(ContractValidationError, match="attestation"):
        render_dataset_card(mode="frozen", verified_context=context)


@pytest.mark.parametrize(
    ("field", "removed"),
    [
        ("grouping_fields", "underlying_record_id"),
        ("balancing_fields", "stratum"),
    ],
)
def test_split_policy_same_version_cannot_drop_mandatory_semantics(
    field: str,
    removed: str,
):
    payload = read_json(READY / "split-policy.json")
    payload[field].remove(removed)

    with pytest.raises(ContractValidationError, match="semantic|mandatory|profile"):
        split_policy_from_dict(payload)


def test_unresolved_underlying_identity_cannot_enter_protected_split():
    registry = load_governance_registry(READY / "registry.json")
    policy = load_split_policy(READY / "split-policy.json")
    record = replace(
        registry.records[0],
        underlying_record_id=None,
        unresolved_grouping_fields=(),
    )
    weakened = replace(registry, records=(record,))

    with pytest.raises(ContractValidationError, match="underlying_record_id"):
        plan_split(weakened, policy)


def test_same_version_protocol_meaning_change_is_invalid_even_after_rehash(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    protocol_path = mutate_artifact(
        bundle,
        "protocol",
        lambda payload: payload.update(
            {"research_question": "A different research question?"}
        ),
    )
    protocol_sha = hashlib.sha256(protocol_path.read_bytes()).hexdigest()
    mutate_artifact(
        bundle,
        "preregistration",
        lambda payload: payload.update({"protocol_sha256": protocol_sha}),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "protocol" in reason.lower() and "semantic" in reason.lower()
        for reason in report.blocking_reasons
    )


def test_preregistration_meaning_must_match_bound_protocol(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "preregistration",
        lambda payload: payload["primary_outcomes"].append(
            "a post-hoc primary outcome"
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "preregistration" in reason.lower()
        and ("protocol" in reason.lower() or "outcome" in reason.lower())
        for reason in report.blocking_reasons
    )


def test_agreement_cannot_predate_annotation_inputs(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "agreement_report",
        lambda payload: payload.update(
            {"generated_at": "2026-07-26T04:59:59.999999+00:00"}
        ),
    )
    _refresh_agreement_identity(bundle)
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any("agreement" in item.lower() for item in report.blocking_reasons)


@pytest.mark.parametrize("case", ["adjudication", "gold"])
def test_adjudication_and_gold_cannot_predate_required_inputs(
    tmp_path: Path,
    monkeypatch,
    case: str,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    annotation_path = Path(
        manifest["artifacts"]["annotation_bundle"]["path"]
    )
    if case == "adjudication":
        payload = adjudicated_annotation_payload(
            "2026-07-26T04:59:59.999999+00:00"
        )
    else:
        payload = read_json(annotation_path)
        payload["gold_annotations"][0]["finalisation_timestamp"] = (
            "2026-07-26T04:59:59.999999+00:00"
        )
    write_json(annotation_path, payload)
    bind_artifact(bundle, "annotation_bundle", annotation_path)
    refresh_annotation_sidecars(bundle)
    refresh_agreement_report(bundle)
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(case in item.lower() for item in report.blocking_reasons)


def test_leakage_audit_cannot_predate_split_generation(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "leakage_audit",
        lambda payload: payload.update(
            {"timestamp": "2026-07-26T06:59:59.999999+00:00"}
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "leakage" in item.lower() and "split" in item.lower()
        for item in report.blocking_reasons
    )


def test_amendment_cannot_follow_dependent_rights_evidence(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "governance_amendment",
        lambda payload: payload.update(
            {"recorded_at": "2026-07-26T06:15:00.000001+00:00"}
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "amendment" in item.lower() and "dependent" in item.lower()
        for item in report.blocking_reasons
    )


def test_split_generation_cannot_predate_record_inputs(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "split_assignments",
        lambda payload: payload.update(
            {"generated_at": "2026-07-26T05:59:59.999999+00:00"}
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "split generation" in item.lower()
        for item in report.blocking_reasons
    )


@pytest.mark.parametrize(
    "agreement_instant",
    [
        "2026-07-26T06:00:00+00:00",
        "2026-07-26T11:30:00+05:30",
    ],
)
def test_causal_equality_and_offset_equivalence_are_allowed(
    agreement_instant: str,
):
    bundle = readiness.annotation_bundle_from_dict(
        read_json(READY / "annotation-bundle.json")
    )
    agreement = readiness.agreement_report_from_dict(
        read_json(READY / "agreement-report.json")
    )
    agreement = replace(
        agreement,
        generated_at=datetime.fromisoformat(agreement_instant),
    )

    readiness._validate_annotation_temporal(
        bundle,
        agreement,
        datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
    )


def test_independent_rights_and_agreement_have_no_artificial_ordering():
    bundle = readiness.annotation_bundle_from_dict(
        read_json(READY / "annotation-bundle.json")
    )
    agreement = readiness.agreement_report_from_dict(
        read_json(READY / "agreement-report.json")
    )
    rights = processing_rights_from_dict(
        read_json(READY / "processing-rights.json")
    )

    assert rights.recorded_at < agreement.generated_at
    readiness._validate_annotation_temporal(
        bundle,
        replace(
            agreement,
            generated_at=agreement.generated_at + timedelta(microseconds=1),
        ),
        datetime(2026, 7, 26, 12, tzinfo=timezone.utc),
    )


def test_invalid_present_evidence_outranks_not_ready(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(
            "governance_freeze_simulation"
        ),
    )
    _replace_with_invalid_json(bundle, "protocol")
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any("invalid" in item.lower() or "json" in item.lower()
               for item in report.blocking_reasons)
    assert any("prohibit" in item.lower() for item in report.blocking_reasons)


def test_cross_artifact_invalidity_outranks_not_ready(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["prohibited_uses"].append(
            "governance_freeze_simulation"
        ),
    )
    mutate_artifact(
        bundle,
        "preregistration",
        lambda payload: payload["primary_outcomes"].append(
            "a structurally valid but post-hoc outcome"
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "preregistration" in item.lower()
        for item in report.blocking_reasons
    )
    assert any("prohibit" in item.lower() for item in report.blocking_reasons)


def test_invalid_present_evidence_outranks_missing_evidence(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"].pop("agreement_report")
    write_json(manifest_path, manifest)
    _replace_with_invalid_json(bundle, "protocol")
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any("protocol" in item.lower() for item in report.blocking_reasons)
    assert any("agreement" in item.lower() for item in report.blocking_reasons)


def test_missing_evidence_outranks_not_ready_but_preserves_both(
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
        lambda payload: payload["prohibited_uses"].append(
            "governance_freeze_simulation"
        ),
    )
    assume_manifest_code_provenance(monkeypatch, manifest_path)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "incomplete"
    assert any("agreement" in item.lower() for item in report.blocking_reasons)
    assert any("prohibit" in item.lower() for item in report.blocking_reasons)


def test_self_generated_prior_plan_without_verified_state_is_rejected():
    registry = load_governance_registry(READY / "registry.json")
    policy = load_split_policy(READY / "split-policy.json")
    current, _ = plan_split(registry, policy)
    fabricated_prior = (
        replace(
            current[0],
            assigned_split="fabricated_prior_protected",
            policy_version="2.0.0",
            assignment_digest="a" * 64,
            protected_holdout=True,
        ),
    )
    replacement = replace(
        policy,
        policy_version="3.0.1",
        amendment_id="fixture-protected-replacement",
        amendment_reason="exercise prior verified-state requirement",
        amendment_reviewer_id="fixture-reviewer",
        amendment_timestamp=datetime(2026, 7, 26, 8, tzinfo=timezone.utc),
        previous_assignment_sha256=assignment_set_digest(fabricated_prior),
        previous_policy_version="2.0.0",
        previous_policy_sha256="b" * 64,
        previous_policy_semantic_sha256="c" * 64,
        prior_verified_state_sha256="d" * 64,
        changed_assignment_record_ids=("phase1d-a-ready-001",),
    )

    with pytest.raises(ContractValidationError, match="verified.state|attestation"):
        plan_split(
            registry,
            replacement,
            previous_assignments=fabricated_prior,
        )


def test_typed_prior_state_allows_authenticated_protected_reassignment():
    registry_path = READY / "registry.json"
    policy_path = READY / "split-policy.json"
    field_registry_path = GOVERNANCE / "split-field-registry.json"
    registry = load_governance_registry(registry_path)
    policy = load_split_policy(policy_path)
    field_registry = split_field_registry_from_dict(
        read_json(field_registry_path)
    )
    previous, _ = plan_split(registry, policy)
    prior_policy_sha256 = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    prior_semantic_sha256 = split_policy_semantic_sha256(
        policy,
        field_registry,
        target_mode="synthetic_simulation",
    )
    state_payload = {
        "attestation_version": "1.0.0",
        "dataset_id": registry.dataset_name,
        "dataset_version": registry.dataset_version,
        "target_use": "governance_freeze_simulation",
        "target_record_ids": [item.record_id for item in previous],
        "registry_sha256": hashlib.sha256(
            registry_path.read_bytes()
        ).hexdigest(),
        "registry_semantic_sha256": canonical_sha256(registry),
        "split_policy_version": policy.policy_version,
        "split_policy_sha256": prior_policy_sha256,
        "split_policy_semantic_sha256": prior_semantic_sha256,
        "field_registry_version": field_registry.registry_version,
        "field_registry_sha256": hashlib.sha256(
            field_registry_path.read_bytes()
        ).hexdigest(),
        "assignment_set_sha256": assignment_set_digest(previous),
        "manifest_sha256": "e" * 64,
        "readiness_report_digest": "f" * 64,
        "readiness_decision": "ready",
        "runtime_commit_sha": "1" * 40,
        "runtime_source_sha256": "2" * 64,
        "evaluated_at": "2026-07-26T07:30:00+00:00",
    }
    state_payload["attestation_digest"] = canonical_sha256(state_payload)
    prior_state = prior_verified_state_from_dict(state_payload)
    prior_state_bytes = json.dumps(
        state_payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    prior_state_sha256 = hashlib.sha256(prior_state_bytes).hexdigest()
    replacement = replace(
        policy,
        policy_version="3.0.2",
        split_allocations=(
            replace(
                policy.split_allocations[0],
                split_label="fixture_replacement",
            ),
        ),
        amendment_id="fixture-protected-replacement",
        amendment_reason="exercise authenticated protected replacement",
        amendment_reviewer_id="fixture-reviewer",
        amendment_timestamp=datetime(2026, 7, 26, 8, tzinfo=timezone.utc),
        previous_assignment_sha256=assignment_set_digest(previous),
        previous_policy_version=policy.policy_version,
        previous_policy_sha256=prior_policy_sha256,
        previous_policy_semantic_sha256=prior_semantic_sha256,
        prior_verified_state_sha256=prior_state_sha256,
        changed_assignment_record_ids=("phase1d-a-ready-001",),
    )

    current, _ = plan_split(
        registry,
        replacement,
        previous_assignments=previous,
        prior_verified_state=prior_state,
        prior_verified_state_artifact_sha256=prior_state_sha256,
        target_use="governance_freeze_simulation",
    )

    assert current[0].assigned_split == "fixture_replacement"
    assert current[0].previous_assignment_digest == previous[0].assignment_digest
    assert current[0].amendment_id == "fixture-protected-replacement"


def test_provider_backed_benchmark_requires_provider_processing_permission():
    registry = load_governance_registry(READY / "registry.json")
    licence = licence_policy_from_dict(
        read_json(GOVERNANCE / "licence-policy.json")
    )

    with pytest.raises(ContractValidationError, match="provider"):
        readiness._validate_permissions(
            registry.records,
            "pilot_benchmark_evaluation",
            licence,
        )


def test_local_only_execution_accepts_valid_local_rights():
    registry = load_governance_registry(READY / "registry.json")
    licence = licence_policy_from_dict(
        read_json(GOVERNANCE / "licence-policy.json")
    )
    rights = processing_rights_from_dict(
        read_json(READY / "processing-rights.json")
    )

    readiness._validate_permissions(
        registry.records,
        "governance_freeze_simulation",
        licence,
        execution_mode="local_only",
        rights=rights,
    )


def test_provider_backed_execution_accepts_explicit_synthetic_permissions():
    registry = load_governance_registry(READY / "registry.json")
    record = replace(
        registry.records[0],
        privacy_review=replace(
            registry.records[0].privacy_review,
            provider_processing_permission=True,
            human_review_completed=True,
        ),
    )
    licence = licence_policy_from_dict(
        read_json(GOVERNANCE / "licence-policy.json")
    )
    rights_payload = read_json(READY / "processing-rights.json")
    rights_payload["target_use"] = "pilot_benchmark_evaluation"
    rights_payload["execution_mode"] = "provider_backed"
    rights_payload["records"][0][
        "external_provider_processing_permission"
    ] = True
    rights_payload["records"][0]["allowed_research_uses"] = [
        "pilot_benchmark_evaluation"
    ]
    rights_payload["records"][0]["prohibited_uses"].remove(
        "pilot_benchmark_evaluation"
    )
    stable = {
        key: value
        for key, value in rights_payload.items()
        if key != "rights_semantics_sha256"
    }
    rights_payload["rights_semantics_sha256"] = canonical_sha256(stable)
    rights = processing_rights_from_dict(rights_payload)

    readiness._validate_permissions(
        (record,),
        "pilot_benchmark_evaluation",
        licence,
        execution_mode="provider_backed",
        rights=rights,
    )


def test_source_purpose_restriction_mismatch_blocks_permission():
    registry = load_governance_registry(READY / "registry.json")
    licence = licence_policy_from_dict(
        read_json(GOVERNANCE / "licence-policy.json")
    )
    rights_payload = read_json(READY / "processing-rights.json")
    rights_payload["records"][0]["allowed_research_uses"] = []
    stable = {
        key: value
        for key, value in rights_payload.items()
        if key != "rights_semantics_sha256"
    }
    rights_payload["rights_semantics_sha256"] = canonical_sha256(stable)
    rights = processing_rights_from_dict(rights_payload)

    with pytest.raises(ContractValidationError, match="source purpose"):
        readiness._validate_permissions(
            registry.records,
            "governance_freeze_simulation",
            licence,
            execution_mode="local_only",
            rights=rights,
        )


def test_schema3_required_field_is_not_filled_by_compatibility_default():
    payload = read_json(READY / "registry.json")
    payload["records"][0].pop("unresolved_grouping_fields")

    with pytest.raises(ContractValidationError, match="missing fields"):
        governance_registry_from_dict(payload)


def test_transitive_local_helper_cannot_escape_runtime_provenance(
    tmp_path: Path,
):
    repository = tmp_path / "repository"
    core = repository / "finflow_core"
    experiments = repository / "finflow_experiments"
    helpers = repository / "local_helpers"
    core.mkdir(parents=True)
    experiments.mkdir()
    helpers.mkdir()
    (core / "__init__.py").write_text("", encoding="utf-8")
    (experiments / "__init__.py").write_text("", encoding="utf-8")
    (helpers / "__init__.py").write_text("", encoding="utf-8")
    (helpers / "evidence_helper.py").write_text(
        "VALUE = 'first'\n",
        encoding="utf-8",
    )
    (experiments / "readiness_entry.py").write_text(
        "from local_helpers.evidence_helper import VALUE\n",
        encoding="utf-8",
    )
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

    before = readiness._runtime_code_provenance(repository)
    repeated = readiness._runtime_code_provenance(repository)
    assert before.worktree_clean is True
    assert before.source_tree_sha256 == repeated.source_tree_sha256
    assert "local_helpers/evidence_helper.py" in before.source_files
    (helpers / "evidence_helper.py").write_text(
        "VALUE = 'changed'\n",
        encoding="utf-8",
    )
    after = readiness._runtime_code_provenance(repository)

    assert (
        before.source_tree_sha256 != after.source_tree_sha256
        or not after.worktree_clean
    )
