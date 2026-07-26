import copy
import json
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import pytest

from finflow_core.contracts import (
    ContractValidationError,
    EvidenceLocator,
    run_manifest_from_dict,
    run_manifest_from_json,
    run_manifest_to_json,
)
from finflow_core.enums import (
    ClaimKind,
    DataClassification,
    EvidenceKind,
    FactKind,
    FailureSeverity,
    MetricFamily,
    PipelineStage,
    RoleKey,
    RunStatus,
    RunVariant,
    VerificationVerdict,
)


FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "research"
    / "minimal_run_manifest.json"
)


def fixture_data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def failure(*, fatal=False):
    return {
        "stage": "provider_request",
        "error_code": "PROVIDER_TIMEOUT",
        "redacted_message": "Synthetic timeout.",
        "severity": "critical" if fatal else "warning",
        "retryable": True,
        "fatal": fatal,
        "role": "financial_analyst",
        "provider": "fictional-provider",
        "timestamp": "2026-07-26T06:00:00+00:00",
        "artefact_reference": None,
    }


def deterministic_data():
    data = fixture_data()
    data.update(
        {
            "variant": "V0_DETERMINISTIC",
            "seed": None,
            "routing_decision": None,
            "role_executions": [],
            "atomic_claims": [],
            "verification_results": [],
            "model_configurations": [],
            "prompt_references": [],
        }
    )
    return data


@pytest.mark.parametrize(
    ("enum_type", "expected"),
    [
        (
            RunVariant,
            {
                "V0_DETERMINISTIC",
                "V1_GENERIC",
                "V2_ORACLE_SPECIALIST",
                "V3_ROUTED",
                "V4_ALL_SPECIALISTS",
                "V5_ROUTED_VERIFIED",
                "V6_RANDOM_ROUTING",
            },
        ),
        (
            RunStatus,
            {
                "queued",
                "running",
                "partial_success",
                "succeeded",
                "failed",
                "cancelled",
            },
        ),
        (
            PipelineStage,
            {
                "ingestion",
                "validation",
                "parsing",
                "fact_extraction",
                "evidence_mapping",
                "routing",
                "provider_request",
                "role_execution",
                "verification",
                "synthesis",
                "metric_computation",
                "persistence",
                "api_serialisation",
                "frontend_presentation",
            },
        ),
        (EvidenceKind, {"text", "table", "cell", "calculation", "metadata"}),
        (
            FactKind,
            {"monetary", "percentage", "count", "date", "text", "calculated"},
        ),
        (
            ClaimKind,
            {"observation", "calculation", "interpretation", "risk", "recommendation"},
        ),
        (
            VerificationVerdict,
            {"supported", "unsupported", "contradicted", "unverifiable"},
        ),
        (FailureSeverity, {"info", "warning", "error", "critical"}),
        (
            DataClassification,
            {"public", "synthetic", "private_consented", "restricted"},
        ),
        (
            RoleKey,
            {
                "financial_analyst",
                "risk_controls_analyst",
                "operations_analyst",
                "market_analyst",
                "evidence_verifier",
                "synthesis_agent",
            },
        ),
        (
            MetricFamily,
            {
                "objective",
                "human_rubric",
                "operational",
                "consistency",
                "human_evaluation",
            },
        ),
    ],
)
def test_enum_registry_is_complete(enum_type, expected):
    assert {item.value for item in enum_type} == expected


def test_valid_minimal_deterministic_run():
    manifest = run_manifest_from_dict(deterministic_data())

    assert manifest.variant is RunVariant.V0_DETERMINISTIC
    assert manifest.model_configurations == ()
    assert manifest.routing_decision is None


def test_valid_llm_run_and_synthetic_fixture():
    manifest = run_manifest_from_dict(fixture_data())

    assert manifest.variant is RunVariant.V5_ROUTED_VERIFIED
    assert manifest.document.synthetic is True
    assert manifest.verification_results
    assert manifest.role_executions[0].provider_usage.actual_cost is None


def test_valid_partial_success_run_preserves_failure():
    data = fixture_data()
    data["final_status"] = "partial_success"
    data["failures"] = [failure()]

    manifest = run_manifest_from_dict(data)

    assert manifest.final_status is RunStatus.PARTIAL_SUCCESS
    assert len(manifest.failures) == 1


def test_valid_failed_run_requires_and_preserves_fatal_failure():
    data = deterministic_data()
    data["final_status"] = "failed"
    data["failures"] = [failure(fatal=True)]

    manifest = run_manifest_from_dict(data)

    assert manifest.final_status is RunStatus.FAILED
    assert manifest.failures[0].fatal is True


@pytest.mark.parametrize(
    "mutator",
    [
        lambda data: data["document"].update({"sha256": "not-a-sha"}),
        lambda data: data.update({"run_id": "  "}),
        lambda data: data["evidence_spans"][0].update({"confidence": 1.01}),
        lambda data: data["evidence_spans"][0]["locator"].update(
            {
                "page_number": None,
                "row_index": None,
                "column_name": None,
                "character_start": None,
                "character_end": None,
                "table_reference": None,
                "cell_reference": None,
            }
        ),
        lambda data: data["verification_results"][0].update(
            {"cited_evidence_ids": []}
        ),
        lambda data: data["role_executions"][0]["provider_usage"].update(
            {"input_tokens": -1}
        ),
        lambda data: data["role_executions"][0]["provider_usage"].update(
            {"total_tokens": 999}
        ),
        lambda data: data["role_executions"][0]["provider_usage"].update(
            {"actual_cost": "0.25", "billing_currency": None}
        ),
        lambda data: data.update({"started_at": "2026-07-26T06:00:00"}),
        lambda data: data.update(
            {
                "started_at": "2026-07-26T06:00:02+00:00",
                "ended_at": "2026-07-26T06:00:01+00:00",
            }
        ),
    ],
)
def test_invalid_local_contract_values_are_rejected(mutator):
    data = fixture_data()
    mutator(data)

    with pytest.raises(ContractValidationError):
        run_manifest_from_dict(data)


def test_random_routing_without_seed_is_rejected():
    data = fixture_data()
    data["variant"] = "V6_RANDOM_ROUTING"
    data["seed"] = None
    data["routing_decision"].update(
        {
            "oracle_routing": False,
            "random_routing": True,
            "random_seed": None,
        }
    )

    with pytest.raises(ContractValidationError, match="seed"):
        run_manifest_from_dict(data)


def test_oracle_variant_without_oracle_marker_is_rejected():
    data = fixture_data()
    data["variant"] = "V2_ORACLE_SPECIALIST"

    with pytest.raises(ContractValidationError, match="oracle_routing"):
        run_manifest_from_dict(data)


def test_unknown_cost_remains_null_instead_of_becoming_zero():
    manifest = run_manifest_from_dict(fixture_data())

    usage = manifest.role_executions[0].provider_usage
    assert usage is not None
    assert usage.actual_cost is None
    assert usage.billing_currency is None
    assert json.loads(run_manifest_to_json(manifest))["role_executions"][0][
        "provider_usage"
    ]["actual_cost"] is None


def test_succeeded_run_cannot_contain_fatal_failure():
    data = fixture_data()
    data["failures"] = [failure(fatal=True)]

    with pytest.raises(ContractValidationError, match="succeeded run"):
        run_manifest_from_dict(data)


def test_failed_run_without_fatal_failure_is_rejected():
    data = deterministic_data()
    data["final_status"] = "failed"
    data["failures"] = [failure()]

    with pytest.raises(ContractValidationError, match="fatal failure"):
        run_manifest_from_dict(data)


def test_decimal_precision_survives_deterministic_round_trip():
    manifest = run_manifest_from_dict(fixture_data())
    numeric_value = manifest.facts[0].numeric_value

    assert numeric_value == Decimal("1234.567890123456789")
    rebuilt = run_manifest_from_json(run_manifest_to_json(manifest))
    assert rebuilt.facts[0].numeric_value == numeric_value
    assert rebuilt.metric_results[0].value == Decimal("1.000000000000000000")


def test_json_serialisation_is_deterministic_and_round_trips():
    manifest = run_manifest_from_dict(fixture_data())

    first = run_manifest_to_json(manifest)
    second = run_manifest_to_json(manifest)

    assert first == second
    assert run_manifest_from_json(first) == manifest


def test_deserialisation_rejects_unknown_fields_and_enum_values():
    unknown = fixture_data()
    unknown["unexpected"] = "silently accepting this would be unsafe"
    invalid_enum = fixture_data()
    invalid_enum["variant"] = "V7_IMAGINARY"

    with pytest.raises(ContractValidationError, match="unknown fields"):
        run_manifest_from_dict(unknown)
    with pytest.raises(ContractValidationError, match="invalid RunVariant"):
        run_manifest_from_dict(invalid_enum)


def test_contracts_are_frozen_and_defaults_are_not_mutable():
    manifest = run_manifest_from_dict(fixture_data())

    with pytest.raises(FrozenInstanceError):
        manifest.run_id = "mutated"
    assert isinstance(manifest.reproducibility_warnings, tuple)
    assert isinstance(manifest.evidence_spans[0].warnings, tuple)


def test_evidence_locator_page_and_character_invariants():
    with pytest.raises(ContractValidationError, match="page_number"):
        EvidenceLocator(0, None, None, None, None, None, None)
    with pytest.raises(ContractValidationError, match="cannot precede"):
        EvidenceLocator(None, None, None, 9, 8, None, None)
