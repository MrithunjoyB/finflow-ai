from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import load_governance_registry
from finflow_experiments.dataset_card import render_dataset_card
from finflow_experiments.freeze_readiness import evaluate_freeze_readiness

from phase1d_a1_helpers import READY


def test_frozen_card_rejects_detached_readiness_report():
    registry = load_governance_registry(READY / "registry.json")
    report = evaluate_freeze_readiness(
        READY / "freeze-readiness-manifest.json"
    )

    with pytest.raises(ContractValidationError, match="VerifiedFreezeContext"):
        render_dataset_card(
            registry,
            mode="frozen",
            readiness_report=report,
        )


def test_release_mode_is_not_an_alias_for_frozen():
    registry = load_governance_registry(READY / "registry.json")
    report = evaluate_freeze_readiness(
        READY / "freeze-readiness-manifest.json"
    )

    with pytest.raises(ContractValidationError, match="release.*disabled"):
        render_dataset_card(
            registry,
            mode="release",
            readiness_report=report,
        )
