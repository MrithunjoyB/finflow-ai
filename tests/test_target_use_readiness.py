from pathlib import Path

import pytest

from finflow_experiments.freeze_readiness import evaluate_freeze_readiness

from phase1d_a1_helpers import copied_ready_bundle, read_json, write_json


def test_registry_prohibited_target_use_cannot_be_ready(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["target_use"] = "pilot_benchmark_evaluation"
    write_json(manifest_path, manifest)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any("prohibit" in reason.lower() for reason in report.blocking_reasons)
    assert any(
        "processing rights" in reason.lower()
        for reason in report.blocking_reasons
    )


def test_target_use_missing_from_intended_uses_cannot_be_ready(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["target_use"] = "unlisted_governance_use"
    write_json(manifest_path, manifest)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision == "invalid"
    assert any(
        "intended uses" in reason.lower()
        for reason in report.blocking_reasons
    )


@pytest.mark.parametrize(
    "target_ids",
    [[], ["missing-record"], ["phase1d-a-ready-001", "extra-record"]],
)
def test_exact_target_record_set_is_required(
    tmp_path: Path,
    target_ids,
):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["target_record_ids"] = target_ids
    write_json(manifest_path, manifest)

    report = evaluate_freeze_readiness(manifest_path)

    assert report.readiness_decision in ("invalid", "not_ready")
    assert any(
        "target record" in reason.lower().replace("_", " ")
        for reason in report.blocking_reasons
    )


def test_engineering_fixture_cannot_masquerade_as_benchmark_ready(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["target_mode"] = "benchmark_freeze"
    manifest["engineering_test_only"] = False
    write_json(manifest_path, manifest)
    report = evaluate_freeze_readiness(
        manifest_path
    )

    assert report.readiness_decision != "ready"
    assert any(
        "simulation" in reason.lower()
        or "prohibit" in reason.lower()
        or "benchmark" in reason.lower()
        for reason in report.blocking_reasons
    )
