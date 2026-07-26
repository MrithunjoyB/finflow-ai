"""Cross-artifact validation for governed dataset freeze and release decisions."""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    HARDENED_ANNOTATION_SCHEMA_VERSION,
    HARDENED_GOVERNANCE_SCHEMA_VERSION,
    LifecycleClass,
    WorkflowState,
    dataset_contract_to_dict,
    load_annotation_bundle,
    load_governance_registry,
    load_preregistration_snapshot,
    load_split_assignments,
    load_split_policy,
)

from .governance import validate_governance_registry_at
from .leakage import audit_leakage
from .splits import plan_split


VALIDATOR_VERSION = "1.0.0"
MANIFEST_SCHEMA_VERSION = "1.0.0"
REPORT_SCHEMA_VERSION = "1.0.0"
REQUIRED_ARTIFACTS = (
    "governance_registry",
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
    "split_assignments",
    "leakage_audit",
    "governance_amendment",
    "preregistration",
    "protocol",
)


@dataclass(frozen=True)
class FreezeReadinessReport:
    report_id: str
    schema_version: str
    target_dataset_id: str
    target_dataset_version: str
    target_lifecycle: str
    evaluated_artifact_hashes: Mapping[str, str]
    evaluation_timestamp: str
    passed_checks: Tuple[str, ...]
    failed_checks: Tuple[str, ...]
    warnings: Tuple[str, ...]
    blocking_reasons: Tuple[str, ...]
    coverage: Mapping[str, Any]
    readiness_decision: str
    validator_version: str
    code_commit_sha: Optional[str]
    readiness_digest: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id": self.report_id,
            "schema_version": self.schema_version,
            "target_dataset_id": self.target_dataset_id,
            "target_dataset_version": self.target_dataset_version,
            "target_lifecycle": self.target_lifecycle,
            "evaluated_artifact_hashes": dict(
                sorted(self.evaluated_artifact_hashes.items())
            ),
            "evaluation_timestamp": self.evaluation_timestamp,
            "passed_checks": list(self.passed_checks),
            "failed_checks": list(self.failed_checks),
            "warnings": list(self.warnings),
            "blocking_reasons": list(self.blocking_reasons),
            "coverage": dataset_contract_to_dict(self.coverage),
            "readiness_decision": self.readiness_decision,
            "validator_version": self.validator_version,
            "code_commit_sha": self.code_commit_sha,
            "readiness_digest": self.readiness_digest,
        }


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        dataset_contract_to_dict(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ContractValidationError(
            "evaluation_timestamp must be an ISO 8601 string"
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(
            "evaluation_timestamp must be ISO 8601"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractValidationError(
            "evaluation_timestamp must be timezone-aware"
        )
    return parsed


def _read_json(path: Path, description: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ContractValidationError(f"{description} was not found") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(
            f"{description} could not be parsed safely"
        ) from exc


def _current_commit(repository_root: Path) -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repository_root),
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    value = completed.stdout.strip()
    return value if len(value) == 40 else None


def _report(
    *,
    manifest: Mapping[str, Any],
    hashes: Mapping[str, str],
    passed: Sequence[str],
    failed: Sequence[str],
    warnings: Sequence[str],
    blocking: Sequence[str],
    coverage: Mapping[str, Any],
    decision: str,
    code_commit_sha: Optional[str],
) -> FreezeReadinessReport:
    stable = {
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
        "evaluated_artifact_hashes": dict(sorted(hashes.items())),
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
        "code_commit_sha": code_commit_sha,
    }
    digest = _sha256_bytes(_canonical_bytes(stable))
    return FreezeReadinessReport(
        report_id="freeze-" + digest[:16],
        schema_version=REPORT_SCHEMA_VERSION,
        target_dataset_id=stable["target_dataset_id"],
        target_dataset_version=stable["target_dataset_version"],
        target_lifecycle=stable["target_lifecycle"],
        evaluated_artifact_hashes=dict(sorted(hashes.items())),
        evaluation_timestamp=stable["evaluation_timestamp"],
        passed_checks=tuple(passed),
        failed_checks=tuple(failed),
        warnings=tuple(warnings),
        blocking_reasons=tuple(blocking),
        coverage=dict(coverage),
        readiness_decision=decision,
        validator_version=VALIDATOR_VERSION,
        code_commit_sha=code_commit_sha,
        readiness_digest=digest,
    )


def _artifact_paths(
    manifest_path: Path,
    manifest: Mapping[str, Any],
) -> Tuple[Dict[str, Path], Dict[str, str], Tuple[str, ...]]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        return {}, {}, ("artifacts manifest is missing",)
    paths: Dict[str, Path] = {}
    expected_hashes: Dict[str, str] = {}
    missing = []
    base = manifest_path.resolve().parent
    for name in REQUIRED_ARTIFACTS:
        item = artifacts.get(name)
        if not isinstance(item, Mapping):
            missing.append(f"required artifact missing: {name}")
            continue
        reference = item.get("path")
        digest = item.get("sha256")
        if not isinstance(reference, str) or not reference.strip():
            missing.append(f"artifact path missing: {name}")
            continue
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            missing.append(f"artifact hash missing or invalid: {name}")
            continue
        candidate = Path(reference)
        paths[name] = candidate if candidate.is_absolute() else base / candidate
        expected_hashes[name] = digest
    return paths, expected_hashes, tuple(missing)


def evaluate_freeze_readiness(
    manifest_path: Path,
    *,
    repository_root: Optional[Path] = None,
) -> FreezeReadinessReport:
    """Evaluate a complete artefact graph without mutating any input."""
    try:
        raw_manifest = _read_json(manifest_path, "freeze readiness manifest")
    except ContractValidationError as exc:
        return _report(
            manifest={},
            hashes={},
            passed=(),
            failed=("manifest_parse",),
            warnings=(),
            blocking=(str(exc),),
            coverage={},
            decision="invalid",
            code_commit_sha=None,
        )
    if not isinstance(raw_manifest, Mapping):
        raw_manifest = {}
    manifest = dict(raw_manifest)
    root = (
        repository_root.resolve()
        if repository_root is not None
        else Path(__file__).resolve().parents[1]
    )
    code_sha = _current_commit(root)
    if manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        return _report(
            manifest=manifest,
            hashes={},
            passed=(),
            failed=("manifest_schema",),
            warnings=(),
            blocking=("unsupported freeze readiness manifest schema",),
            coverage={},
            decision="invalid",
            code_commit_sha=code_sha,
        )
    paths, expected_hashes, missing = _artifact_paths(
        manifest_path,
        manifest,
    )
    if missing:
        return _report(
            manifest=manifest,
            hashes=expected_hashes,
            passed=("manifest_schema",),
            failed=("artifact_completeness",),
            warnings=(),
            blocking=missing,
            coverage={
                "required_artifact_count": len(REQUIRED_ARTIFACTS),
                "supplied_artifact_count": len(paths),
            },
            decision="incomplete",
            code_commit_sha=code_sha,
        )

    actual_hashes: Dict[str, str] = {}
    hash_failures = []
    for name in REQUIRED_ARTIFACTS:
        try:
            actual_hashes[name] = _sha256_bytes(paths[name].read_bytes())
        except OSError:
            hash_failures.append(f"required artifact unreadable: {name}")
            continue
        if actual_hashes[name] != expected_hashes[name]:
            hash_failures.append(f"artifact hash mismatch: {name}")
    if hash_failures:
        return _report(
            manifest=manifest,
            hashes=actual_hashes,
            passed=("manifest_schema", "artifact_completeness"),
            failed=("artifact_hash_integrity",),
            warnings=(),
            blocking=hash_failures,
            coverage={
                "required_artifact_count": len(REQUIRED_ARTIFACTS),
                "verified_artifact_count": len(actual_hashes),
            },
            decision="invalid",
            code_commit_sha=code_sha,
        )

    passed = [
        "manifest_schema",
        "artifact_completeness",
        "artifact_hash_integrity",
    ]
    failed = []
    blocking = []
    warnings = []
    coverage: Dict[str, Any] = {
        "required_artifact_count": len(REQUIRED_ARTIFACTS),
        "verified_artifact_count": len(actual_hashes),
    }
    try:
        evaluated_at = _parse_timestamp(
            manifest.get("evaluation_timestamp")
        )
        target_lifecycle = LifecycleClass(
            manifest.get("target_lifecycle")
        )
        if target_lifecycle not in (
            LifecycleClass.PILOT_BENCHMARK,
            LifecycleClass.MAIN_BENCHMARK,
        ):
            raise ContractValidationError(
                "freeze target must be pilot_benchmark or main_benchmark"
            )
        target_use = manifest.get("target_use")
        if not isinstance(target_use, str) or not target_use.strip():
            raise ContractValidationError("target_use cannot be blank")

        registry = load_governance_registry(paths["governance_registry"])
        if registry.schema_version != HARDENED_GOVERNANCE_SCHEMA_VERSION:
            raise ContractValidationError(
                "freeze requires hardened governance schema 2.0.0"
            )
        if registry.dataset_name != manifest.get("target_dataset_id"):
            raise ContractValidationError(
                "target dataset identity does not match registry"
            )
        if registry.dataset_version != manifest.get(
            "target_dataset_version"
        ):
            raise ContractValidationError(
                "target dataset version does not match registry"
            )
        validate_governance_registry_at(
            registry,
            evaluated_at=evaluated_at,
            intended_use=target_use,
        )
        if registry.unresolved_fields:
            raise ContractValidationError(
                "freeze target retains unresolved governance fields"
            )
        target_records = tuple(
            item
            for item in registry.records
            if item.lifecycle_class is target_lifecycle
            and item.split_eligibility
        )
        if not target_records:
            raise ContractValidationError(
                "no eligible records match the requested freeze target"
            )
        if any(
            item.origin_lifecycle_class
            in (
                LifecycleClass.ENGINEERING_FIXTURE,
                LifecycleClass.ANNOTATION_CALIBRATION,
            )
            for item in target_records
        ):
            raise ContractValidationError(
                "prohibited origin appears in benchmark freeze target"
            )
        if any(item.workflow_state is not WorkflowState.FROZEN for item in target_records):
            raise ContractValidationError(
                "every target record must complete the workflow before freeze"
            )
        target_ids = {item.candidate_id for item in target_records}
        passed.append("governance_state_integrity")

        policy_payloads = {
            name: _read_json(paths[name], name)
            for name in (
                "lifecycle_policy",
                "privacy_policy",
                "licence_policy",
                "annotation_schema",
                "governance_amendment",
                "protocol",
                "agreement_report",
                "annotation_assignments",
                "adjudications",
                "gold_records",
                "leakage_audit",
            )
        }
        for name in ("lifecycle_policy", "privacy_policy", "licence_policy"):
            if policy_payloads[name].get("policy_version") != "2.0.0":
                raise ContractValidationError(
                    f"{name} must use hardened policy version 2.0.0"
                )
        if policy_payloads["annotation_schema"].get(
            "schema_version"
        ) != HARDENED_ANNOTATION_SCHEMA_VERSION:
            raise ContractValidationError(
                "freeze requires annotation schema 2.0.0"
            )
        amendment = policy_payloads["governance_amendment"]
        if (
            amendment.get("amendment_id")
            != "phase1d-a-governance-hardening"
            or amendment.get("previous_versions") is None
            or amendment.get("new_versions") is None
        ):
            raise ContractValidationError(
                "governance hardening amendment record is missing or stale"
            )
        protocol = policy_payloads["protocol"]
        if (
            protocol.get("protocol_version") != "0.1.0"
            or protocol.get("status") != "draft_pre_registration"
        ):
            raise ContractValidationError(
                "research protocol identity or status changed unexpectedly"
            )
        passed.append("policy_and_protocol_integrity")

        bundle = load_annotation_bundle(paths["annotation_bundle"])
        if (
            bundle.schema_version != HARDENED_ANNOTATION_SCHEMA_VERSION
            or bundle.lifecycle_class is not target_lifecycle
        ):
            raise ContractValidationError(
                "annotation bundle schema or lifecycle does not match target"
            )
        bundle_record_ids = {item.record_id for item in bundle.annotations}
        if bundle_record_ids != target_ids:
            raise ContractValidationError(
                "annotation bundle coverage does not match eligible target records"
            )
        if policy_payloads["annotation_assignments"].get(
            "assignments"
        ) != dataset_contract_to_dict(bundle.assignments):
            raise ContractValidationError(
                "annotation assignment artifact does not match bundle"
            )
        if policy_payloads["adjudications"].get(
            "adjudications"
        ) != dataset_contract_to_dict(bundle.adjudications):
            raise ContractValidationError(
                "adjudication artifact does not match bundle"
            )
        if policy_payloads["gold_records"].get(
            "gold_records"
        ) != dataset_contract_to_dict(bundle.gold_annotations):
            raise ContractValidationError(
                "gold artifact does not match annotation bundle"
            )
        agreement = policy_payloads["agreement_report"]
        if set(agreement.get("covered_record_ids", [])) != target_ids:
            raise ContractValidationError(
                "agreement report does not cover every target record"
            )
        if agreement.get("annotation_bundle_sha256") != actual_hashes[
            "annotation_bundle"
        ]:
            raise ContractValidationError(
                "agreement report references a stale annotation bundle"
            )
        coverage["annotation_record_count"] = len(target_ids)
        coverage["agreement_record_count"] = len(
            agreement.get("covered_record_ids", [])
        )
        passed.append("annotation_freeze_completeness")

        split_policy = load_split_policy(paths["split_policy"])
        assignments = load_split_assignments(paths["split_assignments"])
        generated_assignments, _ = plan_split(registry, split_policy)
        if dataset_contract_to_dict(assignments) != dataset_contract_to_dict(
            generated_assignments
        ):
            raise ContractValidationError(
                "split assignments do not match executable policy"
            )
        if {item.record_id for item in assignments} != target_ids:
            raise ContractValidationError(
                "split assignments do not exactly cover the target records"
            )
        passed.append("split_policy_execution")

        leakage = policy_payloads["leakage_audit"]
        leakage_timestamp = _parse_timestamp(leakage.get("timestamp"))
        recomputed = audit_leakage(
            registry,
            assignments,
            near_duplicate_threshold=split_policy.leakage_threshold,
            executed_at=leakage_timestamp,
            shingle_size=int(leakage.get("shingle_size", 0)),
            exclusion_rules=tuple(leakage.get("exclusion_rules", [])),
        )
        if leakage.get("audit_digest") != recomputed.audit_digest:
            raise ContractValidationError(
                "leakage audit digest does not bind to current inputs"
            )
        if (
            leakage.get("qualification_status") != "unqualified_pass"
            or leakage.get("coverage_ratio") != "1"
        ):
            raise ContractValidationError(
                "leakage audit is incomplete, qualified, or failed"
            )
        coverage["leakage_eligible_record_count"] = leakage.get(
            "eligible_record_count"
        )
        coverage["leakage_inspected_record_count"] = leakage.get(
            "inspected_record_count"
        )
        coverage["leakage_coverage_ratio"] = leakage.get("coverage_ratio")
        passed.append("leakage_identity_and_coverage")

        preregistration = load_preregistration_snapshot(
            paths["preregistration"]
        )
        if (
            preregistration.status != "preregistration_candidate"
            or preregistration.protocol_version != "0.1.0"
        ):
            raise ContractValidationError(
                "preregistration identity or candidate status changed"
            )
        if preregistration.protocol_sha256 != actual_hashes["protocol"]:
            raise ContractValidationError(
                "preregistration protocol reference is stale"
            )
        if (
            preregistration.annotation_schema_sha256
            != actual_hashes["annotation_schema"]
            or preregistration.split_policy_sha256
            != actual_hashes["split_policy"]
        ):
            raise ContractValidationError(
                "preregistration governance references are stale"
            )
        policy_hash_values = {
            item.rsplit(":", 1)[1]
            for item in preregistration.dataset_policy_hashes
        }
        if not {
            actual_hashes["lifecycle_policy"],
            actual_hashes["privacy_policy"],
            actual_hashes["licence_policy"],
        }.issubset(policy_hash_values):
            raise ContractValidationError(
                "preregistration policy references are stale"
            )
        passed.append("preregistration_reference_integrity")
    except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
        failed.append("cross_artifact_readiness")
        blocking.append(str(exc))

    decision = "ready" if not failed else "not_ready"
    return _report(
        manifest=manifest,
        hashes=actual_hashes,
        passed=passed,
        failed=failed,
        warnings=warnings,
        blocking=blocking,
        coverage=coverage,
        decision=decision,
        code_commit_sha=code_sha,
    )


def load_freeze_readiness_report(path: Path) -> FreezeReadinessReport:
    raw = _read_json(path, "freeze readiness report")
    required = {
        "report_id",
        "schema_version",
        "target_dataset_id",
        "target_dataset_version",
        "target_lifecycle",
        "evaluated_artifact_hashes",
        "evaluation_timestamp",
        "passed_checks",
        "failed_checks",
        "warnings",
        "blocking_reasons",
        "coverage",
        "readiness_decision",
        "validator_version",
        "code_commit_sha",
        "readiness_digest",
    }
    if not isinstance(raw, Mapping) or set(raw) != required:
        raise ContractValidationError(
            "freeze readiness report fields are invalid"
        )
    stable = dict(raw)
    supplied_digest = stable.pop("readiness_digest")
    supplied_report_id = stable.pop("report_id")
    if _sha256_bytes(_canonical_bytes(stable)) != supplied_digest:
        raise ContractValidationError(
            "freeze readiness report digest does not match"
        )
    if supplied_report_id != "freeze-" + supplied_digest[:16]:
        raise ContractValidationError(
            "freeze readiness report ID does not match digest"
        )
    return FreezeReadinessReport(
        report_id=raw["report_id"],
        schema_version=raw["schema_version"],
        target_dataset_id=raw["target_dataset_id"],
        target_dataset_version=raw["target_dataset_version"],
        target_lifecycle=raw["target_lifecycle"],
        evaluated_artifact_hashes=dict(raw["evaluated_artifact_hashes"]),
        evaluation_timestamp=raw["evaluation_timestamp"],
        passed_checks=tuple(raw["passed_checks"]),
        failed_checks=tuple(raw["failed_checks"]),
        warnings=tuple(raw["warnings"]),
        blocking_reasons=tuple(raw["blocking_reasons"]),
        coverage=dict(raw["coverage"]),
        readiness_decision=raw["readiness_decision"],
        validator_version=raw["validator_version"],
        code_commit_sha=raw["code_commit_sha"],
        readiness_digest=raw["readiness_digest"],
    )
