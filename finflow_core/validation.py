"""Cross-object validation for immutable FinFlow research contracts."""

from __future__ import annotations

from typing import Iterable, Set

from .contracts import ContractValidationError, RunManifest
from .enums import RunStatus, RunVariant


LLM_VARIANTS = frozenset(
    {
        RunVariant.V1_GENERIC,
        RunVariant.V2_ORACLE_SPECIALIST,
        RunVariant.V3_ROUTED,
        RunVariant.V4_ALL_SPECIALISTS,
        RunVariant.V5_ROUTED_VERIFIED,
        RunVariant.V6_RANDOM_ROUTING,
    }
)

ROUTED_VARIANTS = frozenset(
    {
        RunVariant.V2_ORACLE_SPECIALIST,
        RunVariant.V3_ROUTED,
        RunVariant.V4_ALL_SPECIALISTS,
        RunVariant.V5_ROUTED_VERIFIED,
        RunVariant.V6_RANDOM_ROUTING,
    }
)


def _unique(values: Iterable[str], field_name: str) -> Set[str]:
    items = list(values)
    unique = set(items)
    if len(items) != len(unique):
        raise ContractValidationError(f"{field_name} contains duplicate IDs")
    return unique


def _subset(references: Iterable[str], available: Set[str], field_name: str) -> None:
    missing = set(references) - available
    if missing:
        raise ContractValidationError(
            f"{field_name} references unknown IDs: {', '.join(sorted(missing))}"
        )


def validate_run_manifest(manifest: RunManifest) -> RunManifest:
    """Validate state, variant metadata, references, and evidence relationships."""
    fatal_failures = [failure for failure in manifest.failures if failure.fatal]
    if manifest.final_status is RunStatus.SUCCEEDED and fatal_failures:
        raise ContractValidationError(
            "a succeeded run cannot contain a fatal failure"
        )
    if manifest.final_status is RunStatus.FAILED and not fatal_failures:
        raise ContractValidationError(
            "a failed run must contain at least one fatal failure"
        )
    if manifest.final_status is RunStatus.PARTIAL_SUCCESS and not manifest.failures:
        raise ContractValidationError(
            "partial_success must preserve explicit failures"
        )
    if manifest.final_status in (
        RunStatus.SUCCEEDED,
        RunStatus.PARTIAL_SUCCESS,
        RunStatus.FAILED,
        RunStatus.CANCELLED,
    ) and manifest.ended_at is None:
        raise ContractValidationError(
            "terminal runs must record an ended_at timestamp"
        )

    if manifest.variant in LLM_VARIANTS:
        if not manifest.model_configurations:
            raise ContractValidationError(
                "LLM variants require provider/model configuration metadata"
            )
        if not manifest.prompt_references:
            raise ContractValidationError(
                "LLM variants require prompt version/hash metadata"
            )

    if manifest.variant in ROUTED_VARIANTS and manifest.routing_decision is None:
        raise ContractValidationError(
            f"{manifest.variant.value} requires a routing decision"
        )

    if manifest.variant is RunVariant.V2_ORACLE_SPECIALIST:
        if not manifest.routing_decision or not manifest.routing_decision.oracle_routing:
            raise ContractValidationError(
                "V2_ORACLE_SPECIALIST requires oracle_routing=true"
            )

    if manifest.variant is RunVariant.V6_RANDOM_ROUTING:
        decision = manifest.routing_decision
        if manifest.seed is None:
            raise ContractValidationError(
                "V6_RANDOM_ROUTING requires a run seed"
            )
        if not decision or not decision.random_routing:
            raise ContractValidationError(
                "V6_RANDOM_ROUTING requires random_routing=true"
            )
        if decision.random_seed != manifest.seed:
            raise ContractValidationError(
                "random routing decision seed must match the run seed"
            )

    if (
        manifest.variant is RunVariant.V5_ROUTED_VERIFIED
        and not manifest.verification_results
    ):
        raise ContractValidationError(
            "V5_ROUTED_VERIFIED requires verification results"
        )

    evidence_ids = _unique(
        (item.evidence_id for item in manifest.evidence_spans), "evidence_spans"
    )
    fact_ids = _unique((item.fact_id for item in manifest.facts), "facts")
    claim_ids = _unique(
        (item.claim_id for item in manifest.atomic_claims), "atomic_claims"
    )
    _unique(
        (item.execution_id for item in manifest.role_executions),
        "role_executions",
    )
    _unique(
        (item.verification_id for item in manifest.verification_results),
        "verification_results",
    )
    _unique(
        (item.artefact_id for item in manifest.artefact_references),
        "artefact_references",
    )

    for evidence in manifest.evidence_spans:
        if evidence.document_id != manifest.document.document_id:
            raise ContractValidationError(
                f"evidence {evidence.evidence_id} belongs to a different document"
            )

    for fact in manifest.facts:
        _subset(fact.evidence_ids, evidence_ids, f"fact {fact.fact_id} evidence")
        _subset(
            fact.source_fact_ids,
            fact_ids,
            f"fact {fact.fact_id} source facts",
        )
        if fact.fact_id in fact.source_fact_ids:
            raise ContractValidationError(
                f"fact {fact.fact_id} cannot derive from itself"
            )

    for claim in manifest.atomic_claims:
        _subset(
            claim.evidence_ids,
            evidence_ids,
            f"claim {claim.claim_id} evidence",
        )
        _subset(
            claim.source_fact_ids,
            fact_ids,
            f"claim {claim.claim_id} source facts",
        )

    for execution in manifest.role_executions:
        _subset(
            execution.input_evidence_ids,
            evidence_ids,
            f"role execution {execution.execution_id} input evidence",
        )
        _subset(
            execution.output_claim_ids,
            claim_ids,
            f"role execution {execution.execution_id} output claims",
        )
        nested_fatal = [failure for failure in execution.failures if failure.fatal]
        if execution.status is RunStatus.SUCCEEDED and nested_fatal:
            raise ContractValidationError(
                f"succeeded role execution {execution.execution_id} "
                "cannot contain a fatal failure"
            )
        if execution.status is RunStatus.FAILED and not nested_fatal:
            raise ContractValidationError(
                f"failed role execution {execution.execution_id} "
                "requires a fatal failure"
            )
        if execution.provider_usage is not None:
            matching_models = [
                config
                for config in manifest.model_configurations
                if config.provider == execution.provider_usage.provider
                and config.model == execution.provider_usage.model
            ]
            if not matching_models:
                raise ContractValidationError(
                    f"role execution {execution.execution_id} provider/model "
                    "is absent from model_configurations"
                )

    for result in manifest.verification_results:
        _subset((result.claim_id,), claim_ids, "verification claim")
        _subset(
            result.cited_evidence_ids,
            evidence_ids,
            f"verification {result.verification_id} evidence",
        )

    return manifest
