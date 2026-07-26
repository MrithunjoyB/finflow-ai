from pathlib import Path

from finflow_experiments.freeze_readiness import evaluate_freeze_readiness

from phase1d_a1_helpers import (
    bind_artifact,
    adjudicated_annotation_payload,
    copied_ready_bundle,
    mutate_artifact,
    read_json,
    refresh_agreement_report,
    refresh_annotation_sidecars,
    refresh_lifecycle_lineage,
    write_json,
)


def test_future_privacy_evidence_cannot_support_readiness(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    mutate_artifact(
        bundle,
        "governance_registry",
        lambda payload: payload["records"][0]["privacy_review"].update(
            {"reviewed_at": "2026-07-27T00:00:00+00:00"}
        ),
    )
    refresh_lifecycle_lineage(bundle)

    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "not_ready"
    assert any("future" in reason.lower() for reason in report.blocking_reasons)


def test_future_annotation_assignment_cannot_support_readiness(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)

    def future_assignment(payload):
        payload["assignments"][0]["assigned_at"] = (
            "2026-07-27T00:00:00+00:00"
        )
        payload["assignments"][0]["completed_at"] = (
            "2026-07-27T01:00:00+00:00"
        )

    mutate_artifact(bundle, "annotation_bundle", future_assignment)
    refresh_annotation_sidecars(bundle)
    refresh_agreement_report(bundle)
    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "not_ready"
    assert any("future" in reason.lower() for reason in report.blocking_reasons)


def test_future_adjudication_cannot_support_readiness(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    annotation_path = Path(
        manifest["artifacts"]["annotation_bundle"]["path"]
    )
    payload = adjudicated_annotation_payload(
        "2026-07-27T00:00:00+00:00"
    )
    write_json(annotation_path, payload)
    bind_artifact(bundle, "annotation_bundle", annotation_path)
    refresh_annotation_sidecars(bundle)
    refresh_agreement_report(bundle)
    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "not_ready"
    assert any(
        "adjudication" in reason.lower() and "future" in reason.lower()
        for reason in report.blocking_reasons
    )


def test_future_amendment_cannot_support_readiness(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)
    mutate_artifact(
        bundle,
        "governance_amendment",
        lambda payload: payload.update(
            {"recorded_at": "2026-07-27T00:00:00+00:00"}
        ),
    )

    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "not_ready"
    assert any(
        "amendment" in reason.lower() and "future" in reason.lower()
        for reason in report.blocking_reasons
    )
