import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import governance_registry_from_dict
from finflow_experiments.governance import validate_governance_registry_at


REGISTRY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1c"
    / "valid-registry.json"
)


def private_data():
    payload = json.loads(REGISTRY.read_text(encoding="utf-8"))
    payload["records"] = [payload["records"][0]]
    payload["lifecycle_classes"] = ["annotation_calibration"]
    record = payload["records"][0]
    record["source_provenance"]["ownership_status"] = "private_authorised"
    record["privacy_review"]["data_classification"] = "private_consented"
    record["consent_record"].update(
        {
            "consent_required": True,
            "consent_status": "granted",
            "consent_scope": "main benchmark evaluation",
            "permitted_research_uses": ["main_benchmark_evaluation"],
            "prohibited_uses": [],
            "expiration_date": "2030-12-31",
            "evidence_reference": "consent:fixture-reference",
        }
    )
    return payload


def test_expired_consent_blocks_eligibility_at_recorded_time():
    payload = private_data()
    payload["records"][0]["consent_record"]["expiration_date"] = "2020-01-01"
    registry = governance_registry_from_dict(payload)

    with pytest.raises(ContractValidationError, match="expired"):
        validate_governance_registry_at(
            registry,
            evaluated_at=datetime(2026, 7, 26, tzinfo=timezone.utc),
            intended_use="main_benchmark_evaluation",
        )


@pytest.mark.parametrize("status", ["withdrawn", "denied", "expired", "pending"])
def test_non_granted_consent_status_blocks_eligibility(status):
    payload = private_data()
    payload["records"][0]["consent_record"]["consent_status"] = status

    with pytest.raises(ContractValidationError, match="consent|explicit"):
        governance_registry_from_dict(payload)


def test_unknown_expiry_and_scope_mismatch_are_conservative():
    unknown = private_data()
    unknown["records"][0]["consent_record"]["expiration_date"] = None
    registry = governance_registry_from_dict(unknown)
    with pytest.raises(ContractValidationError, match="unknown expiry"):
        validate_governance_registry_at(
            registry,
            evaluated_at=datetime(2026, 7, 26, tzinfo=timezone.utc),
            intended_use="main_benchmark_evaluation",
        )

    scoped = governance_registry_from_dict(private_data())
    with pytest.raises(ContractValidationError, match="scope"):
        validate_governance_registry_at(
            scoped,
            evaluated_at=datetime(2026, 7, 26, tzinfo=timezone.utc),
            intended_use="provider_processing",
        )


def test_timezone_naive_evaluation_is_rejected():
    with pytest.raises(ContractValidationError, match="timezone-aware"):
        validate_governance_registry_at(
            governance_registry_from_dict(private_data()),
            evaluated_at=datetime(2026, 7, 26),
            intended_use="main_benchmark_evaluation",
        )


def test_equivalent_offset_instants_have_identical_expiry_outcome():
    payload = private_data()
    payload["records"][0]["consent_record"]["expiration_date"] = "2026-07-26"
    registry = governance_registry_from_dict(payload)
    before_expiry = (
        datetime.fromisoformat("2026-07-27T00:30:00+01:00"),
        datetime.fromisoformat("2026-07-26T19:00:00-04:30"),
    )
    for instant in before_expiry:
        validate_governance_registry_at(
            registry,
            evaluated_at=instant,
            intended_use="main_benchmark_evaluation",
        )

    after_expiry = (
        datetime.fromisoformat("2026-07-27T01:30:00+01:00"),
        datetime.fromisoformat("2026-07-26T20:00:00-04:30"),
    )
    for instant in after_expiry:
        with pytest.raises(ContractValidationError, match="expired"):
            validate_governance_registry_at(
                registry,
                evaluated_at=instant,
                intended_use="main_benchmark_evaluation",
            )


def test_confirmed_pii_requires_redaction_or_formal_exception():
    payload = private_data()
    payload["records"][0]["privacy_review"].update(
        {
            "pii_presence": "confirmed",
            "redaction_required": False,
            "redaction_status": "not_required",
        }
    )
    with pytest.raises(ContractValidationError, match="formally approved exception"):
        governance_registry_from_dict(payload)


def test_privacy_exception_requires_authority_and_rationale():
    payload = private_data()
    payload["records"][0]["privacy_review"].update(
        {
            "pii_presence": "suspected",
            "redaction_required": True,
            "redaction_status": "pending",
            "approved_exception": {
                "exception_id": "privacy-exception-fixture",
                "authority": "",
                "rationale": "Fictional exception path test.",
                "reviewer_id": "privacy-authority-fixture",
                "approved_at": "2026-07-26T00:00:00+00:00",
                "policy_version": "2.0.0",
                "provider_processing_approved": False,
            },
        }
    )
    with pytest.raises(ContractValidationError, match="authority"):
        governance_registry_from_dict(payload)


def test_provider_permission_must_match_privacy_exception_scope():
    payload = private_data()
    payload["records"][0]["privacy_review"].update(
        {
            "pii_presence": "confirmed",
            "redaction_required": True,
            "redaction_status": "pending",
            "provider_processing_permission": True,
            "approved_exception": {
                "exception_id": "privacy-exception-fixture",
                "authority": "fixture privacy authority",
                "rationale": "Fictional exception path test.",
                "reviewer_id": "privacy-authority-fixture",
                "approved_at": "2026-07-26T00:00:00+00:00",
                "policy_version": "2.0.0",
                "provider_processing_approved": False,
            },
        }
    )
    with pytest.raises(ContractValidationError, match="conflicts"):
        governance_registry_from_dict(payload)
