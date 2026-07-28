import hashlib
import json
from copy import deepcopy
from pathlib import Path

from finflow_experiments.freeze_readiness import (
    evaluate_freeze_readiness,
)
from phase1d_a1_helpers import assume_manifest_code_provenance


READY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1d_a"
    / "valid_bundle"
)
MANIFEST = READY / "freeze-readiness-manifest.json"


def _absolute_manifest():
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for artifact in payload["artifacts"].values():
        artifact["path"] = str((READY / artifact["path"]).resolve())
    return payload


def test_complete_synthetic_artifact_graph_is_ready_and_deterministic(monkeypatch):
    assume_manifest_code_provenance(monkeypatch, MANIFEST)
    first = evaluate_freeze_readiness(MANIFEST)
    second = evaluate_freeze_readiness(MANIFEST)

    assert first.readiness_decision == "ready"
    assert not first.blocking_reasons
    assert first.readiness_digest == second.readiness_digest
    assert first.report_id == second.report_id
    assert first.coverage["verified_artifact_count"] == 19


def test_missing_artifact_returns_incomplete(tmp_path, monkeypatch):
    payload = _absolute_manifest()
    payload["artifacts"].pop("agreement_report")
    manifest = tmp_path / "missing.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    assume_manifest_code_provenance(monkeypatch, manifest)

    report = evaluate_freeze_readiness(manifest)

    assert report.readiness_decision == "incomplete"
    assert "artifact_completeness" in report.failed_checks


def test_hash_mismatch_returns_invalid(tmp_path):
    payload = _absolute_manifest()
    payload["artifacts"]["split_assignments"]["sha256"] = "0" * 64
    manifest = tmp_path / "bad-hash.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    report = evaluate_freeze_readiness(manifest)

    assert report.readiness_decision == "invalid"
    assert "artifact_hash_integrity" in report.failed_checks


def test_failed_global_invariant_returns_not_ready(tmp_path):
    payload = _absolute_manifest()
    registry = json.loads((READY / "registry.json").read_text(encoding="utf-8"))
    registry["records"][0]["workflow_state"] = "eligible"
    registry["records"][0]["workflow_history"] = [
        "candidate",
        "privacy_reviewed",
        "eligible",
    ]
    registry["records"][0]["workflow_transition_records"] = registry["records"][0][
        "workflow_transition_records"
    ][:2]
    registry["records"][0]["annotation_status"] = "unassigned"
    altered = tmp_path / "registry.json"
    altered.write_text(
        json.dumps(registry, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    payload["artifacts"]["governance_registry"] = {
        "path": str(altered),
        "sha256": hashlib.sha256(altered.read_bytes()).hexdigest(),
    }
    manifest = tmp_path / "not-ready.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    report = evaluate_freeze_readiness(manifest)

    assert report.readiness_decision == "invalid"
    assert any("complete the workflow" in item for item in report.blocking_reasons)


def test_validation_does_not_mutate_any_input():
    before = {
        path: path.read_bytes()
        for path in READY.iterdir()
        if path.is_file()
    }
    evaluate_freeze_readiness(MANIFEST)
    after = {path: path.read_bytes() for path in before}

    assert before == after
