import json
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_experiments.evidence_contracts import (
    agreement_report_from_dict,
    canonical_sha256,
)
from finflow_experiments.freeze_readiness import evaluate_freeze_readiness

from phase1d_a1_helpers import READY, copied_ready_bundle, mutate_artifact


def test_typed_agreement_report_loads_complete_fixture():
    payload = json.loads(
        (READY / "agreement-report.json").read_text(encoding="utf-8")
    )
    report = agreement_report_from_dict(payload)

    assert report.target_record_ids == ("phase1d-a-ready-001",)
    assert report.metrics
    assert report.synthetic_simulation is True


def test_minimal_or_unknown_agreement_report_is_rejected():
    with pytest.raises(ContractValidationError, match="missing fields"):
        agreement_report_from_dict(
            {
                "schema_version": "2.0.0",
                "bundle_id": "minimal",
                "target_record_ids": ["record"],
            }
        )

    payload = json.loads(
        (READY / "agreement-report.json").read_text(encoding="utf-8")
    )
    payload["decorative_summary"] = "passed"
    with pytest.raises(ContractValidationError, match="unknown fields"):
        agreement_report_from_dict(payload)


def test_agreement_report_warnings_must_match_recomputation(tmp_path: Path):
    bundle = copied_ready_bundle(tmp_path)

    def forge_warning(payload):
        payload["warnings"].append("forged clean interpretation")
        stable = {
            key: value
            for key, value in payload.items()
            if key not in ("report_id", "report_digest")
        }
        payload["report_digest"] = canonical_sha256(stable)
        payload["report_id"] = (
            "agreement-" + payload["report_digest"][:16]
        )

    mutate_artifact(bundle, "agreement_report", forge_warning)
    report = evaluate_freeze_readiness(
        bundle / "freeze-readiness-manifest.json"
    )

    assert report.readiness_decision == "invalid"
    assert any(
        "agreement report warnings" in reason.lower()
        for reason in report.blocking_reasons
    )
