import copy
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_experiments.dataset import (
    PRIMARY_STRATA,
    compute_manifest_sha256,
    dataset_manifest_from_dict,
    dataset_manifest_to_json,
    load_dataset_manifest,
)


FIXTURE = (
    Path(__file__).parent / "fixtures" / "research" / "phase1b" / "manifest.json"
)


def data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def resign(payload):
    payload["manifest_sha256"] = compute_manifest_sha256(payload)
    return payload


def test_valid_fixture_manifest_has_exactly_one_record_per_primary_stratum():
    manifest = load_dataset_manifest(FIXTURE)

    assert manifest.classification == "fixture"
    assert len(manifest.records) == 6
    assert tuple(item.task_stratum for item in manifest.records) == PRIMARY_STRATA
    assert all(item.data_status == "synthetic" for item in manifest.records)


def test_dataset_contracts_are_frozen_and_deterministically_serialized():
    manifest = load_dataset_manifest(FIXTURE)

    with pytest.raises(FrozenInstanceError):
        manifest.dataset_id = "changed"
    assert dataset_manifest_to_json(manifest) == dataset_manifest_to_json(manifest)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "2.0.0"),
        ("expected_sha256", "not-a-hash"),
        ("document_path", "/private/fixture.txt"),
        ("document_path", "../fixture.txt"),
        ("task_stratum", "unknown_stratum"),
        ("source", " "),
        ("licence", ""),
    ],
)
def test_invalid_record_fields_are_rejected(field, value):
    payload = data()
    payload["records"][0][field] = value

    with pytest.raises(ContractValidationError):
        dataset_manifest_from_dict(resign(payload))


def test_invalid_manifest_schema_version_is_rejected():
    payload = data()
    payload["manifest_schema_version"] = "2.0.0"

    with pytest.raises(ContractValidationError, match="unsupported DatasetManifest"):
        dataset_manifest_from_dict(resign(payload))


def test_private_data_requires_matching_status_and_consent_metadata():
    payload = data()
    record = payload["records"][0]
    record["data_classification"] = "private_consented"
    record["data_status"] = "private_consented"
    record["consent_metadata"] = None

    with pytest.raises(ContractValidationError, match="consent_metadata"):
        dataset_manifest_from_dict(resign(payload))


def test_synthetic_status_cannot_contradict_classification():
    payload = data()
    payload["records"][0]["data_status"] = "public_licensed"

    with pytest.raises(ContractValidationError, match="synthetic"):
        dataset_manifest_from_dict(resign(payload))


def test_unknown_record_fields_are_rejected():
    payload = data()
    payload["records"][0]["unexpected"] = True

    with pytest.raises(ContractValidationError, match="unknown fields"):
        dataset_manifest_from_dict(resign(payload))


def test_manifest_digest_tampering_is_rejected():
    payload = copy.deepcopy(data())
    payload["source_licence_summary"] = "tampered"

    with pytest.raises(ContractValidationError, match="manifest_sha256"):
        dataset_manifest_from_dict(payload)


def test_unknown_media_type_is_rejected():
    payload = data()
    payload["records"][0]["media_type"] = "application/octet-stream"
    payload["records"][0]["document_path"] = "documents/file.bin"

    with pytest.raises(ContractValidationError, match="unsupported media_type"):
        dataset_manifest_from_dict(resign(payload))
