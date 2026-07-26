"""Deterministic, claim-conservative dataset-card generation."""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from finflow_core.dataset_contracts import GovernanceRegistry


def _items(values: Iterable[str]) -> str:
    values = tuple(values)
    if not values:
        return "- Unresolved."
    return "\n".join(f"- {value}" for value in values)


def _counts(values: Iterable[str]) -> str:
    counter = Counter(values)
    if not counter:
        return "- Unresolved."
    return "\n".join(
        f"- `{name}`: {counter[name]}" for name in sorted(counter)
    )


def render_dataset_card(registry: GovernanceRegistry) -> str:
    records = tuple(registry.records)
    licences = []
    privacy = []
    restrictions = set(registry.redistribution_restrictions)
    for record in records:
        source = record.source_provenance
        licence = (
            source.licence_identifier
            if source.licence_identifier is not None
            else "project-generated synthetic; no external licence"
        )
        licences.append(
            f"{record.candidate_id}: {licence}; analyse="
            f"{str(source.permission_to_analyse).lower()}; redistribute="
            f"{str(source.permission_to_redistribute).lower()}; publish-derived-annotations="
            f"{str(source.permission_to_publish_annotations).lower()}"
        )
        if not source.permission_to_redistribute:
            restrictions.add(
                f"{record.candidate_id}: source document redistribution is prohibited"
            )
        review = record.privacy_review
        privacy.append(
            f"{record.candidate_id}: {review.data_classification.value}; "
            f"PII={review.pii_presence.value}; sensitive-financial="
            f"{review.sensitive_financial_information_presence.value}; "
            f"decision={review.decision.value}; provider-processing="
            f"{str(review.provider_processing_permission).lower()}"
        )
    lifecycle_classes = (
        tuple(item.value for item in registry.lifecycle_classes)
        or ("Unresolved.",)
    )
    return f"""# Dataset card: {registry.dataset_name}

## Identity

- Version: `{registry.dataset_version}`
- Status: `{registry.status}`
- Lifecycle classes: {", ".join(f"`{item}`" for item in lifecycle_classes)}
- Candidate records: {len(records)}
- Split-eligible records: {sum(item.split_eligibility for item in records)}
- Maintainer role: {registry.maintainer_role}

This card describes governed development infrastructure. It is not evidence of
a completed pilot, comparative experiment, or research result.

## Intended use

{_items(registry.intended_uses)}

## Prohibited use

{_items(registry.prohibited_uses)}

## Strata

{_counts(item.proposed_stratum for item in records)}

## Media types

{_counts(item.media_type for item in records)}

## Source categories

{_counts(item.source_provenance.source_type for item in records)}

## Licence and permission summary

Permission to analyse, redistribute source documents, and publish derived
annotations are recorded independently.

{_items(licences)}

## Privacy summary

Automated screening is only an aid. Human privacy review remains required for
every non-synthetic candidate.

{_items(privacy)}

## Annotation process

{registry.annotation_process}

Agreement metrics: Unresolved until the applicable human annotation round is
executed. Synthetic or calibration metrics must not be reported as study
results.

## Adjudication process

{registry.adjudication_process}

## Split policy

Unresolved in this registry. Apply the separately versioned split policy only
after eligibility and related-group audit; engineering fixtures and calibration
records remain outside confirmatory evaluation.

## Leakage audit

Unresolved in this registry. A versioned exact, normalised, token-shingle,
entity, template, source-family, reporting-period, generator-family, and
translation/reformat audit is required before a split is frozen.

## Limitations

{_items(registry.limitations)}

## Known biases

{_items(registry.known_biases)}

## Retention policy

{registry.retention_policy}

## Access restrictions

{_items(registry.access_restrictions)}

## Redistribution restrictions

{_items(sorted(restrictions))}

## Unresolved information

{_items(registry.unresolved_fields)}

## Version history

{_items(registry.version_history)}
"""
