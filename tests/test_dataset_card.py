from pathlib import Path

from finflow_core.dataset_contracts import load_governance_registry
from finflow_experiments.dataset_card import render_dataset_card


REGISTRY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1c"
    / "valid-registry.json"
)


def test_dataset_card_is_deterministic_and_marks_unresolved_information():
    registry = load_governance_registry(REGISTRY)

    first = render_dataset_card(registry)
    second = render_dataset_card(registry)

    assert first == second
    assert "Unresolved" in first
    assert "actual pilot sources" in first


def test_dataset_card_preserves_permission_distinctions_and_restrictions():
    card = render_dataset_card(load_governance_registry(REGISTRY))

    assert "analyse=true" in card
    assert "redistribute=" in card
    assert "publish-derived-annotations=" in card
    assert "pilot or main-study evidence" in card
    assert "not evidence of" in card


def test_dataset_card_does_not_fabricate_privacy_or_agreement_claims():
    card = render_dataset_card(load_governance_registry(REGISTRY))

    assert "Agreement metrics: Unresolved" in card
    assert "Automated screening is only an aid" in card
    assert "completed pilot" in card
