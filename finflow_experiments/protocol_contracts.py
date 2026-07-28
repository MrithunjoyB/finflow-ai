"""Strict, version-pinned semantics for the draft FinFlow research protocol."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Sequence, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import PreregistrationSnapshot

from .evidence_contracts import canonical_sha256


PROTOCOL_VERSION = "0.1.0"
PROTOCOL_STATUS = "draft_pre_registration"
SUPPORTED_PROTOCOL_SEMANTIC_DIGESTS = {
    PROTOCOL_VERSION: (
        "cea4353242ae51f1a9d600fbd71ea085eeb59b284711ee3b39b734e9ee0a44d4"
    )
}
PROTOCOL_FIELDS = (
    "protocol_version",
    "status",
    "working_title",
    "research_question",
    "hypotheses",
    "primary_variants",
    "optional_variants",
    "role_taxonomy",
    "router_is_system_component",
    "dataset_strata",
    "robustness_suite",
    "pilot_plan",
    "main_study_plan",
    "dataset_record_requirements",
    "metric_registry",
    "model_as_judge_policy",
    "fair_comparison_policy",
    "statistical_plan",
    "privacy_and_ethics_policy",
    "threats_to_validity",
    "novelty",
    "change_control_policy",
)
HYPOTHESIS_IDS = tuple(f"H{number}" for number in range(7))
PRIMARY_VARIANT_IDS = (
    "V0_DETERMINISTIC",
    "V1_GENERIC",
    "V2_ORACLE_SPECIALIST",
    "V3_ROUTED",
    "V4_ALL_SPECIALISTS",
    "V5_ROUTED_VERIFIED",
)
OPTIONAL_VARIANT_IDS = ("V6_RANDOM_ROUTING",)
DATASET_STRATA = (
    "revenue_performance",
    "expense_cost_control",
    "invoice_payables",
    "cashflow_liquidity",
    "marketing_finance",
    "mixed_ambiguous",
)
PRIMARY_OUTCOMES = (
    "grounded report quality under candidate objective and blinded human measures",
    "unsupported numerical claim and contradiction rates",
    "routing reliability and unnecessary role activation",
    "recorded provider requests, tokens, cost, and latency",
    "routed-versus-all-role non-inferiority after the margin is resolved",
)
COMPARISON_REGIMES = (
    "primary operational comparison with natural variant call counts",
    "secondary budget-matched comparison reported separately",
)
PREREGISTRATION_STATISTICAL_PLAN = (
    "pilot paired descriptive differences, bootstrap confidence intervals, effect sizes, routing confusion matrices, failure summaries, metric distributions, and applicable inter-rater agreement",
    "main-study paired bootstrap confidence intervals, appropriate paired permutation or non-parametric tests, effect sizes, multiple-comparison correction, and justified non-inferiority analysis",
    "use mixed-effects modelling only when justified by the final repeated-measure structure",
    "report missingness, exclusions, denominators, failure handling, and comparison regimes explicitly",
)
PREREGISTRATION_EXCLUSIONS = (
    "records failing licence, consent, privacy, redaction, provenance, or quality-control eligibility",
    "engineering fixtures and annotation calibration records from comparative evaluation",
    "records that cannot remain inside their leakage-safe related group",
    "post-freeze replacement except through a documented versioned amendment",
)


def _strict(value: Any, name: str, fields: Sequence[str]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractValidationError(f"{name} must be an object")
    expected = set(fields)
    actual = set(value)
    if actual != expected:
        missing = sorted(expected - actual)
        unknown = sorted(actual - expected)
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if unknown:
            details.append("unknown " + ", ".join(unknown))
        raise ContractValidationError(
            f"{name} fields are invalid: " + "; ".join(details)
        )
    return value


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{name} cannot be blank")
    return value


def _strings(value: Any, name: str, *, allow_empty: bool = False) -> Tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractValidationError(f"{name} must be an ordered array")
    result = tuple(_text(item, name) for item in value)
    if not allow_empty and not result:
        raise ContractValidationError(f"{name} cannot be empty")
    return result


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType(
            {str(key): _freeze(item) for key, item in value.items()}
        )
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _validate_named_objects(
    values: Any,
    *,
    name: str,
    fields: Sequence[str],
    ids: Tuple[str, ...],
) -> None:
    if not isinstance(values, list) or not values:
        raise ContractValidationError(f"{name} must be a nonempty array")
    parsed_ids = []
    for item in values:
        raw = _strict(item, name, fields)
        parsed_ids.append(_text(raw["id"], f"{name}.id"))
        for key, value in raw.items():
            if key == "id" or isinstance(value, bool):
                continue
            _text(value, f"{name}.{key}")
    if tuple(parsed_ids) != ids:
        raise ContractValidationError(f"{name} identities changed")


@dataclass(frozen=True)
class ResearchProtocol:
    protocol_version: str
    status: str
    working_title: str
    research_question: str
    hypothesis_ids: Tuple[str, ...]
    primary_variant_ids: Tuple[str, ...]
    optional_variant_ids: Tuple[str, ...]
    dataset_strata: Tuple[str, ...]
    pilot_documents_total: int
    pilot_documents_per_stratum: int
    metric_registry_sha256: str
    semantic_sha256: str
    raw: Mapping[str, Any]


def protocol_from_dict(data: Any) -> ResearchProtocol:
    raw = _strict(data, "ResearchProtocol", PROTOCOL_FIELDS)
    version = _text(raw["protocol_version"], "protocol_version")
    status = _text(raw["status"], "status")
    if version != PROTOCOL_VERSION or status != PROTOCOL_STATUS:
        raise ContractValidationError(
            "unsupported research protocol version or status"
        )
    _validate_named_objects(
        raw["hypotheses"],
        name="hypotheses",
        fields=("id", "statement", "type"),
        ids=HYPOTHESIS_IDS,
    )
    _validate_named_objects(
        raw["primary_variants"],
        name="primary_variants",
        fields=(
            "id",
            "label",
            "generative_model_required",
            "description",
        ),
        ids=PRIMARY_VARIANT_IDS,
    )
    _validate_named_objects(
        raw["optional_variants"],
        name="optional_variants",
        fields=("id", "label", "optional", "seed_required", "description"),
        ids=OPTIONAL_VARIANT_IDS,
    )
    _validate_named_objects(
        raw["role_taxonomy"],
        name="role_taxonomy",
        fields=("id", "kind", "eligibility"),
        ids=(
            "financial_analyst",
            "risk_controls_analyst",
            "operations_analyst",
            "market_analyst",
            "evidence_verifier",
            "synthesis_agent",
        ),
    )
    if raw["router_is_system_component"] is not True:
        raise ContractValidationError(
            "protocol must retain the router as a system component"
        )
    strata = _strings(raw["dataset_strata"], "dataset_strata")
    if strata != DATASET_STRATA:
        raise ContractValidationError("protocol dataset strata changed")
    for name in (
        "robustness_suite",
        "dataset_record_requirements",
        "threats_to_validity",
    ):
        _strings(raw[name], name)

    pilot = _strict(
        raw["pilot_plan"],
        "pilot_plan",
        (
            "strata_count",
            "documents_per_stratum",
            "paired_documents_total",
            "purposes",
            "stochastic_replicates_minimum",
            "record_seed_and_provider_parameters",
            "duplicate_deterministic_runs",
        ),
    )
    if (
        pilot["strata_count"] != 6
        or pilot["documents_per_stratum"] != 10
        or pilot["paired_documents_total"] != 60
        or not isinstance(pilot["stochastic_replicates_minimum"], int)
        or pilot["stochastic_replicates_minimum"] < 3
        or pilot["record_seed_and_provider_parameters"] is not True
        or pilot["duplicate_deterministic_runs"] is not False
    ):
        raise ContractValidationError("protocol pilot design changed")
    _strings(pilot["purposes"], "pilot_plan.purposes")

    main = _strict(
        raw["main_study_plan"],
        "main_study_plan",
        (
            "sample_size_selection",
            "proposed_minimum_documents",
            "proposed_maximum_documents",
            "paired_evaluation_preferred",
            "final_number_requires_justification",
            "analysis_plan_fixed_before_headline_results",
        ),
    )
    if (
        main["sample_size_selection"] != "pilot_based_power_analysis"
        or main["proposed_minimum_documents"] != 180
        or main["proposed_maximum_documents"] != 300
        or main["paired_evaluation_preferred"] is not True
        or main["final_number_requires_justification"] is not True
        or main["analysis_plan_fixed_before_headline_results"] is not True
    ):
        raise ContractValidationError("protocol main-study design changed")

    metrics = _strict(
        raw["metric_registry"],
        "metric_registry",
        ("objective", "human_rubric", "operational", "consistency", "human_evaluation"),
    )
    for name, values in metrics.items():
        _strings(values, f"metric_registry.{name}")
    metric_bytes = json.dumps(
        metrics,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    metric_digest = hashlib.sha256(metric_bytes).hexdigest()

    comparison = _strict(
        raw["fair_comparison_policy"],
        "fair_comparison_policy",
        ("primary_operational", "secondary_budget_matched", "mixing_regimes_prohibited"),
    )
    _strict(
        comparison["primary_operational"],
        "fair_comparison_policy.primary_operational",
        (
            "same_provider_model_family",
            "fixed_model_parameters",
            "versioned_prompts",
            "same_source_document",
            "natural_variant_call_count",
            "measure_actual_tokens_cost_and_latency",
        ),
    )
    _strict(
        comparison["secondary_budget_matched"],
        "fair_comparison_policy.secondary_budget_matched",
        ("same_total_output_token_budget_where_possible", "purpose", "report_separately"),
    )
    if comparison["mixing_regimes_prohibited"] is not True:
        raise ContractValidationError("comparison regimes may not be mixed")

    statistics = _strict(
        raw["statistical_plan"],
        "statistical_plan",
        ("pilot", "main_study", "anti_complexity_rule"),
    )
    _strings(statistics["pilot"], "statistical_plan.pilot")
    _strings(statistics["main_study"], "statistical_plan.main_study")
    _text(statistics["anti_complexity_rule"], "anti_complexity_rule")
    _strict(
        raw["privacy_and_ethics_policy"],
        "privacy_and_ethics_policy",
        (
            "private_documents",
            "synthetic_data",
            "public_data",
            "credentials",
            "human_review",
            "prompt_injection",
        ),
    )
    novelty = _strict(
        raw["novelty"],
        "novelty",
        ("status", "approved_wording", "prohibited_until_review"),
    )
    if novelty["status"] != "unverified":
        raise ContractValidationError("protocol novelty status changed")
    _strings(novelty["approved_wording"], "novelty.approved_wording")
    _strings(novelty["prohibited_until_review"], "novelty.prohibited_until_review")
    _strict(
        raw["change_control_policy"],
        "change_control_policy",
        ("before_pilot", "after_pilot_before_main", "after_main_study_start", "result_claims"),
    )
    _text(raw["working_title"], "working_title")
    question = _text(raw["research_question"], "research_question")
    _text(raw["model_as_judge_policy"], "model_as_judge_policy")

    semantic_digest = canonical_sha256(raw)
    if semantic_digest != SUPPORTED_PROTOCOL_SEMANTIC_DIGESTS[version]:
        raise ContractValidationError(
            "unsupported protocol semantic identity for version 0.1.0"
        )
    return ResearchProtocol(
        protocol_version=version,
        status=status,
        working_title=raw["working_title"],
        research_question=question,
        hypothesis_ids=HYPOTHESIS_IDS,
        primary_variant_ids=PRIMARY_VARIANT_IDS,
        optional_variant_ids=OPTIONAL_VARIANT_IDS,
        dataset_strata=strata,
        pilot_documents_total=pilot["paired_documents_total"],
        pilot_documents_per_stratum=pilot["documents_per_stratum"],
        metric_registry_sha256=metric_digest,
        semantic_sha256=semantic_digest,
        raw=_freeze(raw),
    )


def validate_preregistration_protocol_alignment(
    snapshot: PreregistrationSnapshot,
    protocol: ResearchProtocol,
) -> None:
    checks = (
        (
            snapshot.protocol_version == protocol.protocol_version,
            "protocol version",
        ),
        (
            snapshot.protocol_semantic_sha256 == protocol.semantic_sha256,
            "protocol semantic digest",
        ),
        (
            snapshot.research_question == protocol.research_question,
            "research question",
        ),
        (snapshot.hypotheses == protocol.hypothesis_ids, "hypotheses"),
        (
            snapshot.primary_variants == protocol.primary_variant_ids,
            "primary variants",
        ),
        (
            snapshot.optional_variants == protocol.optional_variant_ids,
            "optional variants",
        ),
        (
            snapshot.primary_outcomes == PRIMARY_OUTCOMES,
            "primary outcomes",
        ),
        (
            snapshot.comparison_regimes == COMPARISON_REGIMES,
            "comparison regimes",
        ),
        (
            snapshot.pilot_documents_total
            == protocol.pilot_documents_total,
            "pilot total",
        ),
        (
            snapshot.pilot_documents_per_stratum
            == protocol.pilot_documents_per_stratum,
            "pilot per-stratum count",
        ),
        (
            snapshot.statistical_plan == PREREGISTRATION_STATISTICAL_PLAN,
            "analysis strategy",
        ),
        (
            snapshot.exclusions == PREREGISTRATION_EXCLUSIONS,
            "exclusion rules",
        ),
        (
            snapshot.metric_registry_sha256
            == protocol.metric_registry_sha256,
            "metric registry",
        ),
    )
    for valid, label in checks:
        if not valid:
            raise ContractValidationError(
                f"preregistration {label} does not match bound protocol meaning"
            )
