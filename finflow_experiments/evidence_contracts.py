"""Strict semantic contracts for freeze-readiness supporting evidence."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    AgreementMetric,
    DatasetSplitAssignment,
    DatasetSplitPolicy,
    GovernanceRegistry,
    LifecycleClass,
    SUPPORTED_BALANCING_FIELDS,
    SUPPORTED_GROUPING_FIELDS,
    WorkflowState,
    dataset_contract_to_dict,
    split_assignment_from_dict,
)


POLICY_VERSION = "3.0.0"
FIELD_REGISTRY_VERSION = "3.0.0"
AGREEMENT_REPORT_VERSION = "2.0.0"
LINEAGE_VERSION = "1.0.0"
AMENDMENT_VERSION = "1.0.0"
SUPPORTED_POLICY_SEMANTICS = {
    "lifecycle": "ba60d3f6cb0634169ce711a3f9fcbf0051a07d4fc04056cb416668e81527caa8",
    "privacy": "da050d4cca187e806d45b4af8bd182f3d0ea3ec8cddb3a1708865234496fa2ac",
    "licence": "1549ce15a8e2681ad704a00df6ca1f22bfc1dc484a2b5896b7c847488dda306f",
    "annotation": "b39722faec08e04a76e309b7affba6b59f777e308fcb3be8404770896926ea53",
}
SUPPORTED_FIELD_REGISTRY_SEMANTICS = (
    "e47318ab5ce5bd05259afcd9b7e5d67bf5f01b9ec77da02eff1cd2c8fdbf1df7"
)
SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
AMENDMENT_PREVIOUS_VERSIONS = {
    "governance_schema": "2.0.0",
    "lifecycle_policy": "2.0.0",
    "privacy_policy": "2.0.0",
    "licence_policy": "2.0.0",
    "annotation_schema": "2.0.0",
    "split_policy": "2.0.0",
    "split_field_registry": "version_string_only",
    "freeze_manifest": "1.0.0",
    "readiness_report": "1.0.0",
}
AMENDMENT_NEW_VERSIONS = {
    "governance_schema": "3.0.0",
    "lifecycle_policy": "3.0.0",
    "privacy_policy": "3.0.0",
    "licence_policy": "3.0.0",
    "annotation_schema": "3.0.0",
    "split_policy": "3.0.0",
    "split_field_registry": "3.0.0",
    "freeze_manifest": "2.0.0",
    "readiness_report": "2.0.0",
}
PHASE1D_A2_AMENDMENT_PREVIOUS_VERSIONS = {
    **AMENDMENT_NEW_VERSIONS,
    "processing_rights": "absent",
    "prior_verified_state": "self_asserted_assignment_only",
    "protocol_semantics": "raw_mapping_version_only",
}
PHASE1D_A2_AMENDMENT_NEW_VERSIONS = {
    **{
        key: value
        for key, value in AMENDMENT_NEW_VERSIONS.items()
        if key not in ("split_policy", "freeze_manifest", "readiness_report")
    },
    "split_policy": "3.0.0-benchmark_and_3.0.1-simulation",
    "freeze_manifest": "3.0.0",
    "readiness_report": "3.0.0",
    "processing_rights": "1.0.0",
    "prior_verified_state": "1.0.0",
    "protocol_semantics": "0.1.0-pinned",
}
PHASE1D_A3_AMENDMENT_PREVIOUS_VERSIONS = {
    **PHASE1D_A2_AMENDMENT_NEW_VERSIONS,
}
PHASE1D_A3_AMENDMENT_NEW_VERSIONS = {
    **PHASE1D_A2_AMENDMENT_NEW_VERSIONS,
    "split_policy": (
        "3.0.0-benchmark_3.0.1-simulation-prior_"
        "and_3.0.2-simulation-reassignment"
    ),
    "prior_verified_state": "1.0.0-claim_plus_evaluator-issued-proof",
}
EXECUTION_MODES = ("local_only", "provider_backed")
SPLIT_SEMANTIC_CONTRACT_VERSION = "1.0.0"
SUPPORTED_SPLIT_POLICY_SEMANTICS = {
    # Filled from the complete typed policy, field registry, and executable
    # allocation contract. These values are intentionally version/profile
    # pins rather than caller-supplied digests.
    ("3.0.0", "benchmark_freeze"): (
        "a25a6572cd58c00b5505271651a0bcacd59cb0ad17a63ad3c2c0fb408dc79e05"
    ),
    ("3.0.1", "synthetic_simulation"): (
        "0c522fb922ddfd1d9573d3276639f5f62854712ebba87a2c7daf6fa1b1a4e258"
    ),
    ("3.0.2", "synthetic_simulation"): (
        "5d080ac0e5714838d6c97e73b11ce5e3ecb47d1ef44a16a323084b8f8620aa1e"
    ),
}


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        dataset_contract_to_dict(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def split_policy_semantic_sha256(
    policy: DatasetSplitPolicy,
    field_registry: "SplitFieldRegistry",
    *,
    target_mode: str,
) -> str:
    """Hash every executable split input plus fixed algorithm semantics."""
    policy_semantics = dataset_contract_to_dict(policy)
    for evidence_field in (
        "amendment_id",
        "amendment_reason",
        "amendment_reviewer_id",
        "amendment_timestamp",
        "previous_assignment_sha256",
        "previous_policy_version",
        "previous_policy_sha256",
        "previous_policy_semantic_sha256",
        "prior_verified_state_sha256",
        "changed_assignment_record_ids",
    ):
        policy_semantics.pop(evidence_field, None)
    basis = {
        "semantic_contract_version": SPLIT_SEMANTIC_CONTRACT_VERSION,
        "target_mode": target_mode,
        # Amendment-instance evidence is cryptographically bound elsewhere.
        # This digest pins executable policy meaning and the requirements that
        # govern amendments, not the identity of one amendment occurrence.
        "policy": policy_semantics,
        "field_registry_version": field_registry.registry_version,
        "field_registry_semantics_sha256": (
            field_registry.registry_semantics_sha256
        ),
        "allocation_contract": {
            "fixed_count_rule": "sum_must_equal_eligible_record_count",
            "proportional_rounding": (
                "floor_each_declared_allocation_except_last;"
                "assign_exact_remainder_to_last"
            ),
            "group_allocation": (
                "deterministic_group_first_largest_remaining_capacity"
            ),
            "balance_tolerance_rule": (
                "absolute_per_value_deviation_must_not_exceed_tolerance"
            ),
            "unknown_field_policy": "reject",
            "protected_underlying_record_rule": (
                "resolved_non_placeholder_identity_required"
            ),
            "protected_reassignment_rule": (
                (
                    "new_policy_version_and_evaluator_issued_prior_state_proof"
                    if policy.policy_version == "3.0.2"
                    else (
                        "new_policy_version_and_verified_prior_state_attestation"
                    )
                )
            ),
            "leakage_grouping_identity": (
                "all_declared_grouping_fields_including_underlying_record"
            ),
        },
    }
    return canonical_sha256(basis)


def validate_split_policy_semantics(
    policy: DatasetSplitPolicy,
    field_registry: "SplitFieldRegistry",
    *,
    target_mode: str,
) -> str:
    key = (policy.policy_version, target_mode)
    expected = SUPPORTED_SPLIT_POLICY_SEMANTICS.get(key)
    if expected is None:
        raise ContractValidationError(
            "unsupported split-policy version and target-mode profile"
        )
    actual = split_policy_semantic_sha256(
        policy,
        field_registry,
        target_mode=target_mode,
    )
    if actual != expected:
        raise ContractValidationError(
            "unsupported split-policy semantic identity for declared version"
        )
    return actual


def parse_json_bytes(payload: bytes, description: str) -> Any:
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(
            f"{description} contains invalid UTF-8 JSON"
        ) from exc


def _mapping(value: Any, name: str) -> Dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ContractValidationError(f"{name} must be an object")
    return dict(value)


def _strict(value: Any, name: str, fields: Sequence[str]) -> Dict[str, Any]:
    raw = _mapping(value, name)
    expected = set(fields)
    actual = set(raw)
    if actual - expected:
        raise ContractValidationError(
            f"{name} contains unknown fields: "
            + ", ".join(sorted(actual - expected))
        )
    if expected - actual:
        raise ContractValidationError(
            f"{name} is missing fields: "
            + ", ".join(sorted(expected - actual))
        )
    return raw


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{name} cannot be blank")
    return value


def _strings(
    value: Any, name: str, *, allow_empty: bool = False
) -> Tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ContractValidationError(f"{name} must be an ordered array")
    result = tuple(_text(item, name) for item in value)
    if not allow_empty and not result:
        raise ContractValidationError(f"{name} cannot be empty")
    if len(result) != len(set(result)):
        raise ContractValidationError(f"{name} must be unique")
    return result


def _timestamp(value: Any, name: str) -> datetime:
    if not isinstance(value, str):
        raise ContractValidationError(f"{name} must be an ISO 8601 string")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(f"{name} must be ISO 8601") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise ContractValidationError(f"{name} must be timezone-aware")
    return result


def _sha(value: Any, name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ContractValidationError(f"{name} must be a SHA-256 digest")
    return value


def _version(value: Any, name: str, supported: str) -> str:
    value = _text(value, name)
    if value != supported:
        raise ContractValidationError(
            f"unsupported {name}: expected {supported}"
        )
    return value


def _validate_policy_semantics(
    raw: Mapping[str, Any],
    fields: Sequence[str],
    policy_name: str,
) -> str:
    declared = _sha(
        raw["policy_semantics_sha256"],
        "policy_semantics_sha256",
    )
    stable = {
        key: raw[key] for key in fields if key != "policy_semantics_sha256"
    }
    if canonical_sha256(stable) != declared:
        raise ContractValidationError(
            f"{policy_name} policy semantics digest does not match"
        )
    if declared != SUPPORTED_POLICY_SEMANTICS[policy_name]:
        raise ContractValidationError(
            f"unsupported {policy_name} policy semantics for version "
            f"{POLICY_VERSION}"
        )
    return declared


@dataclass(frozen=True)
class LifecycleClassPolicy:
    purpose: Tuple[str, ...]
    evaluation_eligibility: str
    transition_to: Tuple[LifecycleClass, ...]


@dataclass(frozen=True)
class LifecyclePolicy:
    policy_version: str
    status: str
    data_classes: Mapping[LifecycleClass, LifecycleClassPolicy]
    record_state_machine: Mapping[WorkflowState, Tuple[WorkflowState, ...]]
    transition_record_requirements: Tuple[str, ...]
    state_reconciliation_rule: str
    terminal_state_rule: str
    reclassification_policy: str
    existing_fixture_mappings: Tuple[Mapping[str, Any], ...]
    pilot_freeze_rule: str
    replacement_rule: str
    result_category_permitted: bool
    policy_semantics_sha256: str


def lifecycle_policy_from_dict(data: Any) -> LifecyclePolicy:
    fields = (
        "policy_version",
        "status",
        "data_classes",
        "record_state_machine",
        "transition_record_requirements",
        "state_reconciliation_rule",
        "terminal_state_rule",
        "reclassification_policy",
        "existing_fixture_mappings",
        "pilot_freeze_rule",
        "replacement_rule",
        "result_category_permitted",
        "policy_semantics_sha256",
    )
    raw = _strict(data, "LifecyclePolicy", fields)
    _version(raw["policy_version"], "lifecycle policy version", POLICY_VERSION)
    data_classes_raw = _mapping(raw["data_classes"], "data_classes")
    if set(data_classes_raw) != {item.value for item in LifecycleClass}:
        raise ContractValidationError(
            "lifecycle policy must define every lifecycle class exactly once"
        )
    classes: Dict[LifecycleClass, LifecycleClassPolicy] = {}
    for name, item in data_classes_raw.items():
        details = _strict(
            item,
            f"lifecycle class {name}",
            ("purpose", "evaluation_eligibility", "transition_to"),
        )
        lifecycle = LifecycleClass(name)
        targets = tuple(
            LifecycleClass(value)
            for value in _strings(
                details["transition_to"],
                f"{name}.transition_to",
                allow_empty=True,
            )
        )
        classes[lifecycle] = LifecycleClassPolicy(
            purpose=_strings(details["purpose"], f"{name}.purpose"),
            evaluation_eligibility=_text(
                details["evaluation_eligibility"],
                f"{name}.evaluation_eligibility",
            ),
            transition_to=targets,
        )
    machine_raw = _mapping(
        raw["record_state_machine"], "record_state_machine"
    )
    if set(machine_raw) != {item.value for item in WorkflowState}:
        raise ContractValidationError(
            "record_state_machine must define every workflow state"
        )
    machine = {
        WorkflowState(name): tuple(
            WorkflowState(value)
            for value in _strings(
                targets,
                f"record_state_machine.{name}",
                allow_empty=True,
            )
        )
        for name, targets in machine_raw.items()
    }
    _validate_policy_semantics(raw, fields, "lifecycle")
    mappings = raw["existing_fixture_mappings"]
    if not isinstance(mappings, list):
        raise ContractValidationError(
            "existing_fixture_mappings must be an array"
        )
    if not isinstance(raw["result_category_permitted"], bool):
        raise ContractValidationError(
            "result_category_permitted must be a boolean"
        )
    return LifecyclePolicy(
        policy_version=raw["policy_version"],
        status=_text(raw["status"], "status"),
        data_classes=classes,
        record_state_machine=machine,
        transition_record_requirements=_strings(
            raw["transition_record_requirements"],
            "transition_record_requirements",
        ),
        state_reconciliation_rule=_text(
            raw["state_reconciliation_rule"], "state_reconciliation_rule"
        ),
        terminal_state_rule=_text(
            raw["terminal_state_rule"], "terminal_state_rule"
        ),
        reclassification_policy=_text(
            raw["reclassification_policy"], "reclassification_policy"
        ),
        existing_fixture_mappings=tuple(
            _mapping(item, "existing_fixture_mapping") for item in mappings
        ),
        pilot_freeze_rule=_text(
            raw["pilot_freeze_rule"], "pilot_freeze_rule"
        ),
        replacement_rule=_text(raw["replacement_rule"], "replacement_rule"),
        result_category_permitted=raw["result_category_permitted"],
        policy_semantics_sha256=raw["policy_semantics_sha256"],
    )


@dataclass(frozen=True)
class PrivacyPolicy:
    policy_version: str
    status: str
    screening_categories: Tuple[str, ...]
    automated_screening_role: str
    human_review_rule: str
    redaction_rule: str
    decision_matrix: Mapping[str, str]
    consent_evaluation_rule: str
    consent_expiry_policy: str
    provider_processing_rule: str
    exception_authority_roles: Tuple[str, ...]
    retention_rule: str
    withdrawal_rule: str
    committed_data_rule: str
    legal_disclaimer: str
    policy_semantics_sha256: str


def privacy_policy_from_dict(data: Any) -> PrivacyPolicy:
    fields = tuple(PrivacyPolicy.__dataclass_fields__)
    raw = _strict(data, "PrivacyPolicy", fields)
    _version(raw["policy_version"], "privacy policy version", POLICY_VERSION)
    _validate_policy_semantics(raw, fields, "privacy")
    decision_matrix = _mapping(raw["decision_matrix"], "decision_matrix")
    required_decisions = {
        "no_pii_or_sensitive_content",
        "suspected_pii_or_sensitive_content",
        "confirmed_pii_or_sensitive_content",
        "redaction_required",
        "exception",
    }
    if set(decision_matrix) != required_decisions:
        raise ContractValidationError(
            "privacy decision matrix has missing or unsupported decisions"
        )
    return PrivacyPolicy(
        policy_version=raw["policy_version"],
        status=_text(raw["status"], "status"),
        screening_categories=_strings(
            raw["screening_categories"], "screening_categories"
        ),
        automated_screening_role=_text(
            raw["automated_screening_role"], "automated_screening_role"
        ),
        human_review_rule=_text(
            raw["human_review_rule"], "human_review_rule"
        ),
        redaction_rule=_text(raw["redaction_rule"], "redaction_rule"),
        decision_matrix={
            key: _text(value, f"decision_matrix.{key}")
            for key, value in decision_matrix.items()
        },
        consent_evaluation_rule=_text(
            raw["consent_evaluation_rule"], "consent_evaluation_rule"
        ),
        consent_expiry_policy=_text(
            raw["consent_expiry_policy"], "consent_expiry_policy"
        ),
        provider_processing_rule=_text(
            raw["provider_processing_rule"], "provider_processing_rule"
        ),
        exception_authority_roles=_strings(
            raw["exception_authority_roles"], "exception_authority_roles"
        ),
        retention_rule=_text(raw["retention_rule"], "retention_rule"),
        withdrawal_rule=_text(raw["withdrawal_rule"], "withdrawal_rule"),
        committed_data_rule=_text(
            raw["committed_data_rule"], "committed_data_rule"
        ),
        legal_disclaimer=_text(
            raw["legal_disclaimer"], "legal_disclaimer"
        ),
        policy_semantics_sha256=raw["policy_semantics_sha256"],
    )


@dataclass(frozen=True)
class LicencePolicy:
    policy_version: str
    status: str
    required_non_synthetic_fields: Tuple[str, ...]
    separate_permissions: Mapping[str, str]
    derivative_work_rule: str
    citation_rule: str
    eligibility_rule: str
    public_source_rule: str
    private_source_rule: str
    acquisition_rule: str
    fixture_rule: str
    target_use_rules: Mapping[str, Mapping[str, bool]]
    policy_semantics_sha256: str


def licence_policy_from_dict(data: Any) -> LicencePolicy:
    fields = tuple(LicencePolicy.__dataclass_fields__)
    raw = _strict(data, "LicencePolicy", fields)
    _version(raw["policy_version"], "licence policy version", POLICY_VERSION)
    _validate_policy_semantics(raw, fields, "licence")
    permissions = _mapping(
        raw["separate_permissions"], "separate_permissions"
    )
    if set(permissions) != {"analysis", "redistribution", "derived_annotations"}:
        raise ContractValidationError(
            "licence separate_permissions are incomplete"
        )
    target_rules = _mapping(raw["target_use_rules"], "target_use_rules")
    if not target_rules:
        raise ContractValidationError("target_use_rules cannot be empty")
    parsed_rules: Dict[str, Mapping[str, bool]] = {}
    for use, rule in target_rules.items():
        values = _strict(
            rule,
            f"target_use_rules.{use}",
            (
                "analysis_required",
                "redistribution_required",
                "annotation_publication_required",
                "provider_processing_required",
            ),
        )
        if any(not isinstance(value, bool) for value in values.values()):
            raise ContractValidationError(
                "target-use permission rules must be booleans"
            )
        parsed_rules[_text(use, "target use")] = values
    return LicencePolicy(
        policy_version=raw["policy_version"],
        status=_text(raw["status"], "status"),
        required_non_synthetic_fields=_strings(
            raw["required_non_synthetic_fields"],
            "required_non_synthetic_fields",
        ),
        separate_permissions={
            key: _text(value, f"separate_permissions.{key}")
            for key, value in permissions.items()
        },
        derivative_work_rule=_text(
            raw["derivative_work_rule"], "derivative_work_rule"
        ),
        citation_rule=_text(raw["citation_rule"], "citation_rule"),
        eligibility_rule=_text(
            raw["eligibility_rule"], "eligibility_rule"
        ),
        public_source_rule=_text(
            raw["public_source_rule"], "public_source_rule"
        ),
        private_source_rule=_text(
            raw["private_source_rule"], "private_source_rule"
        ),
        acquisition_rule=_text(
            raw["acquisition_rule"], "acquisition_rule"
        ),
        fixture_rule=_text(raw["fixture_rule"], "fixture_rule"),
        target_use_rules=parsed_rules,
        policy_semantics_sha256=raw["policy_semantics_sha256"],
    )


@dataclass(frozen=True)
class AnnotationPolicy:
    schema_version: str
    status: str
    ground_truth_policy: str
    unknown_value_policy: str
    currency_policy: str
    fact_fields: Mapping[str, Any]
    evidence_fields: Mapping[str, Any]
    annotation_fields: Tuple[str, ...]
    numeric_precision: str
    calibration_single_annotation_fields: Tuple[str, ...]
    frozen_benchmark_dual_annotation_fields: Tuple[str, ...]
    finalisation_requirements: Tuple[str, ...]
    policy_semantics_sha256: str


def annotation_policy_from_dict(data: Any) -> AnnotationPolicy:
    fields = tuple(AnnotationPolicy.__dataclass_fields__)
    raw = _strict(data, "AnnotationPolicy", fields)
    _version(raw["schema_version"], "annotation schema version", POLICY_VERSION)
    _validate_policy_semantics(raw, fields, "annotation")
    return AnnotationPolicy(
        schema_version=raw["schema_version"],
        status=_text(raw["status"], "status"),
        ground_truth_policy=_text(
            raw["ground_truth_policy"], "ground_truth_policy"
        ),
        unknown_value_policy=_text(
            raw["unknown_value_policy"], "unknown_value_policy"
        ),
        currency_policy=_text(raw["currency_policy"], "currency_policy"),
        fact_fields=_mapping(raw["fact_fields"], "fact_fields"),
        evidence_fields=_mapping(raw["evidence_fields"], "evidence_fields"),
        annotation_fields=_strings(
            raw["annotation_fields"], "annotation_fields"
        ),
        numeric_precision=_text(
            raw["numeric_precision"], "numeric_precision"
        ),
        calibration_single_annotation_fields=_strings(
            raw["calibration_single_annotation_fields"],
            "calibration_single_annotation_fields",
        ),
        frozen_benchmark_dual_annotation_fields=_strings(
            raw["frozen_benchmark_dual_annotation_fields"],
            "frozen_benchmark_dual_annotation_fields",
        ),
        finalisation_requirements=_strings(
            raw["finalisation_requirements"],
            "finalisation_requirements",
        ),
        policy_semantics_sha256=raw["policy_semantics_sha256"],
    )


@dataclass(frozen=True)
class SplitFieldDefinition:
    field_id: str
    value_type: str
    extraction_source: str
    behaviour: str
    missing_value_policy: str
    unknown_value_policy: str
    protected_boundary_relevance: bool
    algorithm_compatibility: Tuple[str, ...]
    semantic_version: str


@dataclass(frozen=True)
class SplitFieldRegistry:
    schema_version: str
    registry_version: str
    fields: Tuple[SplitFieldDefinition, ...]
    registry_semantics_sha256: str

    @property
    def by_id(self) -> Mapping[str, SplitFieldDefinition]:
        return {item.field_id: item for item in self.fields}


def split_field_registry_from_dict(data: Any) -> SplitFieldRegistry:
    raw = _strict(
        data,
        "SplitFieldRegistry",
        (
            "schema_version",
            "registry_version",
            "fields",
            "registry_semantics_sha256",
        ),
    )
    _version(
        raw["schema_version"],
        "split field registry schema version",
        FIELD_REGISTRY_VERSION,
    )
    _version(
        raw["registry_version"],
        "split field registry version",
        FIELD_REGISTRY_VERSION,
    )
    if not isinstance(raw["fields"], list) or not raw["fields"]:
        raise ContractValidationError("split field registry fields cannot be empty")
    definitions = []
    for item in raw["fields"]:
        field = _strict(
            item,
            "SplitFieldDefinition",
            tuple(SplitFieldDefinition.__dataclass_fields__),
        )
        if not isinstance(field["protected_boundary_relevance"], bool):
            raise ContractValidationError(
                "protected_boundary_relevance must be a boolean"
            )
        definitions.append(
            SplitFieldDefinition(
                field_id=_text(field["field_id"], "field_id"),
                value_type=_text(field["value_type"], "value_type"),
                extraction_source=_text(
                    field["extraction_source"], "extraction_source"
                ),
                behaviour=_text(field["behaviour"], "behaviour"),
                missing_value_policy=_text(
                    field["missing_value_policy"], "missing_value_policy"
                ),
                unknown_value_policy=_text(
                    field["unknown_value_policy"], "unknown_value_policy"
                ),
                protected_boundary_relevance=field[
                    "protected_boundary_relevance"
                ],
                algorithm_compatibility=_strings(
                    field["algorithm_compatibility"],
                    "algorithm_compatibility",
                ),
                semantic_version=_text(
                    field["semantic_version"], "semantic_version"
                ),
            )
        )
    identifiers = [item.field_id for item in definitions]
    if len(identifiers) != len(set(identifiers)):
        raise ContractValidationError("split field IDs must be unique")
    expected_fields = SUPPORTED_BALANCING_FIELDS | SUPPORTED_GROUPING_FIELDS
    if set(identifiers) != expected_fields:
        raise ContractValidationError(
            "split field registry must exactly define supported executable fields"
        )
    for definition in definitions:
        expected_behaviour = (
            "balancing"
            if definition.field_id in SUPPORTED_BALANCING_FIELDS
            else "grouping"
        )
        if definition.behaviour != expected_behaviour:
            raise ContractValidationError(
                f"split field {definition.field_id} has incompatible behaviour"
            )
        if not SEMVER_PATTERN.fullmatch(definition.semantic_version):
            raise ContractValidationError(
                f"split field {definition.field_id} semantic version is invalid"
            )
    stable = {
        key: raw[key]
        for key in raw
        if key != "registry_semantics_sha256"
    }
    declared = _sha(
        raw["registry_semantics_sha256"], "registry_semantics_sha256"
    )
    if canonical_sha256(stable) != declared:
        raise ContractValidationError(
            "split field registry semantics digest does not match"
        )
    if declared != SUPPORTED_FIELD_REGISTRY_SEMANTICS:
        raise ContractValidationError(
            "unsupported split field registry semantics for version 3.0.0"
        )
    return SplitFieldRegistry(
        schema_version=raw["schema_version"],
        registry_version=raw["registry_version"],
        fields=tuple(definitions),
        registry_semantics_sha256=raw["registry_semantics_sha256"],
    )


@dataclass(frozen=True)
class AgreementReport:
    schema_version: str
    report_id: str
    bundle_id: str
    annotation_bundle_sha256: str
    target_record_ids: Tuple[str, ...]
    generated_at: datetime
    calculation_version: str
    lifecycle_class: LifecycleClass
    synthetic_simulation: bool
    record_pair_count: int
    metrics: Tuple[AgreementMetric, ...]
    warnings: Tuple[str, ...]
    report_digest: str


def _agreement_metric_from_dict(data: Any) -> AgreementMetric:
    raw = _strict(
        data, "AgreementMetric", tuple(AgreementMetric.__dataclass_fields__)
    )
    value = raw["value"]
    try:
        decimal_value = None if value is None else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ContractValidationError("agreement metric value is invalid") from exc
    return AgreementMetric(
        metric=raw["metric"],
        applicable_field=raw["applicable_field"],
        sample_count=raw["sample_count"],
        value=decimal_value,
        exclusions=_strings(raw["exclusions"], "exclusions", allow_empty=True),
        warnings=_strings(raw["warnings"], "warnings", allow_empty=True),
        calculation_version=raw["calculation_version"],
    )


def agreement_report_from_dict(data: Any) -> AgreementReport:
    fields = tuple(AgreementReport.__dataclass_fields__)
    raw = _strict(data, "AgreementReport", fields)
    _version(
        raw["schema_version"],
        "agreement report schema version",
        AGREEMENT_REPORT_VERSION,
    )
    stable = {
        key: raw[key]
        for key in fields
        if key not in ("report_id", "report_digest")
    }
    digest = canonical_sha256(stable)
    if digest != _sha(raw["report_digest"], "report_digest"):
        raise ContractValidationError("agreement report digest does not match")
    if raw["report_id"] != "agreement-" + digest[:16]:
        raise ContractValidationError("agreement report ID does not match digest")
    if not isinstance(raw["synthetic_simulation"], bool):
        raise ContractValidationError("synthetic_simulation must be a boolean")
    if (
        isinstance(raw["record_pair_count"], bool)
        or not isinstance(raw["record_pair_count"], int)
        or raw["record_pair_count"] < 0
    ):
        raise ContractValidationError("record_pair_count cannot be negative")
    if not isinstance(raw["metrics"], list) or not raw["metrics"]:
        raise ContractValidationError("agreement metrics cannot be empty")
    return AgreementReport(
        schema_version=raw["schema_version"],
        report_id=raw["report_id"],
        bundle_id=_text(raw["bundle_id"], "bundle_id"),
        annotation_bundle_sha256=_sha(
            raw["annotation_bundle_sha256"], "annotation_bundle_sha256"
        ),
        target_record_ids=_strings(
            raw["target_record_ids"], "target_record_ids"
        ),
        generated_at=_timestamp(raw["generated_at"], "generated_at"),
        calculation_version=_text(
            raw["calculation_version"], "calculation_version"
        ),
        lifecycle_class=LifecycleClass(raw["lifecycle_class"]),
        synthetic_simulation=raw["synthetic_simulation"],
        record_pair_count=raw["record_pair_count"],
        metrics=tuple(
            _agreement_metric_from_dict(item) for item in raw["metrics"]
        ),
        warnings=_strings(raw["warnings"], "warnings", allow_empty=True),
        report_digest=raw["report_digest"],
    )


@dataclass(frozen=True)
class ProcessingRightsRecord:
    record_id: str
    local_analysis_permission: bool
    external_provider_processing_permission: bool
    annotation_permission: bool
    derived_data_publication_permission: bool
    redistribution_permission: bool
    source_purpose: str
    allowed_research_uses: Tuple[str, ...]
    prohibited_uses: Tuple[str, ...]


@dataclass(frozen=True)
class ProcessingRightsArtifact:
    schema_version: str
    dataset_id: str
    dataset_version: str
    target_use: str
    execution_mode: str
    policy_version: str
    recorded_at: datetime
    records: Tuple[ProcessingRightsRecord, ...]
    rights_semantics_sha256: str


def processing_rights_from_dict(data: Any) -> ProcessingRightsArtifact:
    fields = tuple(ProcessingRightsArtifact.__dataclass_fields__)
    raw = _strict(data, "ProcessingRightsArtifact", fields)
    _version(
        raw["schema_version"],
        "processing rights schema version",
        "1.0.0",
    )
    _version(
        raw["policy_version"],
        "processing rights policy version",
        "1.0.0",
    )
    if raw["execution_mode"] not in EXECUTION_MODES:
        raise ContractValidationError("unsupported execution mode")
    if not isinstance(raw["records"], list) or not raw["records"]:
        raise ContractValidationError("processing rights records cannot be empty")
    records = []
    for item in raw["records"]:
        value = _strict(
            item,
            "ProcessingRightsRecord",
            tuple(ProcessingRightsRecord.__dataclass_fields__),
        )
        for permission in (
            "local_analysis_permission",
            "external_provider_processing_permission",
            "annotation_permission",
            "derived_data_publication_permission",
            "redistribution_permission",
        ):
            if not isinstance(value[permission], bool):
                raise ContractValidationError(
                    f"{permission} must be a boolean"
                )
        allowed_uses = _strings(
            value["allowed_research_uses"],
            "allowed_research_uses",
            allow_empty=True,
        )
        prohibited_uses = _strings(
            value["prohibited_uses"],
            "prohibited_uses",
            allow_empty=True,
        )
        if (
            len(allowed_uses) != len(set(allowed_uses))
            or len(prohibited_uses) != len(set(prohibited_uses))
        ):
            raise ContractValidationError(
                "processing rights uses must be unique"
            )
        if set(allowed_uses) & set(prohibited_uses):
            raise ContractValidationError(
                "processing rights cannot both allow and prohibit one use"
            )
        records.append(
            ProcessingRightsRecord(
                record_id=_text(value["record_id"], "record_id"),
                local_analysis_permission=value[
                    "local_analysis_permission"
                ],
                external_provider_processing_permission=value[
                    "external_provider_processing_permission"
                ],
                annotation_permission=value["annotation_permission"],
                derived_data_publication_permission=value[
                    "derived_data_publication_permission"
                ],
                redistribution_permission=value[
                    "redistribution_permission"
                ],
                source_purpose=_text(
                    value["source_purpose"], "source_purpose"
                ),
                allowed_research_uses=allowed_uses,
                prohibited_uses=prohibited_uses,
            )
        )
    identifiers = [item.record_id for item in records]
    if len(identifiers) != len(set(identifiers)):
        raise ContractValidationError(
            "processing rights record IDs must be unique"
        )
    stable = {
        key: raw[key]
        for key in fields
        if key != "rights_semantics_sha256"
    }
    declared = _sha(
        raw["rights_semantics_sha256"],
        "rights_semantics_sha256",
    )
    if canonical_sha256(stable) != declared:
        raise ContractValidationError(
            "processing rights semantic digest does not match"
        )
    return ProcessingRightsArtifact(
        schema_version=raw["schema_version"],
        dataset_id=_text(raw["dataset_id"], "dataset_id"),
        dataset_version=_text(raw["dataset_version"], "dataset_version"),
        target_use=_text(raw["target_use"], "target_use"),
        execution_mode=raw["execution_mode"],
        policy_version=raw["policy_version"],
        recorded_at=_timestamp(raw["recorded_at"], "recorded_at"),
        records=tuple(records),
        rights_semantics_sha256=declared,
    )


@dataclass(frozen=True)
class PriorVerifiedStateAttestation:
    attestation_version: str
    dataset_id: str
    dataset_version: str
    target_use: str
    target_record_ids: Tuple[str, ...]
    registry_sha256: str
    registry_semantic_sha256: str
    split_policy_version: str
    split_policy_sha256: str
    split_policy_semantic_sha256: str
    field_registry_version: str
    field_registry_sha256: str
    assignment_set_sha256: str
    manifest_sha256: str
    readiness_report_digest: str
    readiness_decision: str
    runtime_commit_sha: str
    runtime_source_sha256: str
    evaluated_at: datetime
    attestation_digest: str


def prior_verified_state_from_dict(data: Any) -> PriorVerifiedStateAttestation:
    fields = tuple(PriorVerifiedStateAttestation.__dataclass_fields__)
    raw = _strict(data, "PriorVerifiedStateAttestation", fields)
    _version(
        raw["attestation_version"],
        "prior verified-state attestation version",
        "1.0.0",
    )
    if raw["readiness_decision"] != "ready":
        raise ContractValidationError(
            "prior verified-state decision must be ready"
        )
    target_ids = _strings(raw["target_record_ids"], "target_record_ids")
    if target_ids != tuple(sorted(target_ids)):
        raise ContractValidationError(
            "prior verified-state target IDs must be sorted"
        )
    for name in (
        "registry_sha256",
        "registry_semantic_sha256",
        "split_policy_sha256",
        "split_policy_semantic_sha256",
        "field_registry_sha256",
        "assignment_set_sha256",
        "manifest_sha256",
        "readiness_report_digest",
        "runtime_source_sha256",
        "attestation_digest",
    ):
        _sha(raw[name], name)
    commit = raw["runtime_commit_sha"]
    if (
        not isinstance(commit, str)
        or len(commit) != 40
        or any(character not in "0123456789abcdef" for character in commit)
    ):
        raise ContractValidationError(
            "prior verified-state runtime commit is invalid"
        )
    stable = {
        key: raw[key] for key in fields if key != "attestation_digest"
    }
    declared = raw["attestation_digest"]
    if canonical_sha256(stable) != declared:
        raise ContractValidationError(
            "prior verified-state attestation digest does not match"
        )
    if declared in {
        raw["assignment_set_sha256"],
        raw["manifest_sha256"],
        raw["readiness_report_digest"],
    }:
        raise ContractValidationError(
            "prior verified-state attestation cannot be circular"
        )
    return PriorVerifiedStateAttestation(
        attestation_version=raw["attestation_version"],
        dataset_id=_text(raw["dataset_id"], "dataset_id"),
        dataset_version=_text(raw["dataset_version"], "dataset_version"),
        target_use=_text(raw["target_use"], "target_use"),
        target_record_ids=target_ids,
        registry_sha256=raw["registry_sha256"],
        registry_semantic_sha256=raw["registry_semantic_sha256"],
        split_policy_version=_text(
            raw["split_policy_version"], "split_policy_version"
        ),
        split_policy_sha256=raw["split_policy_sha256"],
        split_policy_semantic_sha256=raw[
            "split_policy_semantic_sha256"
        ],
        field_registry_version=_text(
            raw["field_registry_version"], "field_registry_version"
        ),
        field_registry_sha256=raw["field_registry_sha256"],
        assignment_set_sha256=raw["assignment_set_sha256"],
        manifest_sha256=raw["manifest_sha256"],
        readiness_report_digest=raw["readiness_report_digest"],
        readiness_decision=raw["readiness_decision"],
        runtime_commit_sha=commit,
        runtime_source_sha256=raw["runtime_source_sha256"],
        evaluated_at=_timestamp(raw["evaluated_at"], "evaluated_at"),
        attestation_digest=declared,
    )


@dataclass(frozen=True)
class GovernanceAmendment:
    amendment_id: str
    amendment_version: str
    status: str
    recorded_at: datetime
    previous_versions: Mapping[str, str]
    new_versions: Mapping[str, str]
    changed_invariants: Tuple[str, ...]
    reason: str
    compatibility_impact: str
    migrated_fixtures: Tuple[str, ...]
    protocol_impact: str
    preregistration_impact: str
    real_data_admitted: bool
    research_results_added: bool


def governance_amendment_from_dict(data: Any) -> GovernanceAmendment:
    fields = tuple(GovernanceAmendment.__dataclass_fields__)
    raw = _strict(data, "GovernanceAmendment", fields)
    _version(
        raw["amendment_version"],
        "governance amendment version",
        AMENDMENT_VERSION,
    )
    previous = _mapping(raw["previous_versions"], "previous_versions")
    new = _mapping(raw["new_versions"], "new_versions")
    if not previous or set(previous) != set(new):
        raise ContractValidationError(
            "amendment old/new version maps must be nonempty and aligned"
        )
    if not any(previous[key] != new[key] for key in previous):
        raise ContractValidationError(
            "governance amendment is semantically empty"
        )
    supported_versions = {
        "phase1d-a1-evidence-binding": (
            AMENDMENT_PREVIOUS_VERSIONS,
            AMENDMENT_NEW_VERSIONS,
        ),
        "phase1d-a2-sealed-evidence-graph": (
            PHASE1D_A2_AMENDMENT_PREVIOUS_VERSIONS,
            PHASE1D_A2_AMENDMENT_NEW_VERSIONS,
        ),
        "phase1d-a3-prior-authority-readiness": (
            PHASE1D_A3_AMENDMENT_PREVIOUS_VERSIONS,
            PHASE1D_A3_AMENDMENT_NEW_VERSIONS,
        ),
    }
    expected_versions = supported_versions.get(raw["amendment_id"])
    if (
        expected_versions is None
        or raw["status"] != "implemented_pre_acquisition"
        or previous != expected_versions[0]
        or new != expected_versions[1]
    ):
        raise ContractValidationError(
            "governance amendment versions do not match the supported "
            "old and new policy objects"
        )
    if not isinstance(raw["real_data_admitted"], bool) or not isinstance(
        raw["research_results_added"], bool
    ):
        raise ContractValidationError(
            "amendment data/result flags must be booleans"
        )
    if raw["real_data_admitted"] or raw["research_results_added"]:
        raise ContractValidationError(
            "Phase 1D-A cannot admit real data or research results"
        )
    return GovernanceAmendment(
        amendment_id=_text(raw["amendment_id"], "amendment_id"),
        amendment_version=raw["amendment_version"],
        status=_text(raw["status"], "status"),
        recorded_at=_timestamp(raw["recorded_at"], "recorded_at"),
        previous_versions={
            _text(key, "version key"): _text(value, f"previous_versions.{key}")
            for key, value in previous.items()
        },
        new_versions={
            _text(key, "version key"): _text(value, f"new_versions.{key}")
            for key, value in new.items()
        },
        changed_invariants=_strings(
            raw["changed_invariants"], "changed_invariants"
        ),
        reason=_text(raw["reason"], "reason"),
        compatibility_impact=_text(
            raw["compatibility_impact"], "compatibility_impact"
        ),
        migrated_fixtures=_strings(
            raw["migrated_fixtures"], "migrated_fixtures"
        ),
        protocol_impact=_text(raw["protocol_impact"], "protocol_impact"),
        preregistration_impact=_text(
            raw["preregistration_impact"], "preregistration_impact"
        ),
        real_data_admitted=raw["real_data_admitted"],
        research_results_added=raw["research_results_added"],
    )


@dataclass(frozen=True)
class RecordLineage:
    record_id: str
    record_version: str
    previous_record_sha256: Optional[str]
    immutable_origin_sha256: str
    lifecycle_history_sha256: str
    workflow_history_sha256: str
    changed_fields: Tuple[str, ...]
    reviewer: str
    reason: str
    recorded_at: datetime
    policy_version: str


@dataclass(frozen=True)
class LifecycleLineage:
    schema_version: str
    dataset_id: str
    dataset_version: str
    registry_version: str
    registry_sha256: str
    lineage_mode: str
    previous_registry_sha256: Optional[str]
    amendment_id: str
    records: Tuple[RecordLineage, ...]


@dataclass(frozen=True)
class SplitAssignmentArtifact:
    schema_version: str
    dataset_id: str
    dataset_version: str
    policy_version: str
    field_registry_version: str
    algorithm_version: str
    generated_at: datetime
    target_record_ids: Tuple[str, ...]
    assignment_set_sha256: str
    assignments: Tuple[DatasetSplitAssignment, ...]
    balance_report: Mapping[str, Any]


def split_assignment_artifact_from_dict(
    data: Any,
) -> SplitAssignmentArtifact:
    raw = _strict(
        data,
        "SplitAssignmentArtifact",
        tuple(SplitAssignmentArtifact.__dataclass_fields__),
    )
    if raw["schema_version"] != "3.0.0":
        raise ContractValidationError(
            "unsupported split assignment artifact schema version"
        )
    if not isinstance(raw["assignments"], list):
        raise ContractValidationError("assignments must be an array")
    assignments = tuple(
        split_assignment_from_dict(
            item,
            schema_version=raw["schema_version"],
        )
        for item in raw["assignments"]
    )
    ids = [item.record_id for item in assignments]
    if len(ids) != len(set(ids)):
        raise ContractValidationError("split assignment record IDs must be unique")
    from finflow_experiments.splits import assignment_set_digest

    if assignment_set_digest(assignments) != _sha(
        raw["assignment_set_sha256"], "assignment_set_sha256"
    ):
        raise ContractValidationError(
            "split assignment set digest does not match assignments"
        )
    target_ids = _strings(raw["target_record_ids"], "target_record_ids")
    if tuple(ids) != target_ids:
        raise ContractValidationError(
            "split assignment order and target record IDs must match"
        )
    return SplitAssignmentArtifact(
        schema_version=raw["schema_version"],
        dataset_id=_text(raw["dataset_id"], "dataset_id"),
        dataset_version=_text(raw["dataset_version"], "dataset_version"),
        policy_version=_text(raw["policy_version"], "policy_version"),
        field_registry_version=_text(
            raw["field_registry_version"], "field_registry_version"
        ),
        algorithm_version=_text(
            raw["algorithm_version"], "algorithm_version"
        ),
        generated_at=_timestamp(raw["generated_at"], "generated_at"),
        target_record_ids=target_ids,
        assignment_set_sha256=raw["assignment_set_sha256"],
        assignments=assignments,
        balance_report=_mapping(raw["balance_report"], "balance_report"),
    )


def lifecycle_lineage_from_dict(data: Any) -> LifecycleLineage:
    raw = _strict(
        data,
        "LifecycleLineage",
        tuple(LifecycleLineage.__dataclass_fields__),
    )
    _version(
        raw["schema_version"], "lifecycle lineage schema version", LINEAGE_VERSION
    )
    if raw["lineage_mode"] not in ("synthetic_simulation", "historical"):
        raise ContractValidationError("unsupported lifecycle lineage mode")
    if raw["lineage_mode"] == "historical":
        _sha(raw["previous_registry_sha256"], "previous_registry_sha256")
    elif raw["previous_registry_sha256"] is not None:
        raise ContractValidationError(
            "simulated lineage cannot claim a previous governed registry"
        )
    if not isinstance(raw["records"], list) or not raw["records"]:
        raise ContractValidationError("lifecycle lineage records cannot be empty")
    records = []
    for item in raw["records"]:
        value = _strict(
            item, "RecordLineage", tuple(RecordLineage.__dataclass_fields__)
        )
        previous = value["previous_record_sha256"]
        if previous is not None:
            _sha(previous, "previous_record_sha256")
        records.append(
            RecordLineage(
                record_id=_text(value["record_id"], "record_id"),
                record_version=_text(value["record_version"], "record_version"),
                previous_record_sha256=previous,
                immutable_origin_sha256=_sha(
                    value["immutable_origin_sha256"],
                    "immutable_origin_sha256",
                ),
                lifecycle_history_sha256=_sha(
                    value["lifecycle_history_sha256"],
                    "lifecycle_history_sha256",
                ),
                workflow_history_sha256=_sha(
                    value["workflow_history_sha256"],
                    "workflow_history_sha256",
                ),
                changed_fields=_strings(
                    value["changed_fields"],
                    "changed_fields",
                    allow_empty=True,
                ),
                reviewer=_text(value["reviewer"], "reviewer"),
                reason=_text(value["reason"], "reason"),
                recorded_at=_timestamp(value["recorded_at"], "recorded_at"),
                policy_version=_text(
                    value["policy_version"], "policy_version"
                ),
            )
        )
    ids = [item.record_id for item in records]
    if len(ids) != len(set(ids)):
        raise ContractValidationError("lineage record IDs must be unique")
    return LifecycleLineage(
        schema_version=raw["schema_version"],
        dataset_id=_text(raw["dataset_id"], "dataset_id"),
        dataset_version=_text(raw["dataset_version"], "dataset_version"),
        registry_version=_text(raw["registry_version"], "registry_version"),
        registry_sha256=_sha(raw["registry_sha256"], "registry_sha256"),
        lineage_mode=raw["lineage_mode"],
        previous_registry_sha256=raw["previous_registry_sha256"],
        amendment_id=_text(raw["amendment_id"], "amendment_id"),
        records=tuple(records),
    )


def validate_lifecycle_lineage(
    lineage: LifecycleLineage,
    registry: GovernanceRegistry,
    policy: LifecyclePolicy,
    *,
    registry_sha256: str,
    evaluated_at: datetime,
) -> None:
    if (
        lineage.dataset_id != registry.dataset_name
        or lineage.dataset_version != registry.dataset_version
        or lineage.registry_sha256 != registry_sha256
    ):
        raise ContractValidationError(
            "lifecycle lineage references a stale or different registry"
        )
    if lineage.registry_version != registry.schema_version:
        raise ContractValidationError(
            "lifecycle lineage registry version does not match"
        )
    if lineage.amendment_id not in (
        "phase1d-a1-evidence-binding",
        "phase1d-a2-sealed-evidence-graph",
    ):
        raise ContractValidationError("lifecycle lineage amendment is stale")
    by_record = {item.record_id: item for item in lineage.records}
    if set(by_record) != {item.candidate_id for item in registry.records}:
        raise ContractValidationError(
            "lifecycle lineage must exactly cover registry records"
        )
    for record in registry.records:
        evidence = by_record[record.candidate_id]
        origin = {
            "record_id": record.candidate_id,
            "origin_lifecycle_class": record.origin_lifecycle_class.value,
            "source_id": record.source_provenance.source_id,
            "source_fingerprint": record.source_provenance.source_fingerprint,
            "document_fingerprint": record.document_fingerprint,
        }
        if canonical_sha256(origin) != evidence.immutable_origin_sha256:
            raise ContractValidationError(
                f"record {record.candidate_id} immutable origin was rewritten"
            )
        lifecycle_history = dataset_contract_to_dict(
            record.lifecycle_transitions
        )
        workflow_history = {
            "states": dataset_contract_to_dict(record.workflow_history),
            "transitions": dataset_contract_to_dict(
                record.workflow_transition_records
            ),
        }
        if (
            canonical_sha256(lifecycle_history)
            != evidence.lifecycle_history_sha256
        ):
            raise ContractValidationError(
                f"record {record.candidate_id} lifecycle history was rewritten"
            )
        if (
            canonical_sha256(workflow_history)
            != evidence.workflow_history_sha256
        ):
            raise ContractValidationError(
                f"record {record.candidate_id} workflow history was truncated or rewritten"
            )
        if evidence.recorded_at > evaluated_at:
            raise ContractValidationError(
                f"record {record.candidate_id} lineage evidence is future-dated"
            )
        if evidence.policy_version != policy.policy_version:
            raise ContractValidationError(
                "lineage policy version does not match lifecycle policy"
            )
        expected = record.origin_lifecycle_class
        for transition in record.lifecycle_transitions:
            if transition.from_lifecycle_class is not expected:
                raise ContractValidationError(
                    "lifecycle transition history is not contiguous"
                )
            if (
                transition.to_lifecycle_class
                not in policy.data_classes[expected].transition_to
            ):
                raise ContractValidationError(
                    "lifecycle transition is forbidden by policy"
                )
            expected = transition.to_lifecycle_class
        if expected is not record.lifecycle_class:
            raise ContractValidationError(
                "current lifecycle is not the final policy-valid transition"
            )
        states = record.workflow_history
        for current, target in zip(states, states[1:]):
            if target not in policy.record_state_machine[current]:
                raise ContractValidationError(
                    "workflow transition is forbidden by lifecycle policy"
                )
