import json
from decimal import Decimal
from pathlib import Path

from finflow_core.dataset_contracts import (
    governance_registry_from_dict,
    load_governance_registry,
    load_split_assignments,
)
from finflow_experiments.leakage import (
    ALGORITHM_VERSION,
    audit_leakage,
    normalised_text_sha256,
)


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"


def test_exact_normalised_and_group_leakage_are_detected():
    result = audit_leakage(
        load_governance_registry(ROOT / "leakage-registry.json"),
        load_split_assignments(ROOT / "leakage-assignments.json"),
    )

    assert len(result.exact_duplicates) == 1
    assert len(result.normalised_duplicates) == 1
    assert result.entity_leakage
    assert result.template_leakage
    assert result.source_family_leakage
    assert result.generator_family_leakage
    assert result.translation_or_reformat_leakage
    assert result.passed is False


def test_near_duplicate_text_is_detected_transparently():
    payload = json.loads(
        (ROOT / "valid-registry.json").read_text(encoding="utf-8")
    )
    first = payload["records"][0]
    second = payload["records"][1]
    first_text = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen"
    second_text = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen changed"
    first["screening_text"] = first_text
    second["screening_text"] = second_text
    first["normalised_text_fingerprint"] = normalised_text_sha256(first_text)
    second["normalised_text_fingerprint"] = normalised_text_sha256(second_text)
    registry = governance_registry_from_dict(payload)
    result = audit_leakage(registry)

    assert len(result.near_duplicate_pairs) == 1
    assert result.near_duplicate_pairs[0].score >= Decimal("0.80")
    assert "not complete or perfect" in result.warnings[0]


def test_clean_registry_passes_and_records_algorithm_parameters():
    result = audit_leakage(load_governance_registry(ROOT / "valid-registry.json"))

    assert result.passed is True
    assert result.algorithm_version == ALGORITHM_VERSION
    assert any("threshold" in item for item in result.algorithm_parameters)
