"""Deterministic, claim-conservative dataset-card generation."""

from __future__ import annotations

from collections import Counter
from typing import Iterable, Optional

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import GovernanceRegistry
from finflow_experiments.freeze_readiness import (
    REQUIRED_ARTIFACTS,
    FreezeReadinessReport,
)
from finflow_experiments.freeze_context import (
    VerifiedFreezeContext,
    assert_verified_freeze_context,
)
from finflow_experiments.evidence_contracts import ProcessingRightsArtifact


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


def _render_development_card(registry: GovernanceRegistry) -> str:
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


def _render_frozen_card(
    context: VerifiedFreezeContext,
) -> str:
    context = assert_verified_freeze_context(context)
    registry = context.registry
    readiness_report = context.readiness_report
    if readiness_report.readiness_decision != "ready":
        raise ContractValidationError(
            "frozen dataset cards require a ready freeze-readiness report"
        )
    if (
        readiness_report.target_dataset_id != registry.dataset_name
        or readiness_report.target_dataset_version != registry.dataset_version
        or readiness_report.target_use != context.target_use
        or readiness_report.target_record_ids != context.target_record_ids
        or readiness_report.manifest_sha256 != context.manifest_sha256
    ):
        raise ContractValidationError(
            "VerifiedFreezeContext target evidence is inconsistent"
        )
    missing = set(REQUIRED_ARTIFACTS) - set(
        readiness_report.evaluated_artifact_hashes
    )
    if missing:
        raise ContractValidationError(
            "frozen dataset card is missing supporting artifact hashes"
        )

    records = tuple(registry.records)
    rights = context.artifact("processing_rights").parsed
    if type(rights) is not ProcessingRightsArtifact:
        raise ContractValidationError(
            "frozen dataset card requires typed processing-rights evidence"
        )
    licences = []
    processing_rights = []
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
            f"{str(source.permission_to_redistribute).lower()}; "
            "publish-derived-annotations="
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
            f"redaction={review.redaction_status.value}; "
            f"decision={review.decision.value}; provider-processing="
            f"{str(review.provider_processing_permission).lower()}"
        )
    for grant in rights.records:
        processing_rights.append(
            f"{grant.record_id}: execution={rights.execution_mode}; "
            f"local-analysis={str(grant.local_analysis_permission).lower()}; "
            "external-provider-processing="
            f"{str(grant.external_provider_processing_permission).lower()}; "
            f"annotation={str(grant.annotation_permission).lower()}; "
            "publish-derived-data="
            f"{str(grant.derived_data_publication_permission).lower()}; "
            f"redistribute={str(grant.redistribution_permission).lower()}; "
            f"source-purpose={grant.source_purpose}; "
            "allowed-uses="
            f"{','.join(grant.allowed_research_uses) or 'none'}; "
            f"prohibited-uses={','.join(grant.prohibited_uses) or 'none'}"
        )
    hashes = "\n".join(
        f"- `{name}`: `{digest}`"
        for name, digest in sorted(
            readiness_report.evaluated_artifact_hashes.items()
        )
    )
    return f"""# Frozen dataset card: {registry.dataset_name}

## Identity and verified lifecycle

- Version: `{registry.dataset_version}`
- Registry status: `{registry.status}`
- Card mode: `frozen`
- Target lifecycle: `{readiness_report.target_lifecycle}`
- Target mode: `{readiness_report.target_mode}`
- Execution mode: `{readiness_report.execution_mode}`
- Target use: `{readiness_report.target_use}`
- Target record IDs: {", ".join(f"`{item}`" for item in readiness_report.target_record_ids)}
- Governed records: {len(readiness_report.target_record_ids)}
- Freeze-readiness report: `{readiness_report.report_id}`
- Freeze-readiness digest: `{readiness_report.readiness_digest}`
- Freeze manifest digest: `{readiness_report.manifest_sha256}`
- Evaluation timestamp: `{readiness_report.evaluation_timestamp}`
- Code commit: `{readiness_report.code_commit_sha}`
- Load-bearing source digest: `{readiness_report.source_tree_sha256}`

This card is backed by a cross-artifact readiness decision. It is not a
research result, a legal-compliance claim, or permission to redistribute
source documents beyond the recorded rights.

## Intended and prohibited uses

{_items(registry.intended_uses)}

Prohibited:

{_items(registry.prohibited_uses)}

## Source categories

{_counts(item.source_provenance.source_type for item in records)}

## Analysis, redistribution, and annotation-publication rights

{_items(licences)}

Machine-readable processing rights:

{_items(processing_rights)}

- Processing-rights semantic digest: `{rights.rights_semantics_sha256}`
- Provider-backed execution is permitted only where both the record-level
  privacy decision and processing-rights evidence explicitly allow it.

## Privacy and redaction review

Automated screening remains an incomplete aid. Recorded human review,
redaction, exception, and provider-processing decisions govern eligibility.

{_items(privacy)}

## Annotation, adjudication, and agreement coverage

- Annotation records covered: {readiness_report.coverage.get("annotation_record_count", "Unresolved.")}
- Agreement records covered: {readiness_report.coverage.get("agreement_record_count", "Unresolved.")}
- Gold and quality-control evidence: verified by the readiness report.

## Split and leakage evidence

- Split policy and assignments: hash-verified and executable.
- Leakage eligible records: {readiness_report.coverage.get("leakage_eligible_record_count", "Unresolved.")}
- Leakage inspected records: {readiness_report.coverage.get("leakage_inspected_record_count", "Unresolved.")}
- Leakage coverage: {readiness_report.coverage.get("leakage_coverage_ratio", "Unresolved.")}
- Leakage status: unqualified pass required for this card mode.

## Supporting artefact hashes

{hashes}

## Limitations and unresolved risks

{_items(registry.limitations)}

Known biases:

{_items(registry.known_biases)}

Unresolved information remains unresolved:

{_items(registry.unresolved_fields)}

## Retention, access, and redistribution

Retention: {registry.retention_policy}

Access:

{_items(registry.access_restrictions)}

Redistribution:

{_items(sorted(restrictions))}

## Version history

{_items(registry.version_history)}
"""


def render_dataset_card(
    registry: Optional[GovernanceRegistry] = None,
    *,
    mode: str = "development",
    readiness_report: Optional[FreezeReadinessReport] = None,
    verified_context: Optional[VerifiedFreezeContext] = None,
) -> str:
    """Render a conservative development card or evidence-bound frozen card."""
    if mode == "development":
        if readiness_report is not None or verified_context is not None:
            raise ContractValidationError(
                "development cards do not accept freeze-readiness evidence"
            )
        if registry is None:
            raise ContractValidationError(
                "development cards require a validated registry"
            )
        return _render_development_card(registry)
    if mode == "release":
        raise ContractValidationError(
            "release mode is disabled until release-specific governance is implemented"
        )
    if mode == "frozen":
        if readiness_report is not None:
            raise ContractValidationError(
                "frozen cards require VerifiedFreezeContext, not a detached report"
            )
        if verified_context is None:
            raise ContractValidationError(
                "frozen dataset cards require VerifiedFreezeContext"
            )
        if registry is not None and registry != verified_context.registry:
            raise ContractValidationError(
                "frozen card registry must come from VerifiedFreezeContext"
            )
        return _render_frozen_card(verified_context)
    raise ContractValidationError(
        "dataset card mode must be development, frozen, or release"
    )
