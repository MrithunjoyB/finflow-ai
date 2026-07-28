import json
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import finflow_experiments.leakage as leakage_module
from finflow_core.dataset_contracts import (
    governance_registry_from_dict,
    load_governance_registry,
    load_split_assignments,
)
from finflow_experiments.leakage import audit_leakage


PHASE1C = Path(__file__).parent / "fixtures" / "research" / "phase1c"
READY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1d_a"
    / "valid_bundle"
)
EXECUTED_AT = datetime(2026, 7, 26, 12, tzinfo=timezone.utc)


def test_assignment_map_changes_audit_identity():
    registry = load_governance_registry(READY / "registry.json")
    assignments = load_split_assignments(READY / "split-assignments.json")
    changed = tuple(
        replace(
            item,
            assigned_split="different",
            assignment_digest="f" * 64,
        )
        for item in assignments
    )

    first = audit_leakage(registry, assignments, executed_at=EXECUTED_AT)
    second = audit_leakage(registry, changed, executed_at=EXECUTED_AT)

    assert first.assignments_sha256 != second.assignments_sha256
    assert first.audit_id != second.audit_id
    assert first.audit_digest != second.audit_digest


def test_registry_content_and_group_changes_alter_digest():
    registry = load_governance_registry(READY / "registry.json")
    assignments = load_split_assignments(READY / "split-assignments.json")
    baseline = audit_leakage(registry, assignments, executed_at=EXECUTED_AT)

    changed_record = replace(
        registry.records[0],
        document_fingerprint="9" * 64,
        entity_group_id="changed-entity",
    )
    changed_registry = replace(registry, records=(changed_record,))
    changed = audit_leakage(
        changed_registry,
        assignments,
        executed_at=EXECUTED_AT,
    )

    assert baseline.registry_sha256 != changed.registry_sha256
    assert baseline.content_fingerprints_sha256 != changed.content_fingerprints_sha256
    assert baseline.group_identifiers_sha256 != changed.group_identifiers_sha256
    assert baseline.audit_digest != changed.audit_digest


def test_threshold_and_normalization_version_change_identity(monkeypatch):
    registry = load_governance_registry(READY / "registry.json")
    assignments = load_split_assignments(READY / "split-assignments.json")
    baseline = audit_leakage(registry, assignments, executed_at=EXECUTED_AT)
    threshold = audit_leakage(
        registry,
        assignments,
        executed_at=EXECUTED_AT,
        near_duplicate_threshold=Decimal("0.70"),
    )
    assert baseline.audit_digest != threshold.audit_digest

    monkeypatch.setattr(
        leakage_module,
        "NORMALIZATION_VERSION",
        "2.0.1",
    )
    normalization = audit_leakage(
        registry,
        assignments,
        executed_at=EXECUTED_AT,
    )
    assert baseline.audit_digest != normalization.audit_digest


def test_execution_timestamp_is_separate_from_registry_creation():
    registry = load_governance_registry(READY / "registry.json")
    result = audit_leakage(
        registry,
        load_split_assignments(READY / "split-assignments.json"),
        executed_at=EXECUTED_AT,
    )

    assert result.timestamp == EXECUTED_AT
    assert result.registry_created_at == registry.created_at
    assert result.timestamp != result.registry_created_at


def test_missing_near_duplicate_screening_is_qualified_not_clean():
    payload = json.loads(
        (PHASE1C / "valid-registry.json").read_text(encoding="utf-8")
    )
    payload["records"][0]["screening_text"] = None
    registry = governance_registry_from_dict(payload)
    result = audit_leakage(registry, executed_at=EXECUTED_AT)

    assert result.inspected_record_count == 1
    assert result.uninspectable_record_count == 1
    assert result.coverage_ratio == Decimal("0.5")
    assert result.qualification_status == "qualified_pass"
    assert result.qualification_status != "unqualified_pass"
    assert result.missing_coverage_reasons


def test_complete_clean_audit_is_unqualified_and_dimensioned():
    result = audit_leakage(
        load_governance_registry(READY / "registry.json"),
        load_split_assignments(READY / "split-assignments.json"),
        executed_at=EXECUTED_AT,
    )

    assert result.passed is True
    assert result.qualification_status == "unqualified_pass"
    assert result.coverage_ratio == Decimal("1")
    assert {item.dimension for item in result.dimensions} == {
        "exact_hash",
        "normalised_text",
        "near_duplicate",
        "entity",
        "template",
        "source_family",
        "underlying_record",
        "reporting_period",
        "synthetic_generator_family",
        "translation_reformat_family",
    }
    assert all(item.executed for item in result.dimensions)
    assert all(item.coverage == Decimal("1") for item in result.dimensions)


def test_partial_assignment_coverage_cannot_be_unqualified():
    registry = load_governance_registry(PHASE1C / "valid-registry.json")
    result = audit_leakage(
        registry,
        (),
        executed_at=EXECUTED_AT,
    )

    assert result.qualification_status == "qualified_pass"
    assert any(
        "lacks a split assignment" in item
        for item in result.missing_coverage_reasons
    )
