"""Generate the deterministic Phase 1D-A engineering-only readiness fixture."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from finflow_core.dataset_contracts import (
    annotation_bundle_from_dict,
    dataset_contract_to_dict,
    governance_registry_from_dict,
    split_policy_from_dict,
)
from finflow_core.text_normalization import normalised_text_sha256
from finflow_experiments.leakage import audit_leakage
from finflow_experiments.splits import (
    plan_split,
    split_plan_to_dict,
)


OUTPUT = Path(__file__).resolve().parent / "valid_bundle"
EVALUATED_AT = "2026-07-26T12:00:00+00:00"


def _write(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _relative(path: Path) -> str:
    return os.path.relpath(path, OUTPUT)


def _workflow_transition(
    before: str,
    after: str,
    timestamp: str,
) -> dict:
    return {
        "from_state": before,
        "to_state": after,
        "reason": f"engineering fixture records the {before} to {after} gate",
        "actor_id": "fixture-data-steward",
        "reviewer_id": "fixture-governance-reviewer",
        "timestamp": timestamp,
        "policy_version": "2.0.0",
        "supporting_artifact_reference": "fixture:phase1d-a-valid-bundle",
        "amendment_id": None,
    }


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    screening_text = (
        "Fictional engineering-only company reports USD 100 revenue and "
        "explicitly makes no real-world financial claim."
    )
    workflow = [
        "candidate",
        "privacy_reviewed",
        "eligible",
        "assigned",
        "independently_annotated",
        "quality_checked",
        "frozen",
    ]
    transition_times = [
        "2026-07-26T01:00:00+00:00",
        "2026-07-26T02:00:00+00:00",
        "2026-07-26T03:00:00+00:00",
        "2026-07-26T04:00:00+00:00",
        "2026-07-26T05:00:00+00:00",
        "2026-07-26T06:00:00+00:00",
    ]
    registry_payload = {
        "schema_version": "2.0.0",
        "dataset_name": "phase1d-a-synthetic-freeze-simulation",
        "dataset_version": "1.0.0",
        "status": "frozen",
        "lifecycle_classes": ["main_benchmark"],
        "created_at": "2026-07-26T00:00:00+00:00",
        "intended_uses": [
            "exercise Phase 1D-A cross-artifact controls with fictional metadata"
        ],
        "prohibited_uses": [
            "pilot or main-study evidence",
            "research result claims",
            "production financial decisions",
        ],
        "maintainer_role": "FinFlow test fixture steward",
        "annotation_process": "Two fictional blind independent annotations.",
        "adjudication_process": "No material disagreement in this fixture.",
        "retention_policy": "Retain with engineering tests; no real data exists.",
        "access_restrictions": ["engineering tests only"],
        "redistribution_restrictions": [
            "must remain labelled as fictional engineering metadata"
        ],
        "limitations": [
            "structural readiness does not admit this fixture as benchmark evidence"
        ],
        "known_biases": ["authored to cover the successful validation path"],
        "unresolved_fields": [],
        "version_history": [
            "1.0.0: Phase 1D-A engineering-only freeze simulation"
        ],
        "records": [
            {
                "candidate_id": "phase1d-a-ready-001",
                "lifecycle_class": "main_benchmark",
                "origin_lifecycle_class": "main_benchmark",
                "proposed_stratum": "revenue_performance",
                "source_provenance": {
                    "source_id": "source-phase1d-a-ready-001",
                    "source_type": "project_generated_synthetic",
                    "source_title": "Phase 1D-A fictional readiness record",
                    "source_organisation": "FinFlow engineering tests",
                    "source_reference": "fixture:phase1d-a-ready-001",
                    "acquisition_date": "2026-07-26",
                    "source_version": "1",
                    "licence_identifier": None,
                    "licence_reference": None,
                    "ownership_status": "project_generated",
                    "provenance_notes": "Fictional metadata generated solely for validation.",
                    "source_fingerprint": "1" * 64,
                    "reviewer_id": "fixture-source-reviewer",
                    "reviewed_at": "2026-07-26T00:30:00+00:00",
                    "project_generated_synthetic": True,
                    "source_family_id": "fixture-source-family-ready",
                    "permission_to_analyse": True,
                    "permission_to_redistribute": True,
                    "permission_to_publish_annotations": True,
                    "derivative_work_status": "engineering fixture only",
                    "citation_requirement": "label as a fictional FinFlow fixture",
                },
                "consent_record": {
                    "consent_required": False,
                    "consent_status": "not_required",
                    "consent_scope": "project-generated fictional metadata",
                    "consent_authority": "FinFlow engineering test policy",
                    "permitted_research_uses": [],
                    "prohibited_uses": ["represent as real financial evidence"],
                    "expiration_date": None,
                    "evidence_reference": None,
                    "reviewer_id": "fixture-consent-reviewer",
                    "reviewed_at": "2026-07-26T00:30:00+00:00",
                },
                "privacy_review": {
                    "data_classification": "synthetic",
                    "pii_presence": "none",
                    "sensitive_financial_information_presence": "none",
                    "redaction_required": False,
                    "redaction_status": "not_required",
                    "provider_processing_permission": False,
                    "retention_policy": "retain with engineering tests",
                    "deletion_deadline": None,
                    "reviewer_id": "fixture-privacy-reviewer",
                    "decision": "approved",
                    "rationale": "No real person, entity, or financial record exists.",
                    "reviewed_at": "2026-07-26T00:45:00+00:00",
                    "screening_flags": [],
                    "human_review_completed": False,
                    "approved_exception": None,
                },
                "document_fingerprint": "2" * 64,
                "normalised_text_fingerprint": normalised_text_sha256(
                    screening_text
                ),
                "entity_group_id": "fixture-entity-ready",
                "template_family_id": "fixture-template-ready",
                "underlying_record_id": "fixture-underlying-ready",
                "generator_family_id": "phase1d-a-generator",
                "translation_group_id": "fixture-original-language",
                "reporting_period": "fictional-2026-Q1",
                "language": "en",
                "media_type": "text/plain",
                "screening_text": screening_text,
                "eligibility_status": "eligible",
                "exclusion_reasons": [],
                "acquisition_status": "acquired",
                "annotation_status": "frozen",
                "adjudication_status": "not_required",
                "split_eligibility": True,
                "workflow_state": "frozen",
                "workflow_history": workflow,
                "lifecycle_transitions": [],
                "workflow_transition_records": [
                    _workflow_transition(before, after, timestamp)
                    for before, after, timestamp in zip(
                        workflow,
                        workflow[1:],
                        transition_times,
                    )
                ],
                "unresolved_grouping_fields": [],
            }
        ],
    }
    registry = governance_registry_from_dict(registry_payload)
    registry_path = OUTPUT / "registry.json"
    _write(registry_path, registry_payload)

    evidence = {
        "evidence_id": "evidence-ready-revenue",
        "document_id": "phase1d-a-ready-001",
        "source_reference": "fixture:phase1d-a-ready-001",
        "locator": "sentence 1",
        "source_excerpt": "Fictional company reports USD 100 revenue.",
        "verification_method": "human_fixture_review",
        "verified_by": "fixture-annotator",
    }
    fact = {
        "fact_id": "fact-ready-revenue",
        "fact_type": "monetary",
        "label": "fictional revenue",
        "raw_value": "USD 100",
        "numeric_value": "100",
        "unit": None,
        "currency": "USD",
        "period_or_date": "fictional-2026-Q1",
        "evidence_ids": ["evidence-ready-revenue"],
        "derivation_formula": None,
        "source_fact_ids": [],
        "verification_method": "human_fixture_review",
    }
    warning = {
        "warning_id": "warning-fixture-only",
        "condition": "The record is fictional engineering metadata.",
        "severity": "warning",
        "evidence_ids": ["evidence-ready-revenue"],
    }
    boundary = {
        "reference_id": "boundary-no-real-world-claim",
        "description": "Do not infer a real entity or financial outcome.",
        "evidence_ids": ["evidence-ready-revenue"],
        "fact_ids": ["fact-ready-revenue"],
        "calculation_ids": [],
    }
    assignments = []
    annotations = []
    for suffix, annotator in (("a", "fixture-annotator-a"), ("b", "fixture-annotator-b")):
        assignment_id = f"assignment-ready-{suffix}"
        assignments.append(
            {
                "assignment_id": assignment_id,
                "record_id": "phase1d-a-ready-001",
                "annotation_schema_version": "2.0.0",
                "annotator_id": annotator,
                "assigned_at": "2026-07-26T04:00:00+00:00",
                "completed_at": "2026-07-26T05:00:00+00:00",
                "blind": True,
                "annotation_status": "frozen",
                "quality_control_flags": [],
            }
        )
        annotation_evidence = deepcopy(evidence)
        annotation_evidence["verified_by"] = annotator
        annotations.append(
            {
                "annotation_id": f"annotation-ready-{suffix}",
                "assignment_id": assignment_id,
                "record_id": "phase1d-a-ready-001",
                "annotation_schema_version": "2.0.0",
                "annotator_id": annotator,
                "task_stratum": "revenue_performance",
                "document_type": "fictional_summary",
                "canonical_facts": [deepcopy(fact)],
                "evidence_references": [annotation_evidence],
                "expected_calculations": [],
                "expected_warnings": [deepcopy(warning)],
                "material_risks": [],
                "ambiguity_notes": [],
                "prohibited_unsupported_conclusions": [
                    "do not infer a real company or result"
                ],
                "acceptable_response_variations": ["USD 100", "USD 100.00"],
                "annotation_confidence": "1",
                "reviewer_notes": ["engineering fixture only"],
                "source_verified": True,
                "completed_at": "2026-07-26T05:00:00+00:00",
                "material_risk_references": [],
                "unsupported_conclusion_boundaries": [deepcopy(boundary)],
            }
        )
    gold_evidence = deepcopy(evidence)
    gold_evidence["verified_by"] = "fixture-quality-reviewer"
    gold = {
        "record_id": "phase1d-a-ready-001",
        "task_stratum": "revenue_performance",
        "canonical_facts": [deepcopy(fact)],
        "evidence_references": [gold_evidence],
        "expected_calculations": [],
        "expected_warnings": [deepcopy(warning)],
        "material_risks": [],
        "acceptable_answer_boundaries": [
            "state only the fictional USD 100 value"
        ],
        "prohibited_unsupported_conclusions": [
            "do not infer a real company or result"
        ],
        "ambiguity_notes": [],
        "annotation_version": "2.0.0",
        "annotator_ids": ["fixture-annotator-a", "fixture-annotator-b"],
        "adjudication_status": "not_required",
        "final_adjudicator_id": None,
        "agreement_metrics": [
            {
                "metric": "exact_agreement",
                "applicable_field": "material_fields",
                "sample_count": 1,
                "value": "1",
                "exclusions": [],
                "warnings": [],
                "calculation_version": "2.0.0",
            }
        ],
        "finalisation_timestamp": "2026-07-26T06:00:00+00:00",
        "quality_checked": True,
        "adjudication_rationale": None,
        "material_risk_references": [],
        "unsupported_conclusion_boundaries": [deepcopy(boundary)],
    }
    bundle_payload = {
        "schema_version": "2.0.0",
        "bundle_id": "phase1d-a-ready-bundle",
        "lifecycle_class": "main_benchmark",
        "assignments": assignments,
        "annotations": annotations,
        "adjudications": [],
        "gold_annotations": [gold],
    }
    bundle = annotation_bundle_from_dict(bundle_payload)
    bundle_path = OUTPUT / "annotation-bundle.json"
    _write(bundle_path, bundle_payload)
    assignments_path = OUTPUT / "annotation-assignments.json"
    _write(
        assignments_path,
        {
            "schema_version": "2.0.0",
            "assignments": dataset_contract_to_dict(bundle.assignments),
        },
    )
    adjudications_path = OUTPUT / "adjudications.json"
    _write(
        adjudications_path,
        {
            "schema_version": "2.0.0",
            "adjudications": dataset_contract_to_dict(bundle.adjudications),
        },
    )
    gold_path = OUTPUT / "gold-records.json"
    _write(
        gold_path,
        {
            "schema_version": "2.0.0",
            "gold_records": dataset_contract_to_dict(bundle.gold_annotations),
        },
    )
    agreement_path = OUTPUT / "agreement-report.json"
    _write(
        agreement_path,
        {
            "schema_version": "2.0.0",
            "bundle_id": bundle.bundle_id,
            "annotation_bundle_sha256": _sha(bundle_path),
            "covered_record_ids": ["phase1d-a-ready-001"],
            "metric_count": 1,
            "calibration_only": False,
        },
    )

    split_policy_payload = {
        "policy_version": "2.0.0",
        "allowed_lifecycle_classes": ["main_benchmark"],
        "split_allocations": [
            {
                "split_label": "fixture_protected",
                "proportion": None,
                "fixed_count": 1,
                "protected_holdout": True,
                "final_evaluation": False,
            }
        ],
        "balancing_fields": [
            "stratum",
            "media_type",
            "source_type",
            "data_classification",
            "entity_group",
            "template_family",
        ],
        "grouping_fields": [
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
        ],
        "random_seed": 104729,
        "deterministic_algorithm_version": "2.0.0",
        "protected_holdout_rules": [
            "Engineering-only fixture verifies protected assignment controls."
        ],
        "leakage_threshold": "0.80",
        "amendment_process": "Version and document any protected reassignment.",
        "amendment_id": None,
        "field_registry_version": "2.0.0",
        "balance_tolerance": "0",
        "required_pilot_strata": [],
        "amendment_reason": None,
        "amendment_reviewer_id": None,
        "amendment_timestamp": None,
        "previous_assignment_sha256": None,
    }
    split_policy = split_policy_from_dict(split_policy_payload)
    split_policy_path = OUTPUT / "split-policy.json"
    _write(split_policy_path, split_policy_payload)
    split_assignments, split_report = plan_split(registry, split_policy)
    split_assignments_path = OUTPUT / "split-assignments.json"
    _write(
        split_assignments_path,
        split_plan_to_dict(split_assignments, split_report),
    )
    leakage = audit_leakage(
        registry,
        split_assignments,
        near_duplicate_threshold=split_policy.leakage_threshold,
        executed_at=datetime.fromisoformat(EVALUATED_AT),
    )
    leakage_path = OUTPUT / "leakage-audit.json"
    _write(leakage_path, dataset_contract_to_dict(leakage))

    canonical = ROOT / "research" / "dataset-governance"
    preregistration = json.loads(
        (canonical / "preregistration-candidate.json").read_text(
            encoding="utf-8"
        )
    )
    preregistration["split_policy_reference"] = (
        "tests/fixtures/research/phase1d_a/valid_bundle/split-policy.json"
    )
    preregistration["split_policy_sha256"] = _sha(split_policy_path)
    preregistration_path = OUTPUT / "preregistration-candidate.json"
    _write(preregistration_path, preregistration)

    external_artifacts = {
        "lifecycle_policy": canonical / "lifecycle-policy.json",
        "privacy_policy": canonical / "privacy-policy.json",
        "licence_policy": canonical / "licence-policy.json",
        "annotation_schema": canonical / "annotation-schema.json",
        "governance_amendment": (
            canonical
            / "amendments"
            / "phase1d-a-governance-hardening.json"
        ),
        "protocol": ROOT / "research" / "protocol.json",
    }
    local_artifacts = {
        "governance_registry": registry_path,
        "annotation_assignments": assignments_path,
        "annotation_bundle": bundle_path,
        "adjudications": adjudications_path,
        "gold_records": gold_path,
        "agreement_report": agreement_path,
        "split_policy": split_policy_path,
        "split_assignments": split_assignments_path,
        "leakage_audit": leakage_path,
        "preregistration": preregistration_path,
    }
    all_artifacts = {**external_artifacts, **local_artifacts}
    manifest = {
        "schema_version": "1.0.0",
        "target_dataset_id": registry.dataset_name,
        "target_dataset_version": registry.dataset_version,
        "target_lifecycle": "main_benchmark",
        "target_use": "main_benchmark_evaluation",
        "evaluation_timestamp": EVALUATED_AT,
        "engineering_test_only": True,
        "artifacts": {
            name: {
                "path": _relative(path),
                "sha256": _sha(path),
            }
            for name, path in sorted(all_artifacts.items())
        },
    }
    _write(OUTPUT / "freeze-readiness-manifest.json", manifest)


if __name__ == "__main__":
    main()
