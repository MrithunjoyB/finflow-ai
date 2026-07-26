import json
import hashlib
from pathlib import Path

from finflow_core.enums import MetricFamily, RoleKey, RunVariant


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = json.loads((ROOT / "research/protocol.json").read_text(encoding="utf-8"))


def test_protocol_identity_and_pre_registration_status():
    assert PROTOCOL["protocol_version"] == "0.1.0"
    assert PROTOCOL["status"] == "draft_pre_registration"
    assert (
        PROTOCOL["working_title"]
        == "FinFlow: Evidence-Grounded, Cost-Aware Routing for Financial Document Analysis"
    )
    assert PROTOCOL["research_question"].endswith(
        "and all-role execution?"
    )


def test_protocol_variants_match_run_variant_enum_and_v6_is_optional():
    primary = PROTOCOL["primary_variants"]
    optional = PROTOCOL["optional_variants"]
    recorded_ids = {item["id"] for item in primary + optional}

    assert recorded_ids == {item.value for item in RunVariant}
    assert [item["id"] for item in primary] == [
        "V0_DETERMINISTIC",
        "V1_GENERIC",
        "V2_ORACLE_SPECIALIST",
        "V3_ROUTED",
        "V4_ALL_SPECIALISTS",
        "V5_ROUTED_VERIFIED",
    ]
    assert optional == [
        {
            "id": "V6_RANDOM_ROUTING",
            "label": "Random routing negative control",
            "optional": True,
            "seed_required": True,
            "description": "Randomly select a role set under a recorded seed when experimental budget permits.",
        }
    ]


def test_research_roles_match_role_enum_and_market_role_is_conditional():
    roles = PROTOCOL["role_taxonomy"]

    assert {item["id"] for item in roles} == {item.value for item in RoleKey}
    market = next(item for item in roles if item["id"] == "market_analyst")
    assert "marketing_finance" in market["eligibility"]
    assert PROTOCOL["router_is_system_component"] is True


def test_six_primary_strata_and_separate_robustness_suite():
    strata = PROTOCOL["dataset_strata"]
    robustness = PROTOCOL["robustness_suite"]

    assert strata == [
        "revenue_performance",
        "expense_cost_control",
        "invoice_payables",
        "cashflow_liquidity",
        "marketing_finance",
        "mixed_ambiguous",
    ]
    assert len(strata) == 6
    assert set(strata).isdisjoint(robustness)
    assert "prompt_injection_attempts" in robustness


def test_pilot_total_and_power_driven_main_study_range():
    pilot = PROTOCOL["pilot_plan"]
    main = PROTOCOL["main_study_plan"]

    assert pilot["strata_count"] * pilot["documents_per_stratum"] == 60
    assert pilot["paired_documents_total"] == 60
    assert pilot["stochastic_replicates_minimum"] >= 3
    assert main["sample_size_selection"] == "pilot_based_power_analysis"
    assert (
        main["proposed_minimum_documents"],
        main["proposed_maximum_documents"],
    ) == (180, 300)
    assert main["final_number_requires_justification"] is True


def test_metric_registry_matches_metric_families():
    registry = PROTOCOL["metric_registry"]

    assert set(registry) == {family.value for family in MetricFamily}
    assert "unsupported_claim_rate" in registry["objective"]
    assert "actual_recorded_api_cost" in registry["operational"]
    assert "inter_rater_agreement" in registry["human_evaluation"]


def test_hypotheses_are_complete_and_not_recorded_as_results():
    hypotheses = PROTOCOL["hypotheses"]

    assert [item["id"] for item in hypotheses] == [
        "H0",
        "H1",
        "H2",
        "H3",
        "H4",
        "H5",
        "H6",
    ]
    assert all(item["type"] != "result" for item in hypotheses)


def test_comparison_statistical_and_novelty_controls_are_explicit():
    comparison = PROTOCOL["fair_comparison_policy"]
    statistics = PROTOCOL["statistical_plan"]

    assert comparison["mixing_regimes_prohibited"] is True
    assert comparison["primary_operational"][
        "measure_actual_tokens_cost_and_latency"
    ] is True
    assert comparison["secondary_budget_matched"]["report_separately"] is True
    assert "bootstrap confidence intervals" in statistics["pilot"]
    assert any("non-inferiority" in item for item in statistics["main_study"])
    assert PROTOCOL["novelty"]["status"] == "unverified"
    assert "state-of-the-art" in PROTOCOL["novelty"]["prohibited_until_review"]


def test_dataset_privacy_and_change_control_requirements_are_present():
    requirements = set(PROTOCOL["dataset_record_requirements"])
    policy = PROTOCOL["privacy_and_ethics_policy"]
    change_control = PROTOCOL["change_control_policy"]

    assert {
        "document_sha256",
        "source_and_licence",
        "canonical_structured_facts",
        "evidence_spans",
        "annotator_or_generation_provenance",
    }.issubset(requirements)
    assert "documented consent" in policy["private_documents"]
    assert "referenced immutable result artefact" in change_control["result_claims"]


def test_phase1b_freeze_preserves_protocol_identity_without_amendment():
    freeze = json.loads(
        (ROOT / "research/phase1b-protocol-freeze.json").read_text(encoding="utf-8")
    )
    protocol_bytes = (ROOT / "research/protocol.json").read_bytes()

    assert freeze["protocol_version"] == PROTOCOL["protocol_version"] == "0.1.0"
    assert freeze["protocol_status"] == "draft_pre_registration"
    assert freeze["decision"] == "frozen_for_phase1b_engineering_validation"
    assert freeze["material_amendment_required"] is False
    assert freeze["protocol_sha256"] == hashlib.sha256(protocol_bytes).hexdigest()
