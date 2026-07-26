import hashlib
import json
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import preregistration_snapshot_from_dict
from finflow_experiments.preregistration import check_preregistration


REPOSITORY = Path(__file__).resolve().parents[1]
SNAPSHOT = (
    REPOSITORY
    / "research"
    / "dataset-governance"
    / "preregistration-candidate.json"
)


def data():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_preregistration_candidate_hashes_and_protocol_identity_are_exact():
    result = check_preregistration(SNAPSHOT, REPOSITORY)
    snapshot = result["snapshot"]

    assert snapshot.protocol_sha256 == hashlib.sha256(
        (REPOSITORY / "research" / "protocol.json").read_bytes()
    ).hexdigest()
    assert snapshot.protocol_version == "0.1.0"
    assert result["protocol_status"] == "draft_pre_registration"
    assert len(result["checked_references"]) == 6


def test_exact_hypotheses_variants_pilot_and_candidate_status():
    snapshot = preregistration_snapshot_from_dict(data())

    assert snapshot.hypotheses == tuple(f"H{number}" for number in range(7))
    assert snapshot.primary_variants[0] == "V0_DETERMINISTIC"
    assert snapshot.primary_variants[-1] == "V5_ROUTED_VERIFIED"
    assert snapshot.optional_variants == ("V6_RANDOM_ROUTING",)
    assert snapshot.pilot_documents_total == 60
    assert snapshot.pilot_documents_per_stratum == 10
    assert snapshot.status == "preregistration_candidate"


def test_required_blockers_remain_present():
    snapshot = preregistration_snapshot_from_dict(data())

    assert "literature review incomplete" in snapshot.blockers
    assert "final non-inferiority margin unresolved" in snapshot.blockers
    assert "external registration not completed" in snapshot.blockers


def test_unknown_fields_and_result_claims_are_rejected():
    unknown = data()
    unknown["result_summary"] = "none"
    with pytest.raises(ContractValidationError, match="unknown fields"):
        preregistration_snapshot_from_dict(unknown)

    result = data()
    result["result_claims"] = ["variant A won"]
    with pytest.raises(ContractValidationError, match="result categories"):
        preregistration_snapshot_from_dict(result)


def test_incorrect_protocol_hash_is_rejected(tmp_path):
    payload = data()
    payload["protocol_sha256"] = "0" * 64
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ContractValidationError, match="hash does not match"):
        check_preregistration(candidate, REPOSITORY)
