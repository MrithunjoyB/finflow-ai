import json
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    DataClassification,
    LifecycleClass,
    governance_registry_from_dict,
    load_governance_registry,
)
from finflow_experiments.governance import screen_privacy_text


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"
VALID = ROOT / "valid-registry.json"


def data():
    return json.loads(VALID.read_text(encoding="utf-8"))


def test_valid_registry_separates_public_calibration_and_synthetic_fixture():
    registry = load_governance_registry(VALID)

    assert len(registry.records) == 2
    assert registry.records[0].privacy_review.data_classification is DataClassification.PUBLIC
    assert registry.records[0].lifecycle_class is LifecycleClass.ANNOTATION_CALIBRATION
    assert registry.records[1].privacy_review.data_classification is DataClassification.SYNTHETIC
    assert registry.records[1].lifecycle_class is LifecycleClass.ENGINEERING_FIXTURE


def test_unknown_fields_are_rejected():
    payload = data()
    payload["records"][0]["surprise"] = "no"

    with pytest.raises(ContractValidationError, match="unknown fields"):
        governance_registry_from_dict(payload)


def test_non_synthetic_source_requires_licence_metadata():
    payload = data()
    payload["records"][0]["source_provenance"]["licence_identifier"] = None

    with pytest.raises(ContractValidationError, match="licence"):
        governance_registry_from_dict(payload)


def test_private_candidate_without_consent_is_rejected():
    with pytest.raises(ContractValidationError, match="explicit consent"):
        load_governance_registry(ROOT / "invalid-private-consent.json")


def test_redaction_required_candidate_is_blocked_until_complete():
    payload = data()
    review = payload["records"][0]["privacy_review"]
    review["redaction_required"] = True
    review["redaction_status"] = "pending"

    with pytest.raises(ContractValidationError, match="redaction-required"):
        governance_registry_from_dict(payload)


def test_excluded_record_cannot_be_split_eligible():
    payload = data()
    record = payload["records"][0]
    record["eligibility_status"] = "excluded"
    record["exclusion_reasons"] = ["licence withdrawn"]

    with pytest.raises(ContractValidationError, match="split eligible"):
        governance_registry_from_dict(payload)


def test_engineering_fixture_cannot_become_pilot_by_relabelling():
    payload = data()
    record = payload["records"][1]
    record["lifecycle_class"] = "pilot_benchmark"
    payload["lifecycle_classes"].append("pilot_benchmark")

    with pytest.raises(ContractValidationError, match="cannot be relabelled"):
        governance_registry_from_dict(payload)


def test_all_six_phase1b_records_are_machine_mapped_to_engineering_fixtures():
    repository = Path(__file__).resolve().parents[1]
    policy = json.loads(
        (
            repository
            / "research"
            / "dataset-governance"
            / "lifecycle-policy.json"
        ).read_text(encoding="utf-8")
    )
    phase1b = json.loads(
        (
            repository
            / "tests"
            / "fixtures"
            / "research"
            / "phase1b"
            / "manifest.json"
        ).read_text(encoding="utf-8")
    )
    mapping = policy["existing_fixture_mappings"][0]

    assert mapping["governed_lifecycle_class"] == "engineering_fixture"
    assert mapping["pilot_or_main_evidence_permitted"] is False
    assert mapping["expected_record_count"] == len(phase1b["records"]) == 6


def test_invalid_workflow_transition_is_rejected():
    payload = data()
    record = payload["records"][0]
    record["workflow_history"] = ["candidate", "assigned"]
    record["workflow_state"] = "assigned"

    with pytest.raises(ContractValidationError, match="invalid lifecycle transition"):
        governance_registry_from_dict(payload)


def test_absolute_local_paths_are_rejected_without_echoing_path():
    payload = data()
    payload["records"][0]["source_provenance"]["source_reference"] = "/private/secret.pdf"

    with pytest.raises(ContractValidationError, match="absolute local path") as caught:
        governance_registry_from_dict(payload)
    assert "secret.pdf" not in str(caught.value)


def test_provider_processing_permission_is_not_inferred():
    registry = load_governance_registry(VALID)

    assert all(
        record.privacy_review.provider_processing_permission is False
        for record in registry.records
    )


def test_privacy_screening_is_explicitly_incomplete():
    result = screen_privacy_text(
        "Contact analyst@example.test and include bank account details."
    )

    assert {"contact_email", "bank_or_payment_detail"}.issubset(result.flags)
    assert "incomplete" in result.warning
