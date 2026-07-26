from pathlib import Path

import pytest

from finflow_experiments.freeze_readiness import evaluate_freeze_readiness

from phase1d_a1_helpers import copied_ready_bundle, mutate_artifact


@pytest.mark.parametrize(
    "mutation",
    [
        lambda payload: payload.update({"passed": False}),
        lambda payload: payload.update(
            {"qualification_status": "qualified"}
        ),
        lambda payload: payload.update({"coverage_ratio": "0"}),
        lambda payload: payload.update(
            {"near_duplicate_threshold": "1"}
        ),
        lambda payload: payload["dimensions"][0].update({"executed": False}),
        lambda payload: payload["dimensions"][0].update(
            {"finding_count": 1, "status": "fail"}
        ),
        lambda payload: payload["warnings"].append("forged nested warning"),
    ],
)
def test_stored_leakage_material_must_match_recomputation(
    tmp_path: Path,
    mutation,
):
    bundle = copied_ready_bundle(tmp_path)
    mutate_artifact(bundle, "leakage_audit", mutation)

    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "invalid"
    assert any(
        (
            "leakage" in reason.lower()
            and (
                "recomput" in reason.lower()
                or "parameters" in reason.lower()
            )
        )
        or "unqualified leakage" in reason.lower()
        or "coverage_ratio" in reason.lower()
        for reason in report.blocking_reasons
    )
