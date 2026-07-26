from dataclasses import replace
from pathlib import Path

import pytest

from finflow_core.contracts import run_manifest_to_json
from finflow_experiments.dataset import load_dataset_manifest
from finflow_experiments.persistence import (
    PersistenceError,
    inspect_run,
    persist_run,
    verify_run,
)
from finflow_experiments.v0 import execute_v0


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1b"
MANIFEST_PATH = ROOT / "manifest.json"


def result(record_id="fixture-revenue-performance"):
    manifest = load_dataset_manifest(MANIFEST_PATH)
    return execute_v0(manifest, manifest.record(record_id), MANIFEST_PATH)


def test_atomic_finalization_creates_exact_immutable_run_layout(tmp_path):
    run_dir = persist_run(result(), tmp_path)

    assert {item.name for item in run_dir.iterdir()} == {
        "manifest.json",
        "report.json",
        "report.md",
        "artefacts.json",
        "checksums.sha256",
    }
    assert not any(".incomplete-" in item.name for item in run_dir.parent.iterdir())
    assert verify_run(run_dir).valid is True


def test_existing_completed_run_is_never_overwritten(tmp_path):
    run_result = result()
    run_dir = persist_run(run_result, tmp_path)
    before = (run_dir / "manifest.json").read_bytes()

    with pytest.raises(PersistenceError, match="already exists"):
        persist_run(run_result, tmp_path)

    assert (run_dir / "manifest.json").read_bytes() == before


def test_checksums_cover_every_data_artefact_and_are_deterministic(tmp_path):
    run_result = result()
    run_dir = persist_run(run_result, tmp_path)
    lines = (run_dir / "checksums.sha256").read_text(encoding="utf-8").splitlines()

    assert [line.split("  ")[1] for line in lines] == [
        "artefacts.json",
        "manifest.json",
        "report.json",
        "report.md",
    ]
    assert (run_dir / "manifest.json").read_text() == run_manifest_to_json(
        run_result.manifest
    )


def test_checksum_tampering_is_detected(tmp_path):
    run_dir = persist_run(result(), tmp_path)
    (run_dir / "report.md").write_text("tampered", encoding="utf-8")

    summary = verify_run(run_dir)

    assert summary.valid is False
    assert any("report.md" in mismatch for mismatch in summary.mismatches)


def test_inspection_returns_grounded_summary(tmp_path):
    run_dir = persist_run(result("fixture-invoice-payables"), tmp_path)
    summary = inspect_run(run_dir)

    assert summary["status"] == "succeeded"
    assert summary["checksum_valid"] is True
    assert summary["facts"] > 0
    assert summary["evidence_spans"] > 0


def test_failed_runs_are_safely_finalized(tmp_path):
    manifest = load_dataset_manifest(MANIFEST_PATH)
    bad_record = replace(
        manifest.records[0],
        expected_sha256="f" * 64,
    )
    failed = execute_v0(manifest, bad_record, MANIFEST_PATH)
    run_dir = persist_run(failed, tmp_path)

    assert inspect_run(run_dir)["status"] == "failed"
    assert inspect_run(run_dir)["failures"][0]["error_code"] == "VALID_HASH_MISMATCH"
    assert verify_run(run_dir).valid


def test_unsafe_run_identity_is_rejected_before_writing(tmp_path):
    run_result = result()
    unsafe = replace(
        run_result,
        manifest=replace(run_result.manifest, run_id="../escape"),
    )

    with pytest.raises(PersistenceError) as captured:
        persist_run(unsafe, tmp_path)

    assert captured.value.error_code == "PERSIST_PATH"
    assert not list(tmp_path.iterdir())


def test_potential_credentials_are_rejected(tmp_path):
    run_result = result()
    unsafe = replace(run_result, report={"api_key": "synthetic-secret"})

    with pytest.raises(PersistenceError) as captured:
        persist_run(unsafe, tmp_path)

    assert captured.value.error_code == "PERSIST_SECRET"
