import json
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import load_governance_registry
from finflow_experiments.dataset_card import render_dataset_card
from finflow_experiments.freeze_readiness import build_verified_freeze_context
from phase1d_a1_helpers import assume_manifest_code_provenance


PHASE1C = Path(__file__).parent / "fixtures" / "research" / "phase1c"
READY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1d_a"
    / "valid_bundle"
)


def test_development_card_permits_and_preserves_unresolved_information():
    registry = load_governance_registry(PHASE1C / "valid-registry.json")
    card = render_dataset_card(registry, mode="development")

    assert "Agreement metrics: Unresolved" in card
    assert "actual pilot sources" in card


def test_frozen_card_without_readiness_evidence_fails():
    registry = load_governance_registry(READY / "registry.json")
    with pytest.raises(ContractValidationError, match="VerifiedFreezeContext"):
        render_dataset_card(registry, mode="frozen")


def test_frozen_card_contains_exact_supporting_hashes_and_coverage(monkeypatch):
    manifest = READY / "freeze-readiness-manifest.json"
    assume_manifest_code_provenance(monkeypatch, manifest)
    context = build_verified_freeze_context(
        manifest
    )
    card = render_dataset_card(
        mode="frozen",
        verified_context=context,
    )

    report = context.readiness_report
    assert report.readiness_digest in card
    assert report.evaluated_artifact_hashes["leakage_audit"] in card
    assert "Leakage coverage: 1" in card
    assert "Gold and quality-control evidence: verified" in card
    assert "legal-compliance claim" in card
    assert "Execution mode: `local_only`" in card
    assert "external-provider-processing=false" in card
    assert (
        context.artifact("processing_rights").parsed.rights_semantics_sha256
        in card
    )


def test_frozen_card_does_not_fabricate_unknown_values():
    registry = load_governance_registry(PHASE1C / "valid-registry.json")
    card = render_dataset_card(registry)

    assert "Unresolved" in card
    assert "actual pilot sources" in card
    assert "unknown-source-placeholder" not in card
