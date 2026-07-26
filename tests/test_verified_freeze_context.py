import hashlib
import shutil
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_experiments.dataset_card import render_dataset_card
from finflow_experiments.freeze_readiness import (
    build_verified_freeze_context,
    evaluate_freeze_readiness,
)

from phase1d_a1_helpers import (
    bind_artifact,
    assume_manifest_code_provenance,
    copied_ready_bundle,
    read_json,
    write_json,
)


def test_context_reads_each_artifact_once_and_hashes_the_parsed_bytes(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    manifest = read_json(manifest_path)
    artifact_paths = {
        Path(item["path"]).resolve() for item in manifest["artifacts"].values()
    }
    counts = {path: 0 for path in artifact_paths}
    original = Path.read_bytes

    def counted(path):
        resolved = path.resolve()
        if resolved in counts:
            counts[resolved] += 1
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", counted)
    context = build_verified_freeze_context(manifest_path)

    assert set(counts.values()) == {1}
    for name, snapshot in context.artifacts.items():
        assert hashlib.sha256(snapshot.payload).hexdigest() == snapshot.sha256
        assert snapshot.parsed is not None, name
    with pytest.raises(TypeError):
        context.readiness_report.evaluated_artifact_hashes[
            "governance_registry"
        ] = "0" * 64


def test_context_snapshot_prevents_card_toctou_and_new_context_rejects_mutation(
    tmp_path: Path,
    monkeypatch,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    context = build_verified_freeze_context(manifest_path)
    before = render_dataset_card(mode="frozen", verified_context=context)

    registry_path = context.artifact("governance_registry").path
    registry = read_json(registry_path)
    registry["limitations"].append("mutation after verification")
    write_json(registry_path, registry)

    after = render_dataset_card(mode="frozen", verified_context=context)
    assert after == before
    with pytest.raises(ContractValidationError, match="hash mismatch"):
        build_verified_freeze_context(manifest_path)


def test_target_use_and_record_ids_change_readiness_digest(
    tmp_path: Path,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    baseline = evaluate_freeze_readiness(manifest_path)
    manifest = read_json(manifest_path)
    manifest["target_use"] = "different-use"
    write_json(manifest_path, manifest)
    changed_use = evaluate_freeze_readiness(manifest_path)
    manifest["target_use"] = "governance_freeze_simulation"
    manifest["target_record_ids"] = ["different-record"]
    write_json(manifest_path, manifest)
    changed_records = evaluate_freeze_readiness(manifest_path)

    assert len(
        {
            baseline.readiness_digest,
            changed_use.readiness_digest,
            changed_records.readiness_digest,
        }
    ) == 3


@pytest.mark.parametrize(
    ("artifact_name", "field_name"),
    [
        ("split_assignments", "dataset_version"),
        ("lifecycle_policy", "status"),
        ("agreement_report", "status"),
    ],
)
def test_new_context_rejects_stale_card_support(
    tmp_path: Path,
    monkeypatch,
    artifact_name: str,
    field_name: str,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    source = Path(manifest["artifacts"][artifact_name]["path"])
    local_artifact = bundle / f"stale-{artifact_name}.json"
    shutil.copyfile(source, local_artifact)
    bind_artifact(bundle, artifact_name, local_artifact)
    assume_manifest_code_provenance(monkeypatch, manifest_path)
    context = build_verified_freeze_context(manifest_path)
    snapshot = context.artifact(artifact_name)
    payload = read_json(snapshot.path)
    payload[field_name] = "changed-after-verification"
    write_json(snapshot.path, payload)

    with pytest.raises(ContractValidationError, match="hash mismatch"):
        build_verified_freeze_context(manifest_path)
