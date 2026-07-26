from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    AdjudicationRecord,
    AdjudicationStatus,
    EscalationStatus,
    GoldAnnotation,
    load_annotation_bundle,
)
from finflow_experiments.annotation import detect_material_disagreements


FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1c"
    / "annotations.json"
)


def bundle():
    return load_annotation_bundle(FIXTURE)


def test_material_disagreement_is_detected():
    first, second = bundle().annotations
    disagreement = replace(second, task_stratum="mixed_ambiguous")

    assert "task_stratum" in detect_material_disagreements(first, disagreement)


def test_adjudication_requires_rationale():
    with pytest.raises(ContractValidationError, match="resolution_rationale"):
        AdjudicationRecord(
            record_id="record",
            disputed_fields=("task_stratum",),
            independent_annotation_ids=("a", "b"),
            resolution="use source-grounded label",
            resolution_rationale="",
            adjudicator_id="adjudicator",
            escalation_status=EscalationStatus.RESOLVED,
            confidence=Decimal("0.9"),
            timestamp=datetime.now(timezone.utc),
        )


def test_gold_finalisation_requires_adjudicator_and_rationale():
    first = bundle().annotations[0]

    with pytest.raises(ContractValidationError, match="adjudicator and rationale"):
        GoldAnnotation(
            record_id=first.record_id,
            task_stratum=first.task_stratum,
            canonical_facts=first.canonical_facts,
            evidence_references=first.evidence_references,
            expected_calculations=first.expected_calculations,
            expected_warnings=first.expected_warnings,
            material_risks=first.material_risks,
            acceptable_answer_boundaries=first.acceptable_response_variations,
            prohibited_unsupported_conclusions=first.prohibited_unsupported_conclusions,
            ambiguity_notes=first.ambiguity_notes,
            annotation_version="1.0.0",
            annotator_ids=("annotator-alpha", "annotator-beta"),
            adjudication_status=AdjudicationStatus.COMPLETED,
            final_adjudicator_id=None,
            agreement_metrics=(),
            finalisation_timestamp=datetime.now(timezone.utc),
            quality_checked=True,
            adjudication_rationale=None,
        )


def test_annotator_cannot_silently_become_adjudicator():
    first = bundle().annotations[0]

    with pytest.raises(ContractValidationError, match="independent"):
        GoldAnnotation(
            record_id=first.record_id,
            task_stratum=first.task_stratum,
            canonical_facts=first.canonical_facts,
            evidence_references=first.evidence_references,
            expected_calculations=first.expected_calculations,
            expected_warnings=first.expected_warnings,
            material_risks=first.material_risks,
            acceptable_answer_boundaries=first.acceptable_response_variations,
            prohibited_unsupported_conclusions=first.prohibited_unsupported_conclusions,
            ambiguity_notes=first.ambiguity_notes,
            annotation_version="1.0.0",
            annotator_ids=("annotator-alpha", "annotator-beta"),
            adjudication_status=AdjudicationStatus.COMPLETED,
            final_adjudicator_id="annotator-alpha",
            agreement_metrics=(),
            finalisation_timestamp=datetime.now(timezone.utc),
            quality_checked=True,
            adjudication_rationale="resolved against the source",
        )
