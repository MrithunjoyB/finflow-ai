from dataclasses import replace
from pathlib import Path

import pytest

from finflow_core.dataset_contracts import (
    load_governance_registry,
    load_split_policy,
)
from finflow_core.enums import DataClassification
from finflow_core.text_normalization import normalised_text_sha256
from finflow_experiments.splits import plan_split

from phase1d_a1_helpers import READY


def _mutate(record, field):
    if field == "document_fingerprint":
        return replace(record, document_fingerprint="9" * 64)
    if field in ("normalised_text_fingerprint", "near_duplicate_text"):
        text = record.screening_text + f" changed-{field}"
        return replace(
            record,
            screening_text=text,
            normalised_text_fingerprint=normalised_text_sha256(text),
        )
    if field == "entity_group_id":
        return replace(record, entity_group_id="changed-entity")
    if field == "template_family_id":
        return replace(record, template_family_id="changed-template")
    if field == "source_family_id":
        return replace(
            record,
            source_provenance=replace(
                record.source_provenance,
                source_family_id="changed-source-family",
            ),
        )
    if field == "underlying_record_id":
        return replace(record, underlying_record_id="changed-underlying")
    if field == "reporting_period_with_entity":
        return replace(record, reporting_period="fictional-2026-Q2")
    if field == "generator_family_id":
        return replace(record, generator_family_id="changed-generator")
    if field == "translation_group_id":
        return replace(record, translation_group_id="changed-translation")
    if field == "stratum":
        return replace(record, proposed_stratum="expense_cost_control")
    if field == "media_type":
        return replace(record, media_type="application/json")
    if field == "source_type":
        return replace(
            record,
            source_provenance=replace(
                record.source_provenance,
                source_type="changed_synthetic_source",
            ),
        )
    if field == "data_classification":
        source = replace(
            record.source_provenance,
            project_generated_synthetic=False,
            ownership_status=record.source_provenance.ownership_status.__class__(
                "public_rightsholder"
            ),
            licence_identifier="fixture-public-licence",
            licence_reference="fixture:public-licence",
        )
        privacy = replace(
            record.privacy_review,
            data_classification=DataClassification.PUBLIC,
            human_review_completed=True,
        )
        return replace(
            record,
            source_provenance=source,
            privacy_review=privacy,
        )
    raise AssertionError(field)


@pytest.mark.parametrize(
    "field",
    [
        "document_fingerprint",
        "normalised_text_fingerprint",
        "near_duplicate_text",
        "entity_group_id",
        "template_family_id",
        "source_family_id",
        "underlying_record_id",
        "reporting_period_with_entity",
        "generator_family_id",
        "translation_group_id",
        "stratum",
        "media_type",
        "source_type",
        "data_classification",
    ],
)
def test_each_supported_material_field_changes_assignment_digest(field):
    registry = load_governance_registry(READY / "registry.json")
    policy = load_split_policy(READY / "split-policy.json")
    baseline, _ = plan_split(registry, policy)
    changed_record = _mutate(registry.records[0], field)
    changed_registry = replace(registry, records=(changed_record,))
    changed, _ = plan_split(changed_registry, policy)

    assert changed[0].assignment_digest != baseline[0].assignment_digest
