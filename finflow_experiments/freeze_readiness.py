"""Evidence-bound governed dataset freeze-readiness evaluation."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    CALCULATION_VERSION,
    EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION,
    EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION,
    AnnotationStatus,
    GovernanceRegistry,
    LifecycleClass,
    WorkflowState,
    annotation_bundle_from_dict,
    dataset_contract_to_dict,
    governance_registry_from_dict,
    leakage_audit_from_dict,
    preregistration_snapshot_from_dict,
    split_policy_from_dict,
)

from .annotation import agreement_report
from .evidence_contracts import (
    AgreementReport,
    AnnotationPolicy,
    GovernanceAmendment,
    LifecycleLineage,
    LifecyclePolicy,
    LicencePolicy,
    PrivacyPolicy,
    SplitAssignmentArtifact,
    SplitFieldRegistry,
    agreement_report_from_dict,
    annotation_policy_from_dict,
    canonical_bytes,
    governance_amendment_from_dict,
    lifecycle_lineage_from_dict,
    lifecycle_policy_from_dict,
    licence_policy_from_dict,
    parse_json_bytes,
    privacy_policy_from_dict,
    split_assignment_artifact_from_dict,
    split_field_registry_from_dict,
    validate_lifecycle_lineage,
)
from .freeze_context import ArtifactSnapshot, VerifiedFreezeContext
from .governance import (
    validate_governance_registry_at,
    validate_governance_temporal_authority,
)
from .leakage import (
    TOKEN_SHINGLE_SIZE,
    audit_leakage,
)
from .splits import plan_split


VALIDATOR_VERSION = "2.0.0"
MANIFEST_SCHEMA_VERSION = "2.0.0"
REPORT_SCHEMA_VERSION = "2.0.0"
REQUIRED_ARTIFACTS = (
    "governance_registry",
    "lifecycle_lineage",
    "lifecycle_policy",
    "privacy_policy",
    "licence_policy",
    "annotation_schema",
    "annotation_assignments",
    "annotation_bundle",
    "adjudications",
    "gold_records",
    "agreement_report",
    "split_policy",
    "split_field_registry",
    "split_assignments",
    "leakage_audit",
    "governance_amendment",
    "preregistration",
    "protocol",
)
OPTIONAL_ARTIFACTS = ("prior_split_assignments", "previous_governance_registry")
REQUIRED_LEAKAGE_DIMENSIONS = {
    "exact_hash",
    "normalised_text",
    "near_duplicate",
    "entity",
    "template",
    "source_family",
    "reporting_period",
    "synthetic_generator_family",
    "translation_reformat_family",
}
LOAD_BEARING_DIRECTORIES = ("finflow_core", "finflow_experiments")


class _NotReady(ContractValidationError):
    pass


class _Incomplete(ContractValidationError):
    pass


@dataclass(frozen=True)
class FreezeReadinessReport:
    report_id: str
    schema_version: str
    target_dataset_id: str
    target_dataset_version: str
    target_lifecycle: str
    target_use: str
    target_record_ids: Tuple[str, ...]
    target_mode: str
    requested_card_mode: str
    manifest_sha256: str
    evaluated_artifact_hashes: Mapping[str, str]
    policy_references: Mapping[str, str]
    evaluation_timestamp: str
    passed_checks: Tuple[str, ...]
    failed_checks: Tuple[str, ...]
    warnings: Tuple[str, ...]
    blocking_reasons: Tuple[str, ...]
    coverage: Mapping[str, Any]
    readiness_decision: str
    validator_version: str
    code_commit_sha: Optional[str]
    code_worktree_clean: bool
    source_tree_sha256: Optional[str]
    readiness_digest: str

    def __post_init__(self) -> None:
        for name in (
            "evaluated_artifact_hashes",
            "policy_references",
            "coverage",
        ):
            object.__setattr__(
                self,
                name,
                MappingProxyType(dict(getattr(self, name))),
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id": self.report_id,
            "schema_version": self.schema_version,
            "target_dataset_id": self.target_dataset_id,
            "target_dataset_version": self.target_dataset_version,
            "target_lifecycle": self.target_lifecycle,
            "target_use": self.target_use,
            "target_record_ids": list(self.target_record_ids),
            "target_mode": self.target_mode,
            "requested_card_mode": self.requested_card_mode,
            "manifest_sha256": self.manifest_sha256,
            "evaluated_artifact_hashes": dict(
                sorted(self.evaluated_artifact_hashes.items())
            ),
            "policy_references": dict(sorted(self.policy_references.items())),
            "evaluation_timestamp": self.evaluation_timestamp,
            "passed_checks": list(self.passed_checks),
            "failed_checks": list(self.failed_checks),
            "warnings": list(self.warnings),
            "blocking_reasons": list(self.blocking_reasons),
            "coverage": dataset_contract_to_dict(self.coverage),
            "readiness_decision": self.readiness_decision,
            "validator_version": self.validator_version,
            "code_commit_sha": self.code_commit_sha,
            "code_worktree_clean": self.code_worktree_clean,
            "source_tree_sha256": self.source_tree_sha256,
            "readiness_digest": self.readiness_digest,
        }


@dataclass(frozen=True)
class _RuntimeCodeIdentity:
    commit_sha: Optional[str]
    worktree_clean: bool
    source_tree_sha256: Optional[str]


@dataclass
class _EvaluationState:
    manifest_path: Path
    manifest_payload: bytes
    manifest_sha256: str
    manifest: Mapping[str, Any]
    snapshots: Dict[str, ArtifactSnapshot]
    registry: GovernanceRegistry
    policy_references: Mapping[str, str]
    evaluated_at: datetime
    runtime_code: _RuntimeCodeIdentity


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _parse_timestamp(value: Any, name: str) -> datetime:
    if not isinstance(value, str):
        raise ContractValidationError(f"{name} must be an ISO 8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(f"{name} must be ISO 8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractValidationError(f"{name} must be timezone-aware")
    return parsed


def _git(
    repository_root: Path,
    arguments: Sequence[str],
) -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=str(repository_root),
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return completed.stdout.strip()


def _source_tree_digest(repository_root: Path) -> Optional[str]:
    values = []
    try:
        for directory in LOAD_BEARING_DIRECTORIES:
            root = repository_root / directory
            for path in sorted(root.rglob("*.py")):
                if path.is_file():
                    values.append(
                        {
                            "path": str(path.relative_to(repository_root)),
                            "sha256": _sha256_bytes(path.read_bytes()),
                        }
                    )
    except OSError:
        return None
    return _sha256_bytes(canonical_bytes(values))


def _runtime_code_provenance(repository_root: Path) -> _RuntimeCodeIdentity:
    commit = _git(
        repository_root,
        (
            "log",
            "-1",
            "--format=%H",
            "--",
            *LOAD_BEARING_DIRECTORIES,
        ),
    )
    status = _git(
        repository_root,
        (
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            *LOAD_BEARING_DIRECTORIES,
        ),
    )
    return _RuntimeCodeIdentity(
        commit_sha=commit if commit and len(commit) == 40 else None,
        worktree_clean=status == "",
        source_tree_sha256=_source_tree_digest(repository_root),
    )


def _stable_report_fields(
    *,
    manifest: Mapping[str, Any],
    manifest_sha256: str,
    hashes: Mapping[str, str],
    policy_references: Mapping[str, str],
    passed: Sequence[str],
    failed: Sequence[str],
    warnings: Sequence[str],
    blocking: Sequence[str],
    coverage: Mapping[str, Any],
    decision: str,
    runtime_code: _RuntimeCodeIdentity,
) -> Dict[str, Any]:
    target_ids = manifest.get("target_record_ids", ())
    if not isinstance(target_ids, list):
        target_ids = ()
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "target_dataset_id": str(
            manifest.get("target_dataset_id", "unresolved")
        ),
        "target_dataset_version": str(
            manifest.get("target_dataset_version", "unresolved")
        ),
        "target_lifecycle": str(
            manifest.get("target_lifecycle", "unresolved")
        ),
        "target_use": str(manifest.get("target_use", "unresolved")),
        "target_record_ids": list(target_ids),
        "target_mode": str(manifest.get("target_mode", "unresolved")),
        "requested_card_mode": str(
            manifest.get("requested_card_mode", "unresolved")
        ),
        "manifest_sha256": manifest_sha256,
        "evaluated_artifact_hashes": dict(sorted(hashes.items())),
        "policy_references": dict(sorted(policy_references.items())),
        "evaluation_timestamp": str(
            manifest.get("evaluation_timestamp", "unresolved")
        ),
        "passed_checks": list(passed),
        "failed_checks": list(failed),
        "warnings": list(warnings),
        "blocking_reasons": list(blocking),
        "coverage": dataset_contract_to_dict(coverage),
        "readiness_decision": decision,
        "validator_version": VALIDATOR_VERSION,
        "code_commit_sha": runtime_code.commit_sha,
        "code_worktree_clean": runtime_code.worktree_clean,
        "source_tree_sha256": runtime_code.source_tree_sha256,
    }


def _report(
    *,
    manifest: Mapping[str, Any],
    manifest_sha256: str,
    hashes: Mapping[str, str],
    policy_references: Mapping[str, str],
    passed: Sequence[str],
    failed: Sequence[str],
    warnings: Sequence[str],
    blocking: Sequence[str],
    coverage: Mapping[str, Any],
    decision: str,
    runtime_code: _RuntimeCodeIdentity,
) -> FreezeReadinessReport:
    stable = _stable_report_fields(
        manifest=manifest,
        manifest_sha256=manifest_sha256,
        hashes=hashes,
        policy_references=policy_references,
        passed=passed,
        failed=failed,
        warnings=warnings,
        blocking=blocking,
        coverage=coverage,
        decision=decision,
        runtime_code=runtime_code,
    )
    digest = _sha256_bytes(canonical_bytes(stable))
    return FreezeReadinessReport(
        report_id="freeze-" + digest[:16],
        schema_version=REPORT_SCHEMA_VERSION,
        target_dataset_id=stable["target_dataset_id"],
        target_dataset_version=stable["target_dataset_version"],
        target_lifecycle=stable["target_lifecycle"],
        target_use=stable["target_use"],
        target_record_ids=tuple(stable["target_record_ids"]),
        target_mode=stable["target_mode"],
        requested_card_mode=stable["requested_card_mode"],
        manifest_sha256=manifest_sha256,
        evaluated_artifact_hashes=dict(sorted(hashes.items())),
        policy_references=dict(sorted(policy_references.items())),
        evaluation_timestamp=stable["evaluation_timestamp"],
        passed_checks=tuple(passed),
        failed_checks=tuple(failed),
        warnings=tuple(warnings),
        blocking_reasons=tuple(blocking),
        coverage=dict(coverage),
        readiness_decision=decision,
        validator_version=VALIDATOR_VERSION,
        code_commit_sha=runtime_code.commit_sha,
        code_worktree_clean=runtime_code.worktree_clean,
        source_tree_sha256=runtime_code.source_tree_sha256,
        readiness_digest=digest,
    )


def _strict_manifest(data: Any) -> Dict[str, Any]:
    required = {
        "schema_version",
        "target_dataset_id",
        "target_dataset_version",
        "target_lifecycle",
        "target_use",
        "target_record_ids",
        "target_mode",
        "requested_card_mode",
        "engineering_test_only",
        "evaluation_timestamp",
        "protocol_version",
        "protocol_status",
        "preregistration_status",
        "code_commit_sha",
        "load_bearing_source_sha256",
        "artifacts",
    }
    if not isinstance(data, Mapping) or set(data) != required:
        raise ContractValidationError(
            "freeze readiness manifest fields are invalid"
        )
    manifest = dict(data)
    if manifest["schema_version"] != MANIFEST_SCHEMA_VERSION:
        raise ContractValidationError(
            "unsupported freeze readiness manifest schema"
        )
    for name in (
        "target_dataset_id",
        "target_dataset_version",
        "target_lifecycle",
        "target_use",
        "target_mode",
        "requested_card_mode",
        "evaluation_timestamp",
        "protocol_version",
        "protocol_status",
        "preregistration_status",
        "code_commit_sha",
        "load_bearing_source_sha256",
    ):
        if not isinstance(manifest[name], str) or not manifest[name].strip():
            raise ContractValidationError(f"{name} cannot be blank")
    target_ids = manifest["target_record_ids"]
    if (
        not isinstance(target_ids, list)
        or not target_ids
        or any(not isinstance(item, str) or not item.strip() for item in target_ids)
        or len(target_ids) != len(set(target_ids))
        or target_ids != sorted(target_ids)
    ):
        raise ContractValidationError(
            "target_record_ids must be a nonempty sorted unique array"
        )
    if manifest["target_mode"] not in (
        "benchmark_freeze",
        "synthetic_simulation",
    ):
        raise ContractValidationError("target_mode is unsupported")
    if manifest["requested_card_mode"] != "frozen":
        raise ContractValidationError(
            "release card mode is disabled until release governance exists"
        )
    if not isinstance(manifest["engineering_test_only"], bool):
        raise ContractValidationError(
            "engineering_test_only must be a boolean"
        )
    for name in ("code_commit_sha", "load_bearing_source_sha256"):
        value = manifest[name]
        expected_length = 40 if name == "code_commit_sha" else 64
        if len(value) != expected_length:
            raise ContractValidationError(f"{name} has invalid length")
        if any(character not in "0123456789abcdef" for character in value):
            raise ContractValidationError(f"{name} is not lowercase hexadecimal")
    if not isinstance(manifest["artifacts"], Mapping):
        raise ContractValidationError("artifacts manifest is missing")
    return manifest


def _artifact_entries(
    manifest_path: Path,
    manifest: Mapping[str, Any],
) -> Tuple[Dict[str, Path], Dict[str, str]]:
    artifacts = dict(manifest["artifacts"])
    allowed = set(REQUIRED_ARTIFACTS) | set(OPTIONAL_ARTIFACTS)
    if set(artifacts) - allowed:
        raise ContractValidationError(
            "artifacts manifest contains unsupported artefacts"
        )
    missing = set(REQUIRED_ARTIFACTS) - set(artifacts)
    if missing:
        raise _Incomplete(
            "required artifacts missing: " + ", ".join(sorted(missing))
        )
    paths = {}
    hashes = {}
    base = manifest_path.resolve().parent
    for name, item in artifacts.items():
        if not isinstance(item, Mapping) or set(item) != {"path", "sha256"}:
            raise ContractValidationError(
                f"artifact manifest entry is invalid: {name}"
            )
        reference = item["path"]
        digest = item["sha256"]
        if not isinstance(reference, str) or not reference.strip():
            raise ContractValidationError(f"artifact path missing: {name}")
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise ContractValidationError(f"artifact hash invalid: {name}")
        candidate = Path(reference)
        paths[name] = candidate if candidate.is_absolute() else base / candidate
        hashes[name] = digest
    return paths, hashes


def _read_snapshots(
    paths: Mapping[str, Path],
    expected_hashes: Mapping[str, str],
) -> Dict[str, ArtifactSnapshot]:
    snapshots = {}
    for name, path in paths.items():
        try:
            payload = path.read_bytes()
        except FileNotFoundError as exc:
            raise _Incomplete(f"required artifact missing: {name}") from exc
        except OSError as exc:
            raise _Incomplete(f"required artifact unreadable: {name}") from exc
        digest = _sha256_bytes(payload)
        if digest != expected_hashes[name]:
            raise ContractValidationError(f"artifact hash mismatch: {name}")
        snapshots[name] = ArtifactSnapshot(
            name=name,
            path=path.resolve(),
            payload=payload,
            sha256=digest,
            parsed=None,
        )
    return snapshots


def _replace_parsed(
    snapshots: Dict[str, ArtifactSnapshot],
    name: str,
    parsed: Any,
) -> Any:
    snapshot = snapshots[name]
    snapshots[name] = ArtifactSnapshot(
        name=snapshot.name,
        path=snapshot.path,
        payload=snapshot.payload,
        sha256=snapshot.sha256,
        parsed=parsed,
    )
    return parsed


def _raw(snapshots: Mapping[str, ArtifactSnapshot], name: str) -> Any:
    return parse_json_bytes(snapshots[name].payload, name)


def _parse_assignment_sidecar(
    snapshots: Mapping[str, ArtifactSnapshot],
    name: str,
    key: str,
) -> Mapping[str, Any]:
    raw = _raw(snapshots, name)
    if not isinstance(raw, Mapping) or set(raw) != {
        "schema_version",
        key,
    }:
        raise ContractValidationError(f"{name} fields are invalid")
    if raw["schema_version"] != EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION:
        raise ContractValidationError(f"{name} schema version is unsupported")
    if not isinstance(raw[key], list):
        raise ContractValidationError(f"{name}.{key} must be an array")
    return raw


def _validate_registry_target(
    manifest: Mapping[str, Any],
    registry: GovernanceRegistry,
    target_lifecycle: LifecycleClass,
) -> Tuple[Any, ...]:
    if registry.schema_version != EVIDENCE_BOUND_GOVERNANCE_SCHEMA_VERSION:
        raise ContractValidationError(
            "freeze requires evidence-bound governance schema 3.0.0"
        )
    if (
        registry.dataset_name != manifest["target_dataset_id"]
        or registry.dataset_version != manifest["target_dataset_version"]
    ):
        raise ContractValidationError(
            "target dataset identity/version does not match registry"
        )
    target_ids = tuple(manifest["target_record_ids"])
    registry_ids = tuple(sorted(item.candidate_id for item in registry.records))
    if registry_ids != target_ids:
        raise ContractValidationError(
            "registry record set does not exactly match target record IDs"
        )
    target_records = tuple(
        item
        for item in registry.records
        if item.lifecycle_class is target_lifecycle
        and item.split_eligibility
    )
    if tuple(sorted(item.candidate_id for item in target_records)) != target_ids:
        raise _NotReady(
            "target record coverage does not match lifecycle and eligibility"
        )
    target_use = manifest["target_use"]
    if target_use in registry.prohibited_uses:
        raise _NotReady("registry prohibits the exact target use")
    if target_use not in registry.intended_uses:
        raise _NotReady(
            "registry intended uses do not include the exact target use"
        )
    if registry.unresolved_fields:
        raise _NotReady("freeze target retains unresolved governance fields")
    if registry.status != "frozen":
        raise _NotReady("frozen card readiness requires frozen registry status")
    if any(
        item.workflow_state is not WorkflowState.FROZEN
        for item in target_records
    ):
        raise _NotReady(
            "every target record must complete the workflow before freeze"
        )
    if manifest["target_mode"] == "synthetic_simulation":
        if (
            not manifest["engineering_test_only"]
            or target_lifecycle is not LifecycleClass.ENGINEERING_FIXTURE
            or any(
                not item.source_provenance.project_generated_synthetic
                for item in target_records
            )
        ):
            raise _NotReady(
                "synthetic simulation requires engineering-only synthetic records"
            )
    else:
        if manifest["engineering_test_only"]:
            raise _NotReady(
                "engineering-only registry cannot receive benchmark readiness"
            )
        if target_lifecycle not in (
            LifecycleClass.PILOT_BENCHMARK,
            LifecycleClass.MAIN_BENCHMARK,
        ):
            raise _NotReady(
                "benchmark freeze requires pilot or main benchmark lifecycle"
            )
        restrictions = " ".join(
            registry.access_restrictions
            + registry.redistribution_restrictions
            + registry.prohibited_uses
        ).lower()
        if "engineering" in restrictions or "simulation" in restrictions:
            raise _NotReady(
                "registry restrictions prohibit ordinary benchmark use"
            )
    return target_records


def _validate_permissions(
    target_records: Sequence[Any],
    target_use: str,
    licence_policy: LicencePolicy,
) -> None:
    rule = licence_policy.target_use_rules.get(target_use)
    if rule is None:
        raise _NotReady("licence policy does not authorise the target use")
    for record in target_records:
        source = record.source_provenance
        if rule["analysis_required"] and not source.permission_to_analyse:
            raise _NotReady(
                f"record {record.candidate_id} lacks analysis permission"
            )
        if (
            rule["redistribution_required"]
            and not source.permission_to_redistribute
        ):
            raise _NotReady(
                f"record {record.candidate_id} lacks redistribution permission"
            )
        if (
            rule["annotation_publication_required"]
            and not source.permission_to_publish_annotations
        ):
            raise _NotReady(
                f"record {record.candidate_id} lacks annotation-publication permission"
            )
        if rule["provider_processing_required"]:
            if not record.privacy_review.provider_processing_permission:
                raise _NotReady(
                    f"record {record.candidate_id} lacks provider-processing permission"
                )
            consent = record.consent_record
            if consent.consent_required and (
                target_use not in consent.permitted_research_uses
                or target_use in consent.prohibited_uses
            ):
                raise _NotReady(
                    f"record {record.candidate_id} consent conflicts with provider processing"
                )


def _validate_annotation_temporal(
    bundle: Any,
    agreement: AgreementReport,
    evaluated_at: datetime,
) -> None:
    for assignment in bundle.assignments:
        if assignment.assigned_at > evaluated_at or (
            assignment.completed_at is not None
            and assignment.completed_at > evaluated_at
        ):
            raise _NotReady("annotation assignment evidence is future-dated")
    if any(item.completed_at > evaluated_at for item in bundle.annotations):
        raise _NotReady("annotation completion evidence is future-dated")
    if any(item.timestamp > evaluated_at for item in bundle.adjudications):
        raise _NotReady("adjudication evidence is future-dated")
    if any(
        item.finalisation_timestamp > evaluated_at
        for item in bundle.gold_annotations
    ):
        raise _NotReady("gold finalisation or QC evidence is future-dated")
    if agreement.generated_at > evaluated_at:
        raise _NotReady("agreement report evidence is future-dated")


def _validate_agreement(
    agreement: AgreementReport,
    bundle: Any,
    target_ids: Tuple[str, ...],
    annotation_bundle_sha256: str,
    target_mode: str,
) -> None:
    if (
        agreement.bundle_id != bundle.bundle_id
        or agreement.annotation_bundle_sha256 != annotation_bundle_sha256
    ):
        raise ContractValidationError(
            "agreement report references stale annotation evidence"
        )
    if agreement.target_record_ids != target_ids:
        raise ContractValidationError(
            "agreement report target records do not match"
        )
    if (
        agreement.lifecycle_class is not bundle.lifecycle_class
        or agreement.synthetic_simulation
        != (target_mode == "synthetic_simulation")
        or agreement.calculation_version != CALCULATION_VERSION
    ):
        raise ContractValidationError(
            "agreement report lifecycle, mode, or calculation version is stale"
        )
    recomputed = agreement_report(bundle)
    if agreement.record_pair_count != recomputed["record_pair_count"]:
        raise ContractValidationError(
            "agreement report pair count differs from recomputation"
        )
    if dataset_contract_to_dict(agreement.metrics) != dataset_contract_to_dict(
        recomputed["metrics"]
    ):
        raise ContractValidationError(
            "agreement report metrics differ from recomputation"
        )
    if agreement.warnings != recomputed["warnings"]:
        raise ContractValidationError(
            "agreement report warnings differ from recomputation"
        )


def _policy_references(
    lifecycle: LifecyclePolicy,
    privacy: PrivacyPolicy,
    licence: LicencePolicy,
    annotation: AnnotationPolicy,
    split_policy: Any,
    field_registry: SplitFieldRegistry,
    amendment: GovernanceAmendment,
) -> Mapping[str, str]:
    return {
        "lifecycle_policy": lifecycle.policy_version,
        "privacy_policy": privacy.policy_version,
        "licence_policy": licence.policy_version,
        "annotation_schema": annotation.schema_version,
        "split_policy": split_policy.policy_version,
        "split_field_registry": field_registry.registry_version,
        "governance_amendment": amendment.amendment_id,
    }


def _validate_amendment_versions(
    amendment: GovernanceAmendment,
    registry: GovernanceRegistry,
    lifecycle: LifecyclePolicy,
    privacy: PrivacyPolicy,
    licence: LicencePolicy,
    annotation: AnnotationPolicy,
    split_policy: Any,
    field_registry: SplitFieldRegistry,
    evaluated_at: datetime,
) -> None:
    if amendment.amendment_id != "phase1d-a1-evidence-binding":
        raise ContractValidationError(
            "Phase 1D-A.1 governance amendment is missing or stale"
        )
    actual = {
        "governance_schema": registry.schema_version,
        "lifecycle_policy": lifecycle.policy_version,
        "privacy_policy": privacy.policy_version,
        "licence_policy": licence.policy_version,
        "annotation_schema": annotation.schema_version,
        "split_policy": split_policy.policy_version,
        "split_field_registry": field_registry.registry_version,
        "freeze_manifest": MANIFEST_SCHEMA_VERSION,
        "readiness_report": REPORT_SCHEMA_VERSION,
    }
    if amendment.new_versions != actual:
        raise ContractValidationError(
            "amendment new versions do not match actual policy objects"
        )
    if amendment.recorded_at > evaluated_at:
        raise _NotReady("governance amendment evidence is future-dated")


def _parse_and_validate(
    manifest_path: Path,
    manifest_payload: bytes,
    manifest: Mapping[str, Any],
    snapshots: Dict[str, ArtifactSnapshot],
    runtime_code: _RuntimeCodeIdentity,
) -> Tuple[_EvaluationState, Dict[str, Any], Sequence[str]]:
    evaluated_at = _parse_timestamp(
        manifest["evaluation_timestamp"], "evaluation_timestamp"
    )
    target_lifecycle = LifecycleClass(manifest["target_lifecycle"])
    registry = _replace_parsed(
        snapshots,
        "governance_registry",
        governance_registry_from_dict(_raw(snapshots, "governance_registry")),
    )
    target_records = _validate_registry_target(
        manifest, registry, target_lifecycle
    )
    lifecycle = _replace_parsed(
        snapshots,
        "lifecycle_policy",
        lifecycle_policy_from_dict(_raw(snapshots, "lifecycle_policy")),
    )
    privacy = _replace_parsed(
        snapshots,
        "privacy_policy",
        privacy_policy_from_dict(_raw(snapshots, "privacy_policy")),
    )
    licence = _replace_parsed(
        snapshots,
        "licence_policy",
        licence_policy_from_dict(_raw(snapshots, "licence_policy")),
    )
    annotation_policy = _replace_parsed(
        snapshots,
        "annotation_schema",
        annotation_policy_from_dict(_raw(snapshots, "annotation_schema")),
    )
    split_policy = _replace_parsed(
        snapshots,
        "split_policy",
        split_policy_from_dict(_raw(snapshots, "split_policy")),
    )
    if split_policy.policy_version != "3.0.0":
        raise ContractValidationError(
            "freeze requires split policy version 3.0.0"
        )
    field_registry = _replace_parsed(
        snapshots,
        "split_field_registry",
        split_field_registry_from_dict(
            _raw(snapshots, "split_field_registry")
        ),
    )
    if split_policy.field_registry_version != field_registry.registry_version:
        raise ContractValidationError(
            "split policy references a different field registry"
        )
    for field in (
        tuple(split_policy.grouping_fields)
        + tuple(split_policy.balancing_fields)
    ):
        definition = field_registry.by_id.get(field)
        if definition is None:
            raise ContractValidationError(
                f"split field registry does not define {field}"
            )
        expected_behaviour = (
            "grouping"
            if field in split_policy.grouping_fields
            else "balancing"
        )
        if definition.behaviour not in (expected_behaviour, "both"):
            raise ContractValidationError(
                f"split field {field} has incompatible executable behaviour"
            )
        if (
            split_policy.deterministic_algorithm_version
            not in definition.algorithm_compatibility
        ):
            raise ContractValidationError(
                f"split field {field} is incompatible with the algorithm"
            )
    amendment = _replace_parsed(
        snapshots,
        "governance_amendment",
        governance_amendment_from_dict(
            _raw(snapshots, "governance_amendment")
        ),
    )
    policy_refs = _policy_references(
        lifecycle,
        privacy,
        licence,
        annotation_policy,
        split_policy,
        field_registry,
        amendment,
    )
    _validate_amendment_versions(
        amendment,
        registry,
        lifecycle,
        privacy,
        licence,
        annotation_policy,
        split_policy,
        field_registry,
        evaluated_at,
    )
    validate_governance_registry_at(
        registry,
        evaluated_at=evaluated_at,
        intended_use=manifest["target_use"],
    )
    try:
        validate_governance_temporal_authority(
            registry,
            evaluated_at=evaluated_at,
            exception_authority_roles=privacy.exception_authority_roles,
        )
    except ContractValidationError as exc:
        raise _NotReady(str(exc)) from exc
    _validate_permissions(target_records, manifest["target_use"], licence)
    lineage = _replace_parsed(
        snapshots,
        "lifecycle_lineage",
        lifecycle_lineage_from_dict(_raw(snapshots, "lifecycle_lineage")),
    )
    validate_lifecycle_lineage(
        lineage,
        registry,
        lifecycle,
        registry_sha256=snapshots["governance_registry"].sha256,
        evaluated_at=evaluated_at,
    )
    if (
        manifest["target_mode"] == "synthetic_simulation"
        and lineage.lineage_mode != "synthetic_simulation"
    ):
        raise ContractValidationError(
            "synthetic fixture lineage must be explicitly simulated"
        )
    if (
        lineage.lineage_mode == "historical"
        and "previous_governance_registry" not in snapshots
    ):
        raise _Incomplete(
            "historical lifecycle validation requires previous registry evidence"
        )
    if "previous_governance_registry" in snapshots:
        previous = snapshots["previous_governance_registry"]
        if previous.sha256 != lineage.previous_registry_sha256:
            raise ContractValidationError(
                "previous registry digest does not match lifecycle lineage"
            )
        previous_registry = _replace_parsed(
            snapshots,
            "previous_governance_registry",
            governance_registry_from_dict(
                _raw(snapshots, "previous_governance_registry")
            ),
        )
        previous_by_id = {
            item.candidate_id: item for item in previous_registry.records
        }
        current_by_id = {
            item.candidate_id: item for item in registry.records
        }
        if not set(previous_by_id).issubset(current_by_id):
            raise ContractValidationError(
                "lifecycle history cannot drop prior governed records"
            )
        lineage_by_id = {
            item.record_id: item for item in lineage.records
        }
        for record_id, old in previous_by_id.items():
            current = current_by_id[record_id]
            evidence = lineage_by_id[record_id]
            if evidence.previous_record_sha256 != hashlib.sha256(
                canonical_bytes(old)
            ).hexdigest():
                raise ContractValidationError(
                    f"record {record_id} prior-state digest does not match"
                )
            if (
                old.origin_lifecycle_class
                is not current.origin_lifecycle_class
                or old.source_provenance.source_id
                != current.source_provenance.source_id
                or old.source_provenance.source_fingerprint
                != current.source_provenance.source_fingerprint
            ):
                raise ContractValidationError(
                    f"record {record_id} immutable origin was replaced"
                )
            if tuple(current.lifecycle_transitions[: len(old.lifecycle_transitions)]) != tuple(
                old.lifecycle_transitions
            ) or tuple(current.workflow_history[: len(old.workflow_history)]) != tuple(
                old.workflow_history
            ) or tuple(
                current.workflow_transition_records[
                    : len(old.workflow_transition_records)
                ]
            ) != tuple(old.workflow_transition_records):
                raise ContractValidationError(
                    f"record {record_id} lifecycle history was truncated or rewritten"
                )
            actual_changed_fields = {
                definition.name
                for definition in fields(old)
                if getattr(old, definition.name)
                != getattr(current, definition.name)
            }
            if set(evidence.changed_fields) != actual_changed_fields:
                raise ContractValidationError(
                    f"record {record_id} declared changed fields do not "
                    "match prior-state evidence"
                )
            if (
                old.workflow_state is WorkflowState.FROZEN
                and current != old
                and registry.dataset_version == previous_registry.dataset_version
            ):
                raise ContractValidationError(
                    f"frozen record {record_id} changed without a new dataset version"
                )

    bundle = _replace_parsed(
        snapshots,
        "annotation_bundle",
        annotation_bundle_from_dict(_raw(snapshots, "annotation_bundle")),
    )
    if (
        bundle.schema_version != EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION
        or bundle.lifecycle_class is not target_lifecycle
    ):
        raise ContractValidationError(
            "annotation bundle schema/lifecycle does not match target"
        )
    target_ids = tuple(manifest["target_record_ids"])
    if tuple(sorted({item.record_id for item in bundle.annotations})) != target_ids:
        raise ContractValidationError(
            "annotation bundle coverage does not match target records"
        )
    assignments_sidecar = _parse_assignment_sidecar(
        snapshots, "annotation_assignments", "assignments"
    )
    adjudications_sidecar = _parse_assignment_sidecar(
        snapshots, "adjudications", "adjudications"
    )
    gold_sidecar = _parse_assignment_sidecar(
        snapshots, "gold_records", "gold_records"
    )
    if assignments_sidecar["assignments"] != dataset_contract_to_dict(
        bundle.assignments
    ):
        raise ContractValidationError(
            "annotation assignment artifact does not match bundle"
        )
    if adjudications_sidecar["adjudications"] != dataset_contract_to_dict(
        bundle.adjudications
    ):
        raise ContractValidationError(
            "adjudication artifact does not match bundle"
        )
    if gold_sidecar["gold_records"] != dataset_contract_to_dict(
        bundle.gold_annotations
    ):
        raise ContractValidationError(
            "gold artifact does not match annotation bundle"
        )
    _replace_parsed(
        snapshots, "annotation_assignments", tuple(bundle.assignments)
    )
    _replace_parsed(
        snapshots, "adjudications", tuple(bundle.adjudications)
    )
    _replace_parsed(
        snapshots, "gold_records", tuple(bundle.gold_annotations)
    )
    agreement = _replace_parsed(
        snapshots,
        "agreement_report",
        agreement_report_from_dict(_raw(snapshots, "agreement_report")),
    )
    _validate_agreement(
        agreement,
        bundle,
        target_ids,
        snapshots["annotation_bundle"].sha256,
        manifest["target_mode"],
    )
    _validate_annotation_temporal(bundle, agreement, evaluated_at)

    split_artifact = _replace_parsed(
        snapshots,
        "split_assignments",
        split_assignment_artifact_from_dict(
            _raw(snapshots, "split_assignments")
        ),
    )
    if (
        split_artifact.dataset_id != registry.dataset_name
        or split_artifact.dataset_version != registry.dataset_version
        or split_artifact.policy_version != split_policy.policy_version
        or split_artifact.field_registry_version
        != field_registry.registry_version
        or split_artifact.algorithm_version
        != split_policy.deterministic_algorithm_version
        or split_artifact.target_record_ids != target_ids
    ):
        raise ContractValidationError(
            "split assignment artifact identity is stale or inconsistent"
        )
    if split_artifact.generated_at > evaluated_at:
        raise _NotReady("split planning evidence is future-dated")
    previous_assignments = ()
    replacement_declared = split_policy.previous_assignment_sha256 is not None
    if replacement_declared:
        if "prior_split_assignments" not in snapshots:
            raise _Incomplete(
                "protected reassignment requires prior assignment evidence"
            )
        amendment_timestamp = split_policy.amendment_timestamp
        if amendment_timestamp is None:
            raise ContractValidationError(
                "protected reassignment amendment timestamp is missing"
            )
        if amendment_timestamp > evaluated_at:
            raise _NotReady(
                "split policy amendment evidence is future-dated"
            )
        prior = _replace_parsed(
            snapshots,
            "prior_split_assignments",
            split_assignment_artifact_from_dict(
                _raw(snapshots, "prior_split_assignments")
            ),
        )
        if (
            prior.dataset_id != split_artifact.dataset_id
            or prior.dataset_version != split_artifact.dataset_version
            or prior.target_record_ids != target_ids
            or prior.assignment_set_sha256
            != split_policy.previous_assignment_sha256
            or prior.policy_version != split_policy.previous_policy_version
            or split_artifact.policy_version == prior.policy_version
        ):
            raise ContractValidationError(
                "prior assignment evidence is stale or from another lineage"
            )
        if prior.generated_at > evaluated_at:
            raise _NotReady("prior assignment evidence is future-dated")
        if (
            prior.generated_at > amendment_timestamp
            or amendment_timestamp > split_artifact.generated_at
        ):
            raise ContractValidationError(
                "protected reassignment evidence has impossible temporal order"
            )
        previous_assignments = prior.assignments
    elif "prior_split_assignments" in snapshots:
        raise ContractValidationError(
            "prior assignment artifact is present without replacement intent"
        )
    generated_assignments, generated_report = plan_split(
        registry,
        split_policy,
        previous_assignments=previous_assignments,
    )
    if dataset_contract_to_dict(
        split_artifact.assignments
    ) != dataset_contract_to_dict(generated_assignments):
        raise ContractValidationError(
            "split assignments do not match executable policy"
        )
    if split_artifact.balance_report != generated_report:
        raise ContractValidationError(
            "stored split allocation report differs from recomputation"
        )

    stored_leakage = _replace_parsed(
        snapshots,
        "leakage_audit",
        leakage_audit_from_dict(_raw(snapshots, "leakage_audit")),
    )
    if (
        stored_leakage.dataset_id != registry.dataset_name
        or stored_leakage.dataset_version != registry.dataset_version
    ):
        raise ContractValidationError(
            "leakage audit dataset identity does not match"
        )
    if stored_leakage.timestamp > evaluated_at:
        raise _NotReady("leakage audit evidence is future-dated")
    if (
        stored_leakage.near_duplicate_threshold
        != split_policy.leakage_threshold
        or stored_leakage.shingle_size != TOKEN_SHINGLE_SIZE
        or stored_leakage.exclusion_rules
    ):
        raise ContractValidationError(
            "leakage audit parameters differ from the governed complete audit"
        )
    recomputed = audit_leakage(
        registry,
        split_artifact.assignments,
        near_duplicate_threshold=stored_leakage.near_duplicate_threshold,
        executed_at=stored_leakage.timestamp,
        shingle_size=stored_leakage.shingle_size,
        exclusion_rules=stored_leakage.exclusion_rules,
    )
    if dataset_contract_to_dict(stored_leakage) != dataset_contract_to_dict(
        recomputed
    ):
        raise ContractValidationError(
            "stored leakage result differs from complete recomputation"
        )
    dimensions = {item.dimension: item for item in recomputed.dimensions}
    if set(dimensions) != REQUIRED_LEAKAGE_DIMENSIONS or any(
        not dimensions[name].executed
        or dimensions[name].coverage != 1
        or dimensions[name].status != "pass"
        for name in REQUIRED_LEAKAGE_DIMENSIONS
    ):
        raise _NotReady(
            "leakage audit required dimensions are skipped, qualified, or incomplete"
        )
    finding_count = sum(item.finding_count for item in recomputed.dimensions)
    if (
        not recomputed.passed
        or recomputed.qualification_status != "unqualified_pass"
        or recomputed.coverage_ratio != 1
        or recomputed.uninspectable_record_count
        or recomputed.missing_coverage_reasons
        or finding_count
    ):
        raise _NotReady(
            "leakage audit is failed, qualified, incomplete, or has blocking findings"
        )

    prereg = _replace_parsed(
        snapshots,
        "preregistration",
        preregistration_snapshot_from_dict(_raw(snapshots, "preregistration")),
    )
    protocol = _raw(snapshots, "protocol")
    if not isinstance(protocol, Mapping):
        raise ContractValidationError("protocol must be an object")
    _replace_parsed(snapshots, "protocol", protocol)
    if (
        protocol.get("protocol_version") != manifest["protocol_version"]
        or protocol.get("status") != manifest["protocol_status"]
        or manifest["protocol_version"] != "0.1.0"
        or manifest["protocol_status"] != "draft_pre_registration"
    ):
        raise ContractValidationError(
            "research protocol identity or status changed unexpectedly"
        )
    if (
        prereg.status != manifest["preregistration_status"]
        or prereg.status != "preregistration_candidate"
        or prereg.protocol_version != manifest["protocol_version"]
    ):
        raise ContractValidationError(
            "preregistration identity or candidate status changed"
        )
    if prereg.creation_timestamp > evaluated_at:
        raise _NotReady("preregistration evidence is future-dated")
    if prereg.protocol_sha256 != snapshots["protocol"].sha256:
        raise ContractValidationError(
            "preregistration protocol reference is stale"
        )
    if (
        prereg.annotation_schema_sha256
        != snapshots["annotation_schema"].sha256
        or prereg.split_policy_sha256 != snapshots["split_policy"].sha256
    ):
        raise ContractValidationError(
            "preregistration governance references are stale"
        )
    policy_hash_values = {
        item.rsplit(":", 1)[1] for item in prereg.dataset_policy_hashes
    }
    required_policy_hashes = {
        snapshots["lifecycle_policy"].sha256,
        snapshots["privacy_policy"].sha256,
        snapshots["licence_policy"].sha256,
        snapshots["split_field_registry"].sha256,
    }
    if not required_policy_hashes.issubset(policy_hash_values):
        raise ContractValidationError(
            "preregistration policy references are stale"
        )

    if not runtime_code.worktree_clean:
        raise _NotReady(
            "load-bearing research code has uncommitted modifications"
        )
    if runtime_code.commit_sha != manifest["code_commit_sha"]:
        raise ContractValidationError(
            "recorded code commit differs from runtime code state"
        )
    if (
        runtime_code.source_tree_sha256
        != manifest["load_bearing_source_sha256"]
    ):
        raise ContractValidationError(
            "load-bearing source-tree digest differs from recorded code state"
        )
    coverage = {
        "required_artifact_count": len(REQUIRED_ARTIFACTS),
        "verified_artifact_count": len(snapshots),
        "target_record_count": len(target_ids),
        "annotation_record_count": len(
            {item.record_id for item in bundle.annotations}
        ),
        "agreement_record_count": len(agreement.target_record_ids),
        "leakage_eligible_record_count": recomputed.eligible_record_count,
        "leakage_inspected_record_count": recomputed.inspected_record_count,
        "leakage_coverage_ratio": str(recomputed.coverage_ratio),
        "split_target_counts": generated_report["target_counts"],
        "split_actual_counts": generated_report["actual_counts"],
    }
    state = _EvaluationState(
        manifest_path=manifest_path,
        manifest_payload=manifest_payload,
        manifest_sha256=_sha256_bytes(manifest_payload),
        manifest=manifest,
        snapshots=snapshots,
        registry=registry,
        policy_references=policy_refs,
        evaluated_at=evaluated_at,
        runtime_code=runtime_code,
    )
    passed = (
        "manifest_schema",
        "artifact_completeness",
        "artifact_hash_integrity",
        "typed_policy_integrity",
        "target_semantics",
        "governance_temporal_authority",
        "lifecycle_lineage",
        "annotation_adjudication_gold_integrity",
        "agreement_recomputation",
        "split_policy_execution",
        "leakage_complete_recomputation",
        "preregistration_reference_integrity",
        "runtime_code_provenance",
    )
    return state, coverage, passed


def _evaluate_internal(
    manifest_path: Path,
    *,
    repository_root: Optional[Path],
) -> Tuple[FreezeReadinessReport, Optional[_EvaluationState]]:
    root = (
        repository_root.resolve()
        if repository_root is not None
        else Path(__file__).resolve().parents[1]
    )
    runtime_code = _runtime_code_provenance(root)
    try:
        manifest_payload = manifest_path.read_bytes()
    except FileNotFoundError:
        return (
            _report(
                manifest={},
                manifest_sha256="",
                hashes={},
                policy_references={},
                passed=(),
                failed=("manifest_completeness",),
                warnings=(),
                blocking=("freeze readiness manifest was not found",),
                coverage={},
                decision="incomplete",
                runtime_code=runtime_code,
            ),
            None,
        )
    except OSError:
        return (
            _report(
                manifest={},
                manifest_sha256="",
                hashes={},
                policy_references={},
                passed=(),
                failed=("manifest_parse",),
                warnings=(),
                blocking=("freeze readiness manifest could not be read",),
                coverage={},
                decision="invalid",
                runtime_code=runtime_code,
            ),
            None,
        )
    manifest_sha = _sha256_bytes(manifest_payload)
    try:
        manifest = _strict_manifest(
            parse_json_bytes(manifest_payload, "freeze readiness manifest")
        )
        paths, expected_hashes = _artifact_entries(manifest_path, manifest)
        snapshots = _read_snapshots(paths, expected_hashes)
        state, coverage, passed = _parse_and_validate(
            manifest_path,
            manifest_payload,
            manifest,
            snapshots,
            runtime_code,
        )
    except _Incomplete as exc:
        return (
            _report(
                manifest=locals().get("manifest", {}),
                manifest_sha256=manifest_sha,
                hashes={
                    name: snapshot.sha256
                    for name, snapshot in locals().get("snapshots", {}).items()
                },
                policy_references={},
                passed=("manifest_schema",),
                failed=("artifact_completeness",),
                warnings=(),
                blocking=(str(exc),),
                coverage={},
                decision="incomplete",
                runtime_code=runtime_code,
            ),
            None,
        )
    except _NotReady as exc:
        policy_refs = locals().get("policy_refs", {})
        return (
            _report(
                manifest=locals().get("manifest", {}),
                manifest_sha256=manifest_sha,
                hashes={
                    name: snapshot.sha256
                    for name, snapshot in locals().get("snapshots", {}).items()
                },
                policy_references=policy_refs,
                passed=("manifest_schema", "artifact_hash_integrity"),
                failed=("governance_readiness",),
                warnings=(),
                blocking=(str(exc),),
                coverage={},
                decision="not_ready",
                runtime_code=runtime_code,
            ),
            None,
        )
    except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
        failure = (
            "artifact_hash_integrity"
            if str(exc).startswith("artifact hash mismatch")
            else "semantic_or_cryptographic_integrity"
        )
        return (
            _report(
                manifest=locals().get("manifest", {}),
                manifest_sha256=manifest_sha,
                hashes={
                    name: snapshot.sha256
                    for name, snapshot in locals().get("snapshots", {}).items()
                },
                policy_references={},
                passed=(),
                failed=(failure,),
                warnings=(),
                blocking=(str(exc),),
                coverage={},
                decision="invalid",
                runtime_code=runtime_code,
            ),
            None,
        )
    report = _report(
        manifest=manifest,
        manifest_sha256=manifest_sha,
        hashes={name: item.sha256 for name, item in snapshots.items()},
        policy_references=state.policy_references,
        passed=passed,
        failed=(),
        warnings=(),
        blocking=(),
        coverage=coverage,
        decision="ready",
        runtime_code=runtime_code,
    )
    return report, state


def evaluate_freeze_readiness(
    manifest_path: Path,
    *,
    repository_root: Optional[Path] = None,
) -> FreezeReadinessReport:
    """Evaluate the read-once artifact graph without mutating any input."""
    report, _ = _evaluate_internal(
        manifest_path,
        repository_root=repository_root,
    )
    return report


def build_verified_freeze_context(
    manifest_path: Path,
    *,
    repository_root: Optional[Path] = None,
) -> VerifiedFreezeContext:
    report, state = _evaluate_internal(
        manifest_path,
        repository_root=repository_root,
    )
    if state is None or report.readiness_decision != "ready":
        reason = (
            report.blocking_reasons[0]
            if report.blocking_reasons
            else "freeze readiness did not pass"
        )
        raise ContractValidationError(
            f"VerifiedFreezeContext requires ready evidence: {reason}"
        )
    manifest = state.manifest
    return VerifiedFreezeContext(
        manifest_path=state.manifest_path.resolve(),
        manifest_payload=state.manifest_payload,
        manifest_sha256=state.manifest_sha256,
        artifacts=state.snapshots,
        target_dataset_id=manifest["target_dataset_id"],
        target_dataset_version=manifest["target_dataset_version"],
        target_lifecycle=manifest["target_lifecycle"],
        target_use=manifest["target_use"],
        target_record_ids=tuple(manifest["target_record_ids"]),
        target_mode=manifest["target_mode"],
        requested_card_mode=manifest["requested_card_mode"],
        evaluated_at=state.evaluated_at,
        protocol_version=manifest["protocol_version"],
        policy_references=state.policy_references,
        code_commit_sha=state.runtime_code.commit_sha,
        code_worktree_clean=state.runtime_code.worktree_clean,
        source_tree_sha256=state.runtime_code.source_tree_sha256,
        registry=state.registry,
        readiness_report=report,
    )


def load_freeze_readiness_report(path: Path) -> FreezeReadinessReport:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContractValidationError(
            "freeze readiness report was not found"
        ) from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(
            "freeze readiness report could not be parsed safely"
        ) from exc
    required = set(
        FreezeReadinessReport.__dataclass_fields__
    )
    if not isinstance(raw, Mapping) or set(raw) != required:
        raise ContractValidationError(
            "freeze readiness report fields are invalid"
        )
    stable = dict(raw)
    supplied_digest = stable.pop("readiness_digest")
    supplied_report_id = stable.pop("report_id")
    digest = _sha256_bytes(canonical_bytes(stable))
    if digest != supplied_digest:
        raise ContractValidationError(
            "freeze readiness report digest does not match"
        )
    if supplied_report_id != "freeze-" + digest[:16]:
        raise ContractValidationError(
            "freeze readiness report ID does not match digest"
        )
    return FreezeReadinessReport(
        report_id=raw["report_id"],
        schema_version=raw["schema_version"],
        target_dataset_id=raw["target_dataset_id"],
        target_dataset_version=raw["target_dataset_version"],
        target_lifecycle=raw["target_lifecycle"],
        target_use=raw["target_use"],
        target_record_ids=tuple(raw["target_record_ids"]),
        target_mode=raw["target_mode"],
        requested_card_mode=raw["requested_card_mode"],
        manifest_sha256=raw["manifest_sha256"],
        evaluated_artifact_hashes=dict(raw["evaluated_artifact_hashes"]),
        policy_references=dict(raw["policy_references"]),
        evaluation_timestamp=raw["evaluation_timestamp"],
        passed_checks=tuple(raw["passed_checks"]),
        failed_checks=tuple(raw["failed_checks"]),
        warnings=tuple(raw["warnings"]),
        blocking_reasons=tuple(raw["blocking_reasons"]),
        coverage=dict(raw["coverage"]),
        readiness_decision=raw["readiness_decision"],
        validator_version=raw["validator_version"],
        code_commit_sha=raw["code_commit_sha"],
        code_worktree_clean=raw["code_worktree_clean"],
        source_tree_sha256=raw["source_tree_sha256"],
        readiness_digest=raw["readiness_digest"],
    )
