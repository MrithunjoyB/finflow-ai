from pathlib import Path

import finflow_experiments.freeze_readiness as readiness

from phase1d_a1_helpers import (
    READY,
    assume_manifest_code_provenance,
    read_json,
)


MANIFEST = READY / "freeze-readiness-manifest.json"


def test_dirty_load_bearing_code_cannot_produce_ready(monkeypatch):
    manifest = read_json(MANIFEST)
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: readiness._RuntimeCodeIdentity(
            commit_sha=manifest["code_commit_sha"],
            worktree_clean=False,
            source_tree_sha256=manifest["load_bearing_source_sha256"],
        ),
    )
    report = readiness.evaluate_freeze_readiness(MANIFEST)

    assert report.readiness_decision == "not_ready"
    assert any(
        "uncommitted" in reason for reason in report.blocking_reasons
    )


def test_recorded_clean_code_state_can_produce_ready(monkeypatch):
    assume_manifest_code_provenance(monkeypatch, MANIFEST)
    report = readiness.evaluate_freeze_readiness(MANIFEST)

    assert report.readiness_decision == "ready"
    assert report.code_worktree_clean is True


def test_runtime_code_state_changes_readiness_digest(monkeypatch):
    manifest = read_json(MANIFEST)
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: readiness._RuntimeCodeIdentity(
            commit_sha=manifest["code_commit_sha"],
            worktree_clean=True,
            source_tree_sha256=manifest["load_bearing_source_sha256"],
        ),
    )
    first = readiness.evaluate_freeze_readiness(MANIFEST)
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: readiness._RuntimeCodeIdentity(
            commit_sha="f" * 40,
            worktree_clean=False,
            source_tree_sha256="e" * 64,
        ),
    )
    second = readiness.evaluate_freeze_readiness(MANIFEST)

    assert first.readiness_digest != second.readiness_digest
    assert second.readiness_decision != "ready"
