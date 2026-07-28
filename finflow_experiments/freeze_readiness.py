"""Evidence-bound governed dataset freeze-readiness evaluation."""

from __future__ import annotations

import ast
import hashlib
import importlib.machinery
import json
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple
from weakref import WeakKeyDictionary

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
    PriorVerifiedStateAttestation,
    ProcessingRightsArtifact,
    SplitAssignmentArtifact,
    SplitFieldRegistry,
    agreement_report_from_dict,
    annotation_policy_from_dict,
    canonical_bytes,
    canonical_sha256,
    governance_amendment_from_dict,
    lifecycle_lineage_from_dict,
    lifecycle_policy_from_dict,
    licence_policy_from_dict,
    parse_json_bytes,
    prior_verified_state_from_dict,
    processing_rights_from_dict,
    privacy_policy_from_dict,
    split_assignment_artifact_from_dict,
    split_field_registry_from_dict,
    validate_split_policy_semantics,
    validate_lifecycle_lineage,
)
from .freeze_context import (
    ArtifactSnapshot,
    VerifiedFreezeContext,
    _create_verified_freeze_context,
)
from .governance import (
    validate_governance_registry_at,
    validate_governance_temporal_authority,
)
from .leakage import (
    TOKEN_SHINGLE_SIZE,
    audit_leakage,
)
from .splits import (
    _PriorVerifiedStateProof,
    _issue_prior_verified_state_proof,
    plan_split,
)
from .protocol_contracts import (
    protocol_from_dict,
    validate_preregistration_protocol_alignment,
)


VALIDATOR_VERSION = "3.0.0"
MANIFEST_SCHEMA_VERSION = "3.0.0"
REPORT_SCHEMA_VERSION = "3.0.0"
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
    "processing_rights",
    "preregistration",
    "protocol",
)
OPTIONAL_ARTIFACTS = (
    "prior_split_assignments",
    "prior_verified_state",
    "prior_freeze_manifest",
    "prior_readiness_report",
    "previous_governance_registry",
)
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
    "underlying_record",
}
LOAD_BEARING_DIRECTORIES = ("finflow_core", "finflow_experiments")
MAX_PRIOR_VERIFICATION_DEPTH = 8


class _NotReady(ContractValidationError):
    pass


class _Incomplete(ContractValidationError):
    pass


@dataclass(frozen=True)
class ReadinessFinding:
    code: str
    severity: str
    message: str
    artifact: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "artifact": self.artifact,
        }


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
    execution_mode: str
    requested_card_mode: str
    manifest_sha256: str
    evaluated_artifact_hashes: Mapping[str, str]
    policy_references: Mapping[str, str]
    evaluation_timestamp: str
    passed_checks: Tuple[str, ...]
    failed_checks: Tuple[str, ...]
    warnings: Tuple[str, ...]
    blocking_reasons: Tuple[str, ...]
    findings: Tuple[ReadinessFinding, ...]
    coverage: Mapping[str, Any]
    readiness_decision: str
    validator_version: str
    code_commit_sha: Optional[str]
    code_worktree_clean: bool
    source_tree_sha256: Optional[str]
    runtime_source_files: Tuple[str, ...]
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
        if not isinstance(self.findings, tuple):
            object.__setattr__(self, "findings", tuple(self.findings))
        if any(type(item) is not ReadinessFinding for item in self.findings):
            raise ContractValidationError(
                "readiness findings must use the typed finding contract"
            )
        if not isinstance(self.runtime_source_files, tuple):
            object.__setattr__(
                self,
                "runtime_source_files",
                tuple(self.runtime_source_files),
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
            "execution_mode": self.execution_mode,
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
            "findings": [item.to_dict() for item in self.findings],
            "coverage": dataset_contract_to_dict(self.coverage),
            "readiness_decision": self.readiness_decision,
            "validator_version": self.validator_version,
            "code_commit_sha": self.code_commit_sha,
            "code_worktree_clean": self.code_worktree_clean,
            "source_tree_sha256": self.source_tree_sha256,
            "runtime_source_files": list(self.runtime_source_files),
            "readiness_digest": self.readiness_digest,
        }


@dataclass(frozen=True)
class _RuntimeCodeIdentity:
    commit_sha: Optional[str]
    worktree_clean: bool
    source_tree_sha256: Optional[str]
    source_files: Tuple[str, ...] = ()
    provenance_errors: Tuple[str, ...] = ()


@dataclass(frozen=True)
class _ImportedModules:
    names: Tuple[str, ...]
    dynamic_names: Tuple[str, ...]


@dataclass(frozen=True, eq=False)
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


_VERIFIED_EVALUATION_STATES: "WeakKeyDictionary[_EvaluationState, str]" = (
    WeakKeyDictionary()
)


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


def _module_name(repository_root: Path, path: Path) -> Tuple[str, bool]:
    relative = path.relative_to(repository_root)
    parts = list(relative.with_suffix("").parts)
    is_package = parts[-1] == "__init__"
    if is_package:
        parts.pop()
    return ".".join(parts), is_package


def _safe_local_source_path(
    repository_root: Path,
    candidate: Path,
) -> Path:
    try:
        relative = candidate.relative_to(repository_root)
    except ValueError as exc:
        raise ContractValidationError(
            "runtime provenance local import escapes repository root"
        ) from exc
    current = repository_root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ContractValidationError(
                "runtime provenance rejects symlinked local modules"
            )
    resolved = candidate.resolve()
    try:
        resolved.relative_to(repository_root)
    except ValueError as exc:
        raise ContractValidationError(
            "runtime provenance local import escapes repository root"
        ) from exc
    return resolved


def _local_module_paths(
    repository_root: Path,
    module_name: str,
) -> Tuple[Path, ...]:
    if not module_name:
        return ()
    parts = module_name.split(".")
    candidates = (
        repository_root.joinpath(*parts).with_suffix(".py"),
        repository_root.joinpath(*parts, "__init__.py"),
    )
    found = []
    for candidate in candidates:
        if not candidate.exists() or not candidate.is_file():
            continue
        resolved = _safe_local_source_path(repository_root, candidate)
        found.append(resolved)
        relative_parts = candidate.relative_to(repository_root).parts[:-1]
        for index in range(1, len(relative_parts) + 1):
            package_init = repository_root.joinpath(
                *relative_parts[:index],
                "__init__.py",
            )
            if package_init.is_file():
                found.append(
                    _safe_local_source_path(
                        repository_root,
                        package_init,
                    )
                )
    return tuple(found)


def _imported_module_names(
    repository_root: Path,
    path: Path,
) -> _ImportedModules:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeError, SyntaxError) as exc:
        raise ContractValidationError(
            f"runtime provenance could not parse {path.relative_to(repository_root)}"
        ) from exc
    current_module, is_package = _module_name(repository_root, path)
    current_package = (
        current_module
        if is_package
        else current_module.rpartition(".")[0]
    )
    names = set()
    dynamic_names = set()
    importlib_aliases = set()
    import_module_aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "importlib":
                    importlib_aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "importlib":
            for alias in node.names:
                if alias.name == "import_module":
                    import_module_aliases.add(alias.asname or alias.name)

    def literal_module_name(
        call: ast.Call,
        *,
        import_module_call: bool,
    ) -> str:
        if not call.args or not (
            isinstance(call.args[0], ast.Constant)
            and isinstance(call.args[0].value, str)
        ):
            raise ContractValidationError(
                "runtime provenance found an unresolved constructed dynamic import "
                f"in {path.relative_to(repository_root)}"
            )
        name = call.args[0].value
        level = 0
        package = current_package
        if import_module_call:
            package_node = call.args[1] if len(call.args) > 1 else None
            for keyword in call.keywords:
                if keyword.arg == "package":
                    package_node = keyword.value
            if name.startswith("."):
                if not (
                    isinstance(package_node, ast.Constant)
                    and isinstance(package_node.value, str)
                    and package_node.value
                ):
                    raise ContractValidationError(
                        "runtime provenance found an unresolved relative dynamic "
                        f"import in {path.relative_to(repository_root)}"
                    )
                package = package_node.value
                level = len(name) - len(name.lstrip("."))
                name = name[level:]
        else:
            level_node = call.args[4] if len(call.args) > 4 else None
            for keyword in call.keywords:
                if keyword.arg == "level":
                    level_node = keyword.value
            if level_node is not None:
                if not (
                    isinstance(level_node, ast.Constant)
                    and isinstance(level_node.value, int)
                    and not isinstance(level_node.value, bool)
                    and level_node.value >= 0
                ):
                    raise ContractValidationError(
                        "runtime provenance found an unresolved __import__ level "
                        f"in {path.relative_to(repository_root)}"
                    )
                level = level_node.value
        if level:
            parts = package.split(".") if package else []
            trim = level - 1
            if trim > len(parts):
                raise ContractValidationError(
                    "runtime provenance found an invalid relative dynamic import"
                )
            base = parts[: len(parts) - trim] if trim else parts
            if name:
                base.extend(name.split("."))
            name = ".".join(base)
        parts = name.split(".")
        if (
            not name
            or any(not part or not part.isidentifier() for part in parts)
        ):
            raise ContractValidationError(
                "runtime provenance found an invalid dynamic module name"
            )
        return name

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
            continue
        if isinstance(node, ast.Call):
            is_import_module = bool(
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "import_module"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in importlib_aliases
            ) or bool(
                isinstance(node.func, ast.Name)
                and node.func.id in import_module_aliases
            )
            is_dunder_import = (
                isinstance(node.func, ast.Name)
                and node.func.id == "__import__"
            )
            if is_import_module or is_dunder_import:
                dynamic_name = literal_module_name(
                    node,
                    import_module_call=is_import_module,
                )
                names.add(dynamic_name)
                dynamic_names.add(dynamic_name)
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.level:
            parts = current_package.split(".") if current_package else []
            trim = node.level - 1
            if trim > len(parts):
                raise ContractValidationError(
                    "runtime provenance found an invalid relative import"
                )
            base_parts = parts[: len(parts) - trim] if trim else parts
            if node.module:
                base_parts.extend(node.module.split("."))
            base = ".".join(base_parts)
        else:
            base = node.module or ""
        if base:
            names.add(base)
        for alias in node.names:
            if alias.name != "*":
                names.add(".".join(part for part in (base, alias.name) if part))
    return _ImportedModules(
        names=tuple(sorted(names)),
        dynamic_names=tuple(sorted(dynamic_names)),
    )


def _module_classification(
    repository_root: Path,
    module_name: str,
    local_paths: Sequence[Path],
) -> str:
    if local_paths:
        return "repository_local"
    top_level = module_name.split(".", 1)[0]
    if top_level in sys.builtin_module_names or top_level in getattr(
        sys,
        "stdlib_module_names",
        (),
    ):
        return "standard_library"
    namespace = repository_root / top_level
    if namespace.exists() or namespace.is_symlink():
        if namespace.is_symlink():
            raise ContractValidationError(
                "runtime provenance rejects symlinked local modules"
            )
        raise ContractValidationError(
            "runtime provenance could not resolve repository-local dynamic "
            f"import: {module_name}"
        )
    spec = importlib.machinery.PathFinder.find_spec(top_level)
    if spec is not None and spec.origin in ("built-in", "frozen"):
        return "standard_library"
    if spec is not None and spec.origin:
        try:
            origin = Path(spec.origin).resolve()
            stdlib = Path(sysconfig.get_path("stdlib")).resolve()
            purelib = Path(sysconfig.get_path("purelib")).resolve()
            platlib = Path(sysconfig.get_path("platlib")).resolve()
            origin.relative_to(stdlib)
        except (KeyError, TypeError, ValueError, OSError):
            pass
        else:
            if not any(
                origin == package_root or package_root in origin.parents
                for package_root in (purelib, platlib)
            ):
                return "standard_library"
    return "external_package"


def _runtime_source_manifest(
    repository_root: Path,
) -> Tuple[Tuple[Mapping[str, str], ...], Tuple[str, ...]]:
    repository_root = repository_root.resolve()
    pending = []
    errors = []
    try:
        for directory in LOAD_BEARING_DIRECTORIES:
            root = repository_root / directory
            if not root.is_dir():
                errors.append(f"missing load-bearing source root: {directory}")
                continue
            for path in sorted(root.rglob("*.py")):
                pending.append(
                    _safe_local_source_path(repository_root, path)
                )
        visited = set()
        while pending:
            path = min(pending, key=lambda item: str(item))
            pending.remove(path)
            if path in visited:
                continue
            visited.add(path)
            discovery = _imported_module_names(repository_root, path)
            for module_name in discovery.names:
                imported_paths = _local_module_paths(
                    repository_root,
                    module_name,
                )
                if module_name in discovery.dynamic_names:
                    _module_classification(
                        repository_root,
                        module_name,
                        imported_paths,
                    )
                for imported in imported_paths:
                    if imported not in visited:
                        pending.append(imported)
        manifest = tuple(
            {
                "path": str(path.relative_to(repository_root)),
                "sha256": _sha256_bytes(path.read_bytes()),
            }
            for path in sorted(visited)
        )
    except (OSError, ContractValidationError) as exc:
        errors.append(str(exc))
        manifest = ()
    return manifest, tuple(sorted(set(errors)))


def _source_tree_digest(repository_root: Path) -> Optional[str]:
    manifest, errors = _runtime_source_manifest(repository_root)
    if errors or not manifest:
        return None
    return _sha256_bytes(canonical_bytes(manifest))


def _runtime_code_provenance(repository_root: Path) -> _RuntimeCodeIdentity:
    source_manifest, errors = _runtime_source_manifest(repository_root)
    source_files = tuple(item["path"] for item in source_manifest)
    pathspec = source_files or LOAD_BEARING_DIRECTORIES
    commit = _git(
        repository_root,
        (
            "log",
            "-1",
            "--format=%H",
            "--",
            *pathspec,
        ),
    )
    status = _git(
        repository_root,
        (
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            *pathspec,
        ),
    )
    return _RuntimeCodeIdentity(
        commit_sha=commit if commit and len(commit) == 40 else None,
        worktree_clean=status == "" and not errors,
        source_tree_sha256=(
            _sha256_bytes(canonical_bytes(source_manifest))
            if source_manifest and not errors
            else None
        ),
        source_files=source_files,
        provenance_errors=errors,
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
    findings: Sequence[ReadinessFinding],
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
        "execution_mode": str(
            manifest.get("execution_mode", "unresolved")
        ),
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
        "findings": [item.to_dict() for item in findings],
        "coverage": dataset_contract_to_dict(coverage),
        "readiness_decision": decision,
        "validator_version": VALIDATOR_VERSION,
        "code_commit_sha": runtime_code.commit_sha,
        "code_worktree_clean": runtime_code.worktree_clean,
        "source_tree_sha256": runtime_code.source_tree_sha256,
        "runtime_source_files": list(runtime_code.source_files),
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
    finding_records: Optional[Sequence[ReadinessFinding]] = None,
) -> FreezeReadinessReport:
    if finding_records is None:
        severity = decision if decision != "ready" else "info"
        code = failed[0] if failed else "READY"
        finding_records = tuple(
            ReadinessFinding(
                code=code,
                severity=severity,
                message=message,
            )
            for message in blocking
        )
    findings = tuple(
        sorted(
            finding_records,
            key=lambda item: (
                {"invalid": 0, "incomplete": 1, "not_ready": 2, "info": 3}.get(
                    item.severity,
                    4,
                ),
                item.code,
                item.artifact or "",
                item.message,
            ),
        )
    )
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
        findings=findings,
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
        execution_mode=stable["execution_mode"],
        requested_card_mode=stable["requested_card_mode"],
        manifest_sha256=manifest_sha256,
        evaluated_artifact_hashes=dict(sorted(hashes.items())),
        policy_references=dict(sorted(policy_references.items())),
        evaluation_timestamp=stable["evaluation_timestamp"],
        passed_checks=tuple(passed),
        failed_checks=tuple(failed),
        warnings=tuple(warnings),
        blocking_reasons=tuple(blocking),
        findings=findings,
        coverage=dict(coverage),
        readiness_decision=decision,
        validator_version=VALIDATOR_VERSION,
        code_commit_sha=runtime_code.commit_sha,
        code_worktree_clean=runtime_code.worktree_clean,
        source_tree_sha256=runtime_code.source_tree_sha256,
        runtime_source_files=runtime_code.source_files,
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
        "execution_mode",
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
        "execution_mode",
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
    if manifest["execution_mode"] not in (
        "local_only",
        "provider_backed",
    ):
        raise ContractValidationError("execution_mode is unsupported")
    if (
        manifest["target_mode"] == "synthetic_simulation"
        and manifest["execution_mode"] != "local_only"
    ):
        raise ContractValidationError(
            "synthetic simulation must use local_only execution"
        )
    if (
        manifest["target_mode"] == "benchmark_freeze"
        and manifest["execution_mode"] != "provider_backed"
    ):
        raise ContractValidationError(
            "benchmark freeze requires provider_backed execution for the "
            "declared protocol variants"
        )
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
    *,
    execution_mode: Optional[str] = None,
    rights: Optional[ProcessingRightsArtifact] = None,
) -> None:
    if execution_mode is None:
        execution_mode = (
            "provider_backed"
            if target_use
            in ("pilot_benchmark_evaluation", "main_benchmark_evaluation")
            else "local_only"
        )
    rule = licence_policy.target_use_rules.get(target_use)
    if rule is None:
        raise _NotReady("licence policy does not authorise the target use")
    rights_by_id = (
        {item.record_id: item for item in rights.records}
        if rights is not None
        else {}
    )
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
        provider_required = (
            rule["provider_processing_required"]
            or execution_mode == "provider_backed"
        )
        if provider_required:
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
        if rights is None:
            continue
        grant = rights_by_id.get(record.candidate_id)
        if grant is None:
            raise _Incomplete(
                f"record {record.candidate_id} lacks processing-rights evidence"
            )
        if target_use not in grant.allowed_research_uses:
            raise _NotReady(
                f"record {record.candidate_id} source purpose does not allow target use"
            )
        if target_use in grant.prohibited_uses:
            raise _NotReady(
                f"record {record.candidate_id} source purpose prohibits target use"
            )
        if not grant.local_analysis_permission:
            raise _NotReady(
                f"record {record.candidate_id} lacks local analysis permission"
            )
        if not grant.annotation_permission:
            raise _NotReady(
                f"record {record.candidate_id} lacks annotation permission"
            )
        if (
            provider_required
            and not grant.external_provider_processing_permission
        ):
            raise _NotReady(
                f"record {record.candidate_id} lacks external provider-processing permission"
            )
        if (
            rule["redistribution_required"]
            and not grant.redistribution_permission
        ):
            raise _NotReady(
                f"record {record.candidate_id} lacks rights-level redistribution permission"
            )
        if (
            rule["annotation_publication_required"]
            and not grant.derived_data_publication_permission
        ):
            raise _NotReady(
                f"record {record.candidate_id} lacks derived-data publication permission"
            )
        if (
            grant.redistribution_permission
            and not source.permission_to_redistribute
        ):
            raise ContractValidationError(
                f"record {record.candidate_id} rights contradict source redistribution permission"
            )
        if (
            grant.derived_data_publication_permission
            and not source.permission_to_publish_annotations
        ):
            raise ContractValidationError(
                f"record {record.candidate_id} rights contradict source derived-data permission"
            )


def _validate_annotation_temporal(
    bundle: Any,
    agreement: AgreementReport,
    evaluated_at: datetime,
) -> None:
    assignments = {item.assignment_id: item for item in bundle.assignments}
    annotations = {item.annotation_id: item for item in bundle.annotations}
    annotations_by_record = {}
    for annotation in bundle.annotations:
        assignment = assignments.get(annotation.assignment_id)
        if assignment is None:
            raise ContractValidationError(
                "annotation references a missing assignment"
            )
        if assignment.record_id != annotation.record_id:
            raise ContractValidationError(
                "annotation assignment record identity does not match"
            )
        if assignment.assigned_at > annotation.completed_at or (
            assignment.completed_at is not None
            and assignment.completed_at > annotation.completed_at
        ):
            raise ContractValidationError(
                "annotation timestamp predates its assignment evidence"
            )
        annotations_by_record.setdefault(annotation.record_id, []).append(
            annotation
        )
    adjudications = {
        item.adjudication_id: item
        for item in bundle.adjudications
        if item.adjudication_id is not None
    }
    for adjudication in bundle.adjudications:
        cited = []
        for annotation_id in adjudication.independent_annotation_ids:
            annotation = annotations.get(annotation_id)
            if (
                annotation is None
                or annotation.record_id != adjudication.record_id
            ):
                raise ContractValidationError(
                    "adjudication cites missing or cross-record annotations"
                )
            cited.append(annotation)
        if any(
            item.completed_at > adjudication.timestamp for item in cited
        ):
            raise ContractValidationError(
                "adjudication timestamp predates cited annotations"
            )
    for gold in bundle.gold_annotations:
        required_annotations = [
            item
            for item in annotations_by_record.get(gold.record_id, ())
            if item.annotator_id in gold.annotator_ids
        ]
        if len({item.annotator_id for item in required_annotations}) < 2:
            raise ContractValidationError(
                "gold record lacks its required independent annotation inputs"
            )
        if any(
            item.completed_at > gold.finalisation_timestamp
            for item in required_annotations
        ):
            raise ContractValidationError(
                "gold finalisation or QC timestamp predates required annotations"
            )
        if gold.adjudication_id is not None:
            adjudication = adjudications.get(gold.adjudication_id)
            if (
                adjudication is None
                or adjudication.timestamp > gold.finalisation_timestamp
            ):
                raise ContractValidationError(
                    "gold finalisation timestamp predates required adjudication"
                )
    bundle_inputs = [
        *(item.assigned_at for item in bundle.assignments),
        *(
            item.completed_at
            for item in bundle.assignments
            if item.completed_at is not None
        ),
        *(item.completed_at for item in bundle.annotations),
        *(item.timestamp for item in bundle.adjudications),
        *(
            item.finalisation_timestamp
            for item in bundle.gold_annotations
        ),
    ]
    if any(item > agreement.generated_at for item in bundle_inputs):
        raise ContractValidationError(
            "agreement report timestamp predates annotation bundle inputs"
        )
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


def _validate_split_causal_order(
    *,
    registry: GovernanceRegistry,
    rights: ProcessingRightsArtifact,
    lineage: LifecycleLineage,
    amendment: GovernanceAmendment,
    split_artifact: SplitAssignmentArtifact,
    leakage_timestamp: datetime,
) -> None:
    split_inputs = [
        registry.created_at,
        rights.recorded_at,
        amendment.recorded_at,
        *(item.recorded_at for item in lineage.records),
    ]
    for record in registry.records:
        split_inputs.extend(
            (
                record.source_provenance.reviewed_at,
                record.consent_record.reviewed_at,
                record.privacy_review.reviewed_at,
                *(
                    item.timestamp
                    for item in record.lifecycle_transitions
                ),
                *(
                    item.timestamp
                    for item in record.workflow_transition_records
                ),
            )
        )
        if record.privacy_review.approved_exception is not None:
            split_inputs.append(
                record.privacy_review.approved_exception.approved_at
            )
    if any(item > split_artifact.generated_at for item in split_inputs):
        raise ContractValidationError(
            "split generation timestamp predates registry, policy, rights, "
            "amendment, or lineage inputs"
        )
    if split_artifact.generated_at > leakage_timestamp:
        raise ContractValidationError(
            "leakage audit timestamp predates the split it audits"
        )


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
    split_semantic_sha256: str,
    rights: ProcessingRightsArtifact,
) -> Mapping[str, str]:
    return {
        "lifecycle_policy": lifecycle.policy_version,
        "privacy_policy": privacy.policy_version,
        "licence_policy": licence.policy_version,
        "annotation_schema": annotation.schema_version,
        "split_policy": split_policy.policy_version,
        "split_policy_semantic_sha256": split_semantic_sha256,
        "split_field_registry": field_registry.registry_version,
        "governance_amendment": amendment.amendment_id,
        "processing_rights": rights.policy_version,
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
    if amendment.amendment_id != "phase1d-a2-sealed-evidence-graph":
        raise ContractValidationError(
            "Phase 1D-A.2 governance amendment is missing or stale"
        )
    actual = (
        registry.schema_version,
        lifecycle.policy_version,
        privacy.policy_version,
        licence.policy_version,
        annotation.schema_version,
        field_registry.registry_version,
        MANIFEST_SCHEMA_VERSION,
        REPORT_SCHEMA_VERSION,
    )
    if actual != (
        "3.0.0",
        "3.0.0",
        "3.0.0",
        "3.0.0",
        "3.0.0",
        "3.0.0",
        "3.0.0",
        "3.0.0",
    ):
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
    prior_proof: Optional[_PriorVerifiedStateProof],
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
    rights = _replace_parsed(
        snapshots,
        "processing_rights",
        processing_rights_from_dict(_raw(snapshots, "processing_rights")),
    )
    if (
        rights.dataset_id != registry.dataset_name
        or rights.dataset_version != registry.dataset_version
        or rights.target_use != manifest["target_use"]
        or rights.execution_mode != manifest["execution_mode"]
        or tuple(sorted(item.record_id for item in rights.records))
        != tuple(manifest["target_record_ids"])
    ):
        raise ContractValidationError(
            "processing rights identity, target, execution mode, or coverage is stale"
        )
    if rights.recorded_at > evaluated_at:
        raise _NotReady("processing rights evidence is future-dated")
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
    split_semantic_sha256 = validate_split_policy_semantics(
        split_policy,
        field_registry,
        target_mode=manifest["target_mode"],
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
        split_semantic_sha256,
        rights,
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
    _validate_permissions(
        target_records,
        manifest["target_use"],
        licence,
        execution_mode=manifest["execution_mode"],
        rights=rights,
    )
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
    dependent_times = [
        registry.created_at,
        rights.recorded_at,
        *(item.recorded_at for item in lineage.records),
        *(item.assigned_at for item in bundle.assignments),
        *(item.completed_at for item in bundle.annotations),
        *(item.timestamp for item in bundle.adjudications),
        *(item.finalisation_timestamp for item in bundle.gold_annotations),
    ]
    if any(amendment.recorded_at > item for item in dependent_times):
        raise ContractValidationError(
            "governance amendment timestamp follows dependent evidence"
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
        required_prior = {
            "prior_split_assignments",
            "prior_verified_state",
            "prior_freeze_manifest",
            "prior_readiness_report",
        }
        missing_prior = required_prior - set(snapshots)
        if missing_prior:
            raise _Incomplete(
                "protected reassignment requires prior verified-state evidence: "
                + ", ".join(sorted(missing_prior))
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
        if prior_proof is None:
            raise ContractValidationError(
                "protected reassignment lacks an evaluator-issued prior-state proof"
            )
        prior_manifest = snapshots["prior_freeze_manifest"].parsed
        prior_manifest_timestamp = _parse_timestamp(
            prior_manifest["evaluation_timestamp"],
            "prior manifest evaluation_timestamp",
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
        if (
            split_policy.prior_verified_state_sha256
            != snapshots["prior_verified_state"].sha256
            or split_policy.previous_policy_sha256
            != prior_proof.split_policy_sha256
            or split_policy.previous_policy_semantic_sha256
            != prior_proof.split_policy_semantic_sha256
            or prior_proof.dataset_id != registry.dataset_name
            or prior_proof.dataset_version != registry.dataset_version
            or prior_proof.target_use != manifest["target_use"]
            or prior_proof.execution_mode != manifest["execution_mode"]
            or prior_proof.target_record_ids != target_ids
            or prior_proof.registry_sha256
            != snapshots["governance_registry"].sha256
            or prior_proof.registry_semantic_sha256
            != canonical_sha256(registry)
            or prior_proof.field_registry_version
            != field_registry.registry_version
            or prior_proof.field_registry_sha256
            != snapshots["split_field_registry"].sha256
            or prior_proof.assignment_set_sha256
            != prior.assignment_set_sha256
            or prior_proof.assignment_artifact_sha256
            != snapshots["prior_split_assignments"].sha256
            or prior_proof.manifest_sha256
            != snapshots["prior_freeze_manifest"].sha256
            or prior_proof.readiness_digest
            != snapshots["prior_readiness_report"].parsed.readiness_digest
            or _parse_timestamp(
                prior_proof.evaluation_timestamp,
                "prior proof evaluation_timestamp",
            )
            != prior_manifest_timestamp
        ):
            raise ContractValidationError(
                "evaluator-issued prior-state proof does not bind the current "
                "reassignment graph"
            )
        if prior.generated_at > evaluated_at:
            raise _NotReady("prior assignment evidence is future-dated")
        if (
            prior.generated_at > amendment_timestamp
            or amendment_timestamp > split_artifact.generated_at
            or _parse_timestamp(
                prior_proof.evaluation_timestamp,
                "prior proof evaluation_timestamp",
            )
            > amendment_timestamp
            or prior_manifest_timestamp > amendment_timestamp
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
        prior_verified_state=prior_proof,
        prior_verified_state_artifact_sha256=(
            snapshots["prior_verified_state"].sha256
            if prior_proof is not None
            else None
        ),
        target_use=manifest["target_use"],
        execution_mode=manifest["execution_mode"],
        registry_artifact_sha256=snapshots["governance_registry"].sha256,
        field_registry_artifact_sha256=snapshots[
            "split_field_registry"
        ].sha256,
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
    _validate_split_causal_order(
        registry=registry,
        rights=rights,
        lineage=lineage,
        amendment=amendment,
        split_artifact=split_artifact,
        leakage_timestamp=stored_leakage.timestamp,
    )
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
    protocol = _replace_parsed(
        snapshots,
        "protocol",
        protocol_from_dict(_raw(snapshots, "protocol")),
    )
    if (
        protocol.protocol_version != manifest["protocol_version"]
        or protocol.status != manifest["protocol_status"]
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
    validate_preregistration_protocol_alignment(prereg, protocol)
    policy_refs = dict(policy_refs)
    policy_refs["protocol_semantic_sha256"] = protocol.semantic_sha256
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


_FINDING_PRIORITY = {
    "invalid": 0,
    "incomplete": 1,
    "not_ready": 2,
    "info": 3,
}


def _ordered_findings(
    findings: Sequence[ReadinessFinding],
) -> Tuple[ReadinessFinding, ...]:
    return tuple(
        sorted(
            {
                (
                    item.code,
                    item.severity,
                    item.message,
                    item.artifact,
                ): item
                for item in findings
            }.values(),
            key=lambda item: (
                _FINDING_PRIORITY.get(item.severity, 4),
                item.code,
                item.artifact or "",
                item.message,
            ),
        )
    )


def _reduce_findings(findings: Sequence[ReadinessFinding]) -> str:
    severities = {item.severity for item in findings}
    for decision in ("invalid", "incomplete", "not_ready"):
        if decision in severities:
            return decision
    return "ready"


def _verified_prior_state_proof(
    *,
    prior_manifest_path: Path,
    claim_snapshot: ArtifactSnapshot,
    supplied_report: FreezeReadinessReport,
    repository_root: Path,
    visited_manifest_sha256: frozenset,
    verification_depth: int,
) -> _PriorVerifiedStateProof:
    prior_report, prior_state = _evaluate_internal(
        prior_manifest_path,
        repository_root=repository_root,
        visited_manifest_sha256=visited_manifest_sha256,
        verification_depth=verification_depth,
    )
    if prior_state is None or prior_report.readiness_decision != "ready":
        details = "; ".join(prior_report.blocking_reasons) or (
            "prior readiness evaluation did not reach ready"
        )
        raise ContractValidationError(
            f"prior-state re-evaluation failed: {details}"
        )
    if supplied_report.to_dict() != prior_report.to_dict():
        raise ContractValidationError(
            "supplied prior readiness report does not equal recomputed readiness"
        )
    claim = claim_snapshot.parsed
    if type(claim) is not PriorVerifiedStateAttestation:
        raise ContractValidationError(
            "prior verified-state claim is not strictly typed"
        )
    snapshots = prior_state.snapshots
    required = {
        "governance_registry",
        "split_policy",
        "split_field_registry",
        "split_assignments",
    }
    if not required.issubset(snapshots):
        raise ContractValidationError(
            "recomputed prior state lacks required split artefacts"
        )
    registry = snapshots["governance_registry"].parsed
    split_policy = snapshots["split_policy"].parsed
    field_registry = snapshots["split_field_registry"].parsed
    assignments = snapshots["split_assignments"].parsed
    if (
        type(registry) is not GovernanceRegistry
        or field_registry is None
        or assignments is None
        or split_policy is None
    ):
        raise ContractValidationError(
            "recomputed prior split artefacts are not strictly typed"
        )
    evaluated_at = _parse_timestamp(
        prior_report.evaluation_timestamp,
        "recomputed prior evaluation timestamp",
    )
    if (
        claim.dataset_id != prior_report.target_dataset_id
        or claim.dataset_version != prior_report.target_dataset_version
        or claim.target_use != prior_report.target_use
        or claim.target_record_ids != prior_report.target_record_ids
        or claim.registry_sha256
        != snapshots["governance_registry"].sha256
        or claim.registry_semantic_sha256 != canonical_sha256(registry)
        or claim.split_policy_version != split_policy.policy_version
        or claim.split_policy_sha256 != snapshots["split_policy"].sha256
        or claim.split_policy_semantic_sha256
        != prior_state.policy_references.get(
            "split_policy_semantic_sha256"
        )
        or claim.field_registry_version
        != field_registry.registry_version
        or claim.field_registry_sha256
        != snapshots["split_field_registry"].sha256
        or claim.assignment_set_sha256
        != assignments.assignment_set_sha256
        or claim.manifest_sha256 != prior_state.manifest_sha256
        or claim.readiness_report_digest != prior_report.readiness_digest
        or claim.readiness_decision != "ready"
        or claim.runtime_commit_sha != prior_report.code_commit_sha
        or claim.runtime_source_sha256
        != prior_report.source_tree_sha256
        or claim.evaluated_at != evaluated_at
    ):
        raise ContractValidationError(
            "prior verified-state claim differs from recomputed prior evidence"
        )
    if (
        prior_report.code_commit_sha is None
        or prior_report.source_tree_sha256 is None
        or not prior_report.code_worktree_clean
    ):
        raise ContractValidationError(
            "recomputed prior runtime provenance is not authoritative"
        )
    return _issue_prior_verified_state_proof(
        dataset_id=prior_report.target_dataset_id,
        dataset_version=prior_report.target_dataset_version,
        target_lifecycle=prior_report.target_lifecycle,
        target_mode=prior_report.target_mode,
        target_use=prior_report.target_use,
        execution_mode=prior_report.execution_mode,
        target_record_ids=prior_report.target_record_ids,
        registry_sha256=snapshots["governance_registry"].sha256,
        registry_semantic_sha256=canonical_sha256(registry),
        split_policy_version=split_policy.policy_version,
        split_policy_sha256=snapshots["split_policy"].sha256,
        split_policy_semantic_sha256=claim.split_policy_semantic_sha256,
        field_registry_version=field_registry.registry_version,
        field_registry_sha256=snapshots["split_field_registry"].sha256,
        field_registry_semantic_sha256=(
            field_registry.registry_semantics_sha256
        ),
        assignment_artifact_sha256=snapshots["split_assignments"].sha256,
        assignment_set_sha256=assignments.assignment_set_sha256,
        manifest_sha256=prior_state.manifest_sha256,
        readiness_digest=prior_report.readiness_digest,
        evaluation_timestamp=prior_report.evaluation_timestamp,
        runtime_commit_sha=prior_report.code_commit_sha,
        runtime_source_sha256=prior_report.source_tree_sha256,
        runtime_source_files=prior_report.runtime_source_files,
        claim_artifact_sha256=claim_snapshot.sha256,
    )


def _preflight_artifact_graph(
    manifest_path: Path,
    manifest: Mapping[str, Any],
    *,
    repository_root: Path,
    runtime_code: _RuntimeCodeIdentity,
    visited_manifest_sha256: frozenset,
    verification_depth: int,
) -> Tuple[
    Dict[str, ArtifactSnapshot],
    Tuple[ReadinessFinding, ...],
    Optional[_PriorVerifiedStateProof],
]:
    """Inspect every independently safe present artefact before reduction."""
    findings = []
    prior_proof: Optional[_PriorVerifiedStateProof] = None
    snapshots: Dict[str, ArtifactSnapshot] = {}
    if runtime_code.provenance_errors:
        for message in runtime_code.provenance_errors:
            findings.append(
                ReadinessFinding(
                    code="RUNTIME_PROVENANCE_INVALID",
                    severity="invalid",
                    message=message,
                    artifact="runtime_provenance",
                )
            )
    elif not runtime_code.worktree_clean:
        findings.append(
            ReadinessFinding(
                code="RUNTIME_WORKTREE_DIRTY",
                severity="not_ready",
                message="load-bearing research code has uncommitted modifications",
                artifact="runtime_provenance",
            )
        )
    if (
        runtime_code.commit_sha is not None
        and runtime_code.commit_sha != manifest["code_commit_sha"]
    ):
        findings.append(
            ReadinessFinding(
                code="RUNTIME_COMMIT_MISMATCH",
                severity="invalid",
                message="recorded code commit differs from runtime code state",
                artifact="runtime_provenance",
            )
        )
    if (
        runtime_code.source_tree_sha256 is not None
        and runtime_code.source_tree_sha256
        != manifest["load_bearing_source_sha256"]
    ):
        findings.append(
            ReadinessFinding(
                code="RUNTIME_SOURCE_MISMATCH",
                severity="invalid",
                message=(
                    "load-bearing source-tree digest differs from recorded code state"
                ),
                artifact="runtime_provenance",
            )
        )
    artifacts = dict(manifest["artifacts"])
    allowed = set(REQUIRED_ARTIFACTS) | set(OPTIONAL_ARTIFACTS)
    for name in sorted(set(artifacts) - allowed):
        findings.append(
            ReadinessFinding(
                code="ARTIFACT_UNSUPPORTED",
                severity="invalid",
                message=f"unsupported artifact is declared: {name}",
                artifact=name,
            )
        )
    for name in sorted(set(REQUIRED_ARTIFACTS) - set(artifacts)):
        findings.append(
            ReadinessFinding(
                code="ARTIFACT_MISSING",
                severity="incomplete",
                message=f"required artifact is missing: {name}",
                artifact=name,
            )
        )
    base = manifest_path.resolve().parent
    for name in sorted(set(artifacts) & allowed):
        item = artifacts[name]
        if not isinstance(item, Mapping) or set(item) != {"path", "sha256"}:
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_ENTRY_INVALID",
                    severity="invalid",
                    message=f"artifact manifest entry is invalid: {name}",
                    artifact=name,
                )
            )
            continue
        reference = item["path"]
        digest = item["sha256"]
        if not isinstance(reference, str) or not reference.strip():
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_PATH_INVALID",
                    severity="invalid",
                    message=f"artifact path is invalid: {name}",
                    artifact=name,
                )
            )
            continue
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_HASH_INVALID",
                    severity="invalid",
                    message=f"artifact hash is invalid: {name}",
                    artifact=name,
                )
            )
            continue
        candidate = Path(reference)
        path = candidate if candidate.is_absolute() else base / candidate
        try:
            payload = path.read_bytes()
        except (FileNotFoundError, OSError):
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_UNREADABLE",
                    severity="incomplete",
                    message=f"required artifact is missing or unreadable: {name}",
                    artifact=name,
                )
            )
            continue
        actual = _sha256_bytes(payload)
        if actual != digest:
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_HASH_MISMATCH",
                    severity="invalid",
                    message=f"artifact hash mismatch: {name}",
                    artifact=name,
                )
            )
            continue
        snapshots[name] = ArtifactSnapshot(
            name=name,
            path=path.resolve(),
            payload=payload,
            sha256=actual,
            parsed=None,
        )

    parsers = {
        "governance_registry": governance_registry_from_dict,
        "lifecycle_lineage": lifecycle_lineage_from_dict,
        "lifecycle_policy": lifecycle_policy_from_dict,
        "privacy_policy": privacy_policy_from_dict,
        "licence_policy": licence_policy_from_dict,
        "processing_rights": processing_rights_from_dict,
        "annotation_schema": annotation_policy_from_dict,
        "annotation_bundle": annotation_bundle_from_dict,
        "agreement_report": agreement_report_from_dict,
        "split_policy": split_policy_from_dict,
        "split_field_registry": split_field_registry_from_dict,
        "split_assignments": split_assignment_artifact_from_dict,
        "leakage_audit": leakage_audit_from_dict,
        "governance_amendment": governance_amendment_from_dict,
        "preregistration": preregistration_snapshot_from_dict,
        "protocol": protocol_from_dict,
        "prior_split_assignments": split_assignment_artifact_from_dict,
        "prior_verified_state": prior_verified_state_from_dict,
        "prior_readiness_report": readiness_report_from_dict,
        "previous_governance_registry": governance_registry_from_dict,
    }
    for name in sorted(set(snapshots) & set(parsers)):
        try:
            parsed = parsers[name](_raw(snapshots, name))
        except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_SEMANTIC_INVALID",
                    severity="invalid",
                    message=f"{name}: {exc}",
                    artifact=name,
                )
            )
            continue
        _replace_parsed(snapshots, name, parsed)
    for name, key in (
        ("annotation_assignments", "assignments"),
        ("adjudications", "adjudications"),
        ("gold_records", "gold_records"),
    ):
        if name not in snapshots:
            continue
        try:
            parsed = _parse_assignment_sidecar(snapshots, name, key)
        except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_SEMANTIC_INVALID",
                    severity="invalid",
                    message=f"{name}: {exc}",
                    artifact=name,
                )
            )
        else:
            _replace_parsed(snapshots, name, parsed)
    if "prior_freeze_manifest" in snapshots:
        try:
            parsed = _raw(snapshots, "prior_freeze_manifest")
            if not isinstance(parsed, Mapping):
                raise ContractValidationError(
                    "prior freeze manifest must be an object"
                )
        except (ContractValidationError, ValueError, TypeError) as exc:
            findings.append(
                ReadinessFinding(
                    code="ARTIFACT_SEMANTIC_INVALID",
                    severity="invalid",
                    message=f"prior_freeze_manifest: {exc}",
                    artifact="prior_freeze_manifest",
                )
            )
        else:
            _replace_parsed(snapshots, "prior_freeze_manifest", parsed)

    registry_snapshot = snapshots.get("governance_registry")
    registry = (
        registry_snapshot.parsed
        if registry_snapshot is not None
        and type(registry_snapshot.parsed) is GovernanceRegistry
        else None
    )
    if registry is not None:
        target_use = manifest["target_use"]
        if target_use in registry.prohibited_uses:
            findings.append(
                ReadinessFinding(
                    code="TARGET_USE_PROHIBITED",
                    severity="not_ready",
                    message="registry prohibits the exact target use",
                    artifact="governance_registry",
                )
            )
        if target_use not in registry.intended_uses:
            findings.append(
                ReadinessFinding(
                    code="TARGET_USE_NOT_AUTHORISED",
                    severity="not_ready",
                    message="registry intended uses do not include the exact target use",
                    artifact="governance_registry",
                )
            )
        if registry.unresolved_fields:
            findings.append(
                ReadinessFinding(
                    code="GOVERNANCE_UNRESOLVED",
                    severity="not_ready",
                    message="freeze target retains unresolved governance fields",
                    artifact="governance_registry",
                )
            )
        if registry.status != "frozen":
            findings.append(
                ReadinessFinding(
                    code="REGISTRY_NOT_FROZEN",
                    severity="not_ready",
                    message="frozen card readiness requires frozen registry status",
                    artifact="governance_registry",
                )
            )
    def collect_cross_finding(
        *,
        code: str,
        artifact: str,
        check: Any,
    ) -> None:
        try:
            check()
        except _Incomplete as exc:
            severity = "incomplete"
            message = str(exc)
        except _NotReady as exc:
            severity = "not_ready"
            message = str(exc)
        except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
            severity = "invalid"
            message = str(exc)
        else:
            return
        findings.append(
            ReadinessFinding(
                code=code,
                severity=severity,
                message=message,
                artifact=artifact,
            )
        )

    protocol_snapshot = snapshots.get("protocol")
    preregistration_snapshot = snapshots.get("preregistration")
    if (
        protocol_snapshot is not None
        and preregistration_snapshot is not None
        and protocol_snapshot.parsed is not None
        and preregistration_snapshot.parsed is not None
    ):
        collect_cross_finding(
            code="PROTOCOL_PREREGISTRATION_MISMATCH",
            artifact="preregistration",
            check=lambda: validate_preregistration_protocol_alignment(
                preregistration_snapshot.parsed,
                protocol_snapshot.parsed,
            ),
        )

    split_policy_snapshot = snapshots.get("split_policy")
    field_registry_snapshot = snapshots.get("split_field_registry")
    if (
        split_policy_snapshot is not None
        and field_registry_snapshot is not None
        and split_policy_snapshot.parsed is not None
        and field_registry_snapshot.parsed is not None
    ):
        collect_cross_finding(
            code="SPLIT_POLICY_SEMANTICS",
            artifact="split_policy",
            check=lambda: validate_split_policy_semantics(
                split_policy_snapshot.parsed,
                field_registry_snapshot.parsed,
                target_mode=manifest["target_mode"],
            ),
        )

    rights_snapshot = snapshots.get("processing_rights")
    if (
        registry is not None
        and rights_snapshot is not None
        and type(rights_snapshot.parsed) is ProcessingRightsArtifact
    ):
        rights = rights_snapshot.parsed

        def validate_rights_identity() -> None:
            if (
                rights.dataset_id != registry.dataset_name
                or rights.dataset_version != registry.dataset_version
                or rights.target_use != manifest["target_use"]
                or rights.execution_mode != manifest["execution_mode"]
                or tuple(sorted(item.record_id for item in rights.records))
                != tuple(manifest["target_record_ids"])
            ):
                raise ContractValidationError(
                    "processing rights identity, target, execution mode, "
                    "or coverage is stale"
                )

        collect_cross_finding(
            code="PROCESSING_RIGHTS_IDENTITY",
            artifact="processing_rights",
            check=validate_rights_identity,
        )

    bundle_snapshot = snapshots.get("annotation_bundle")
    agreement_snapshot = snapshots.get("agreement_report")
    if (
        bundle_snapshot is not None
        and agreement_snapshot is not None
        and bundle_snapshot.parsed is not None
        and agreement_snapshot.parsed is not None
    ):
        bundle = bundle_snapshot.parsed
        agreement = agreement_snapshot.parsed
        collect_cross_finding(
            code="AGREEMENT_INPUT_IDENTITY",
            artifact="agreement_report",
            check=lambda: _validate_agreement(
                agreement,
                bundle,
                tuple(manifest["target_record_ids"]),
                bundle_snapshot.sha256,
                manifest["target_mode"],
            ),
        )
        collect_cross_finding(
            code="ANNOTATION_CAUSAL_ORDER",
            artifact="annotation_bundle",
            check=lambda: _validate_annotation_temporal(
                bundle,
                agreement,
                _parse_timestamp(
                    manifest["evaluation_timestamp"],
                    "evaluation_timestamp",
                ),
            ),
        )

    evaluated_at: Optional[datetime]
    target_lifecycle: Optional[LifecycleClass]
    try:
        evaluated_at = _parse_timestamp(
            manifest["evaluation_timestamp"],
            "evaluation_timestamp",
        )
    except (ContractValidationError, ValueError, TypeError) as exc:
        evaluated_at = None
        findings.append(
            ReadinessFinding(
                code="EVALUATION_TIMESTAMP_INVALID",
                severity="invalid",
                message=str(exc),
                artifact="freeze_manifest",
            )
        )
    try:
        target_lifecycle = LifecycleClass(manifest["target_lifecycle"])
    except (ValueError, TypeError) as exc:
        target_lifecycle = None
        findings.append(
            ReadinessFinding(
                code="TARGET_LIFECYCLE_INVALID",
                severity="invalid",
                message=f"target lifecycle is invalid: {exc}",
                artifact="freeze_manifest",
            )
        )

    if registry is not None and target_lifecycle is not None:
        if (
            registry.dataset_name != manifest["target_dataset_id"]
            or registry.dataset_version != manifest["target_dataset_version"]
        ):
            findings.append(
                ReadinessFinding(
                    code="REGISTRY_DATASET_BINDING",
                    severity="invalid",
                    message=(
                        "target dataset identity/version does not match registry"
                    ),
                    artifact="governance_registry",
                )
            )
        target_ids = tuple(manifest["target_record_ids"])
        if tuple(
            sorted(item.candidate_id for item in registry.records)
        ) != target_ids:
            findings.append(
                ReadinessFinding(
                    code="REGISTRY_TARGET_BINDING",
                    severity="invalid",
                    message=(
                        "registry record set does not exactly match target record IDs"
                    ),
                    artifact="governance_registry",
                )
            )
        eligible_records = tuple(
            item
            for item in registry.records
            if item.lifecycle_class is target_lifecycle
            and item.split_eligibility
        )
        if tuple(
            sorted(item.candidate_id for item in eligible_records)
        ) != target_ids:
            findings.append(
                ReadinessFinding(
                    code="TARGET_RECORD_COVERAGE",
                    severity="not_ready",
                    message=(
                        "target record coverage does not match lifecycle and eligibility"
                    ),
                    artifact="governance_registry",
                )
            )
        if any(
            item.workflow_state is not WorkflowState.FROZEN
            for item in eligible_records
        ):
            findings.append(
                ReadinessFinding(
                    code="TARGET_WORKFLOW_INCOMPLETE",
                    severity="not_ready",
                    message=(
                        "every target record must complete the workflow before freeze"
                    ),
                    artifact="governance_registry",
                )
            )
        if manifest["target_mode"] == "synthetic_simulation":
            if (
                not manifest["engineering_test_only"]
                or target_lifecycle
                is not LifecycleClass.ENGINEERING_FIXTURE
                or any(
                    not item.source_provenance.project_generated_synthetic
                    for item in eligible_records
                )
            ):
                findings.append(
                    ReadinessFinding(
                        code="SYNTHETIC_MODE_GOVERNANCE",
                        severity="not_ready",
                        message=(
                            "synthetic simulation requires engineering-only "
                            "synthetic records"
                        ),
                        artifact="governance_registry",
                    )
                )
        else:
            if manifest["engineering_test_only"]:
                findings.append(
                    ReadinessFinding(
                        code="BENCHMARK_ENGINEERING_ONLY",
                        severity="not_ready",
                        message=(
                            "engineering-only registry cannot receive benchmark readiness"
                        ),
                        artifact="governance_registry",
                    )
                )
            if target_lifecycle not in (
                LifecycleClass.PILOT_BENCHMARK,
                LifecycleClass.MAIN_BENCHMARK,
            ):
                findings.append(
                    ReadinessFinding(
                        code="BENCHMARK_LIFECYCLE",
                        severity="not_ready",
                        message=(
                            "benchmark freeze requires pilot or main benchmark lifecycle"
                        ),
                        artifact="governance_registry",
                    )
                )

    split_snapshot = snapshots.get("split_assignments")
    split_artifact = (
        split_snapshot.parsed
        if split_snapshot is not None
        and type(split_snapshot.parsed) is SplitAssignmentArtifact
        else None
    )
    split_policy = (
        split_policy_snapshot.parsed
        if split_policy_snapshot is not None
        else None
    )
    field_registry = (
        field_registry_snapshot.parsed
        if field_registry_snapshot is not None
        and type(field_registry_snapshot.parsed) is SplitFieldRegistry
        else None
    )
    if (
        registry is not None
        and split_artifact is not None
        and split_policy is not None
        and field_registry is not None
    ):
        if (
            split_artifact.dataset_id != registry.dataset_name
            or split_artifact.dataset_version != registry.dataset_version
            or split_artifact.policy_version != split_policy.policy_version
            or split_artifact.field_registry_version
            != field_registry.registry_version
            or split_artifact.algorithm_version
            != split_policy.deterministic_algorithm_version
            or split_artifact.target_record_ids
            != tuple(manifest["target_record_ids"])
        ):
            findings.append(
                ReadinessFinding(
                    code="SPLIT_ASSIGNMENT_BINDING",
                    severity="invalid",
                    message=(
                        "split assignment artifact identity is stale or inconsistent"
                    ),
                    artifact="split_assignments",
                )
            )

    lifecycle_snapshot = snapshots.get("lifecycle_lineage")
    lifecycle_policy_snapshot = snapshots.get("lifecycle_policy")
    if (
        registry is not None
        and evaluated_at is not None
        and lifecycle_snapshot is not None
        and lifecycle_snapshot.parsed is not None
        and lifecycle_policy_snapshot is not None
        and lifecycle_policy_snapshot.parsed is not None
    ):
        collect_cross_finding(
            code="LIFECYCLE_LINEAGE_BINDING",
            artifact="lifecycle_lineage",
            check=lambda: validate_lifecycle_lineage(
                lifecycle_snapshot.parsed,
                registry,
                lifecycle_policy_snapshot.parsed,
                registry_sha256=snapshots["governance_registry"].sha256,
                evaluated_at=evaluated_at,
            ),
        )
        lineage = lifecycle_snapshot.parsed
        if (
            lineage.lineage_mode == "historical"
            and "previous_governance_registry" not in snapshots
        ):
            findings.append(
                ReadinessFinding(
                    code="PREVIOUS_REGISTRY_MISSING",
                    severity="incomplete",
                    message=(
                        "historical lifecycle validation requires previous "
                        "registry evidence"
                    ),
                    artifact="previous_governance_registry",
                )
            )
        previous_snapshot = snapshots.get("previous_governance_registry")
        if (
            previous_snapshot is not None
            and previous_snapshot.parsed is not None
            and previous_snapshot.sha256 != lineage.previous_registry_sha256
        ):
            findings.append(
                ReadinessFinding(
                    code="PREVIOUS_REGISTRY_BINDING",
                    severity="invalid",
                    message=(
                        "previous registry digest does not match lifecycle lineage"
                    ),
                    artifact="previous_governance_registry",
                )
            )

    licence_snapshot = snapshots.get("licence_policy")
    if (
        registry is not None
        and target_lifecycle is not None
        and licence_snapshot is not None
        and licence_snapshot.parsed is not None
        and rights_snapshot is not None
        and rights_snapshot.parsed is not None
    ):
        permission_records = tuple(
            item
            for item in registry.records
            if item.lifecycle_class is target_lifecycle
            and item.split_eligibility
        )
        collect_cross_finding(
            code="PROCESSING_PERMISSION",
            artifact="processing_rights",
            check=lambda: _validate_permissions(
                permission_records,
                manifest["target_use"],
                licence_snapshot.parsed,
                execution_mode=manifest["execution_mode"],
                rights=rights_snapshot.parsed,
            ),
        )

    privacy_snapshot = snapshots.get("privacy_policy")
    if registry is not None and evaluated_at is not None:
        collect_cross_finding(
            code="GOVERNANCE_EVALUATION_TIME",
            artifact="governance_registry",
            check=lambda: validate_governance_registry_at(
                registry,
                evaluated_at=evaluated_at,
                intended_use=manifest["target_use"],
            ),
        )
        if (
            privacy_snapshot is not None
            and privacy_snapshot.parsed is not None
        ):
            def validate_temporal_authority() -> None:
                try:
                    validate_governance_temporal_authority(
                        registry,
                        evaluated_at=evaluated_at,
                        exception_authority_roles=(
                            privacy_snapshot.parsed.exception_authority_roles
                        ),
                    )
                except ContractValidationError as exc:
                    raise _NotReady(str(exc)) from exc

            collect_cross_finding(
                code="GOVERNANCE_TEMPORAL_AUTHORITY",
                artifact="governance_registry",
                check=validate_temporal_authority,
            )

    if bundle_snapshot is not None and bundle_snapshot.parsed is not None:
        bundle = bundle_snapshot.parsed
        if (
            target_lifecycle is not None
            and (
                bundle.schema_version
                != EVIDENCE_BOUND_ANNOTATION_SCHEMA_VERSION
                or bundle.lifecycle_class is not target_lifecycle
            )
        ):
            findings.append(
                ReadinessFinding(
                    code="ANNOTATION_TARGET_BINDING",
                    severity="invalid",
                    message=(
                        "annotation bundle schema/lifecycle does not match target"
                    ),
                    artifact="annotation_bundle",
                )
            )
        if tuple(
            sorted({item.record_id for item in bundle.annotations})
        ) != tuple(manifest["target_record_ids"]):
            findings.append(
                ReadinessFinding(
                    code="ANNOTATION_RECORD_BINDING",
                    severity="invalid",
                    message=(
                        "annotation bundle coverage does not match target records"
                    ),
                    artifact="annotation_bundle",
                )
            )
        for sidecar_name, key, expected in (
            (
                "annotation_assignments",
                "assignments",
                bundle.assignments,
            ),
            ("adjudications", "adjudications", bundle.adjudications),
            ("gold_records", "gold_records", bundle.gold_annotations),
        ):
            snapshot = snapshots.get(sidecar_name)
            if snapshot is None or snapshot.parsed is None:
                continue
            if snapshot.parsed[key] != dataset_contract_to_dict(expected):
                findings.append(
                    ReadinessFinding(
                        code="ANNOTATION_SIDECAR_BINDING",
                        severity="invalid",
                        message=(
                            f"{sidecar_name} does not match annotation bundle"
                        ),
                        artifact=sidecar_name,
                    )
                )

    amendment_snapshot = snapshots.get("governance_amendment")
    annotation_policy_snapshot = snapshots.get("annotation_schema")
    if (
        evaluated_at is not None
        and registry is not None
        and amendment_snapshot is not None
        and amendment_snapshot.parsed is not None
        and lifecycle_policy_snapshot is not None
        and lifecycle_policy_snapshot.parsed is not None
        and privacy_snapshot is not None
        and privacy_snapshot.parsed is not None
        and licence_snapshot is not None
        and licence_snapshot.parsed is not None
        and annotation_policy_snapshot is not None
        and annotation_policy_snapshot.parsed is not None
        and split_policy is not None
        and field_registry is not None
    ):
        collect_cross_finding(
            code="GOVERNANCE_AMENDMENT_BINDING",
            artifact="governance_amendment",
            check=lambda: _validate_amendment_versions(
                amendment_snapshot.parsed,
                registry,
                lifecycle_policy_snapshot.parsed,
                privacy_snapshot.parsed,
                licence_snapshot.parsed,
                annotation_policy_snapshot.parsed,
                split_policy,
                field_registry,
                evaluated_at,
            ),
        )
        if (
            bundle_snapshot is not None
            and bundle_snapshot.parsed is not None
            and rights_snapshot is not None
            and rights_snapshot.parsed is not None
            and lifecycle_snapshot is not None
            and lifecycle_snapshot.parsed is not None
        ):
            dependent_times = [
                registry.created_at,
                rights_snapshot.parsed.recorded_at,
                *(
                    item.recorded_at
                    for item in lifecycle_snapshot.parsed.records
                ),
                *(
                    item.assigned_at
                    for item in bundle_snapshot.parsed.assignments
                ),
                *(
                    item.completed_at
                    for item in bundle_snapshot.parsed.annotations
                ),
                *(
                    item.timestamp
                    for item in bundle_snapshot.parsed.adjudications
                ),
                *(
                    item.finalisation_timestamp
                    for item in bundle_snapshot.parsed.gold_annotations
                ),
            ]
            if any(
                amendment_snapshot.parsed.recorded_at > item
                for item in dependent_times
            ):
                findings.append(
                    ReadinessFinding(
                        code="AMENDMENT_CAUSAL_ORDER",
                        severity="invalid",
                        message=(
                            "governance amendment timestamp follows dependent evidence"
                        ),
                        artifact="governance_amendment",
                    )
                )

    leakage_snapshot = snapshots.get("leakage_audit")
    if (
        registry is not None
        and leakage_snapshot is not None
        and leakage_snapshot.parsed is not None
    ):
        leakage = leakage_snapshot.parsed
        if (
            leakage.dataset_id != registry.dataset_name
            or leakage.dataset_version != registry.dataset_version
        ):
            findings.append(
                ReadinessFinding(
                    code="LEAKAGE_DATASET_BINDING",
                    severity="invalid",
                    message="leakage audit dataset identity does not match",
                    artifact="leakage_audit",
                )
            )
        if (
            split_policy is not None
            and (
                leakage.near_duplicate_threshold
                != split_policy.leakage_threshold
                or leakage.shingle_size != TOKEN_SHINGLE_SIZE
                or leakage.exclusion_rules
            )
        ):
            findings.append(
                ReadinessFinding(
                    code="LEAKAGE_PARAMETER_BINDING",
                    severity="invalid",
                    message=(
                        "leakage audit parameters differ from the governed complete audit"
                    ),
                    artifact="leakage_audit",
                )
            )
        if split_artifact is not None:
            def validate_leakage_recomputation() -> None:
                recomputed = audit_leakage(
                    registry,
                    split_artifact.assignments,
                    near_duplicate_threshold=leakage.near_duplicate_threshold,
                    executed_at=leakage.timestamp,
                    shingle_size=leakage.shingle_size,
                    exclusion_rules=leakage.exclusion_rules,
                )
                if dataset_contract_to_dict(leakage) != dataset_contract_to_dict(
                    recomputed
                ):
                    raise ContractValidationError(
                        "stored leakage result differs from complete recomputation"
                    )

            collect_cross_finding(
                code="LEAKAGE_RECOMPUTATION",
                artifact="leakage_audit",
                check=validate_leakage_recomputation,
            )
        dimensions = {
            item.dimension: item for item in leakage.dimensions
        }
        if set(dimensions) != REQUIRED_LEAKAGE_DIMENSIONS or any(
            not dimensions[name].executed
            or dimensions[name].coverage != 1
            or dimensions[name].status != "pass"
            for name in REQUIRED_LEAKAGE_DIMENSIONS
        ):
            findings.append(
                ReadinessFinding(
                    code="LEAKAGE_DIMENSIONS_NOT_READY",
                    severity="not_ready",
                    message=(
                        "leakage audit required dimensions are skipped, "
                        "qualified, or incomplete"
                    ),
                    artifact="leakage_audit",
                )
            )
        finding_count = sum(
            item.finding_count for item in leakage.dimensions
        )
        if (
            not leakage.passed
            or leakage.qualification_status != "unqualified_pass"
            or leakage.coverage_ratio != 1
            or leakage.uninspectable_record_count
            or leakage.missing_coverage_reasons
            or finding_count
        ):
            findings.append(
                ReadinessFinding(
                    code="LEAKAGE_RESULT_NOT_READY",
                    severity="not_ready",
                    message=(
                        "leakage audit is failed, qualified, incomplete, "
                        "or has blocking findings"
                    ),
                    artifact="leakage_audit",
                )
            )

    if protocol_snapshot is not None and protocol_snapshot.parsed is not None:
        protocol = protocol_snapshot.parsed
        if (
            protocol.protocol_version != manifest["protocol_version"]
            or protocol.status != manifest["protocol_status"]
            or manifest["protocol_version"] != "0.1.0"
            or manifest["protocol_status"] != "draft_pre_registration"
        ):
            findings.append(
                ReadinessFinding(
                    code="PROTOCOL_MANIFEST_BINDING",
                    severity="invalid",
                    message=(
                        "research protocol identity or status changed unexpectedly"
                    ),
                    artifact="protocol",
                )
            )
    if (
        preregistration_snapshot is not None
        and preregistration_snapshot.parsed is not None
    ):
        preregistration = preregistration_snapshot.parsed
        if (
            preregistration.status != manifest["preregistration_status"]
            or preregistration.status != "preregistration_candidate"
            or preregistration.protocol_version != manifest["protocol_version"]
        ):
            findings.append(
                ReadinessFinding(
                    code="PREREGISTRATION_MANIFEST_BINDING",
                    severity="invalid",
                    message=(
                        "preregistration identity or candidate status changed"
                    ),
                    artifact="preregistration",
                )
            )
        if (
            protocol_snapshot is not None
            and preregistration.protocol_sha256
            != protocol_snapshot.sha256
        ):
            findings.append(
                ReadinessFinding(
                    code="PREREGISTRATION_PROTOCOL_BINDING",
                    severity="invalid",
                    message="preregistration protocol reference is stale",
                    artifact="preregistration",
                )
            )
        if (
            "annotation_schema" in snapshots
            and "split_policy" in snapshots
            and (
                preregistration.annotation_schema_sha256
                != snapshots["annotation_schema"].sha256
                or preregistration.split_policy_sha256
                != snapshots["split_policy"].sha256
            )
        ):
            findings.append(
                ReadinessFinding(
                    code="PREREGISTRATION_GOVERNANCE_BINDING",
                    severity="invalid",
                    message="preregistration governance references are stale",
                    artifact="preregistration",
                )
            )
        policy_hash_values = {
            item.rsplit(":", 1)[1]
            for item in preregistration.dataset_policy_hashes
        }
        required_policy_names = (
            "lifecycle_policy",
            "privacy_policy",
            "licence_policy",
            "split_field_registry",
        )
        if all(name in snapshots for name in required_policy_names):
            required_policy_hashes = {
                snapshots[name].sha256 for name in required_policy_names
            }
            if not required_policy_hashes.issubset(policy_hash_values):
                findings.append(
                    ReadinessFinding(
                        code="PREREGISTRATION_POLICY_BINDING",
                        severity="invalid",
                        message="preregistration policy references are stale",
                        artifact="preregistration",
                    )
                )

    if evaluated_at is not None:
        temporal_evidence = (
            (
                "processing_rights",
                getattr(
                    rights_snapshot.parsed,
                    "recorded_at",
                    None,
                )
                if rights_snapshot is not None
                else None,
                "processing rights evidence is future-dated",
            ),
            (
                "governance_amendment",
                getattr(
                    amendment_snapshot.parsed,
                    "recorded_at",
                    None,
                )
                if amendment_snapshot is not None
                else None,
                "governance amendment evidence is future-dated",
            ),
            (
                "split_assignments",
                getattr(split_artifact, "generated_at", None),
                "split planning evidence is future-dated",
            ),
            (
                "leakage_audit",
                getattr(
                    leakage_snapshot.parsed,
                    "timestamp",
                    None,
                )
                if leakage_snapshot is not None
                else None,
                "leakage audit evidence is future-dated",
            ),
            (
                "preregistration",
                getattr(
                    preregistration_snapshot.parsed,
                    "creation_timestamp",
                    None,
                )
                if preregistration_snapshot is not None
                else None,
                "preregistration evidence is future-dated",
            ),
        )
        for artifact_name, timestamp, message in temporal_evidence:
            if timestamp is not None and timestamp > evaluated_at:
                findings.append(
                    ReadinessFinding(
                        code="EVIDENCE_FUTURE_DATED",
                        severity="not_ready",
                        message=message,
                        artifact=artifact_name,
                    )
                )

    if (
        registry is not None
        and rights_snapshot is not None
        and rights_snapshot.parsed is not None
        and lifecycle_snapshot is not None
        and lifecycle_snapshot.parsed is not None
        and amendment_snapshot is not None
        and amendment_snapshot.parsed is not None
        and split_artifact is not None
        and leakage_snapshot is not None
        and leakage_snapshot.parsed is not None
    ):
        collect_cross_finding(
            code="SPLIT_CAUSAL_ORDER",
            artifact="split_assignments",
            check=lambda: _validate_split_causal_order(
                registry=registry,
                rights=rights_snapshot.parsed,
                lineage=lifecycle_snapshot.parsed,
                amendment=amendment_snapshot.parsed,
                split_artifact=split_artifact,
                leakage_timestamp=leakage_snapshot.parsed.timestamp,
            ),
        )

    replacement_declared = bool(
        split_policy is not None
        and split_policy.previous_assignment_sha256 is not None
    )
    prior_names = {
        "prior_split_assignments",
        "prior_verified_state",
        "prior_freeze_manifest",
        "prior_readiness_report",
    }
    present_prior_names = prior_names & set(snapshots)
    if replacement_declared:
        for missing_name in sorted(prior_names - set(snapshots)):
            findings.append(
                ReadinessFinding(
                    code="PRIOR_STATE_EVIDENCE_MISSING",
                    severity="incomplete",
                    message=(
                        "protected reassignment requires prior verified-state "
                        f"evidence: {missing_name}"
                    ),
                    artifact=missing_name,
                )
            )
        if prior_names.issubset(snapshots) and all(
            snapshots[name].parsed is not None for name in prior_names
        ):
            try:
                prior_proof = _verified_prior_state_proof(
                    prior_manifest_path=snapshots[
                        "prior_freeze_manifest"
                    ].path,
                    claim_snapshot=snapshots["prior_verified_state"],
                    supplied_report=snapshots[
                        "prior_readiness_report"
                    ].parsed,
                    repository_root=repository_root,
                    visited_manifest_sha256=visited_manifest_sha256,
                    verification_depth=verification_depth + 1,
                )
            except (
                ContractValidationError,
                ValueError,
                TypeError,
                KeyError,
            ) as exc:
                findings.append(
                    ReadinessFinding(
                        code="PRIOR_STATE_VERIFICATION_INVALID",
                        severity="invalid",
                        message=str(exc),
                        artifact="prior_freeze_manifest",
                    )
                )
            else:
                prior_assignments = snapshots[
                    "prior_split_assignments"
                ].parsed
                if (
                    registry is None
                    or field_registry is None
                    or prior_assignments.assignment_set_sha256
                    != prior_proof.assignment_set_sha256
                    or snapshots["prior_split_assignments"].sha256
                    != prior_proof.assignment_artifact_sha256
                    or snapshots["prior_freeze_manifest"].sha256
                    != prior_proof.manifest_sha256
                    or snapshots["prior_readiness_report"].parsed.readiness_digest
                    != prior_proof.readiness_digest
                    or snapshots["governance_registry"].sha256
                    != prior_proof.registry_sha256
                    or canonical_sha256(registry)
                    != prior_proof.registry_semantic_sha256
                    or snapshots["split_field_registry"].sha256
                    != prior_proof.field_registry_sha256
                    or field_registry.registry_semantics_sha256
                    != prior_proof.field_registry_semantic_sha256
                    or prior_proof.dataset_id
                    != manifest["target_dataset_id"]
                    or prior_proof.dataset_version
                    != manifest["target_dataset_version"]
                    or prior_proof.target_lifecycle
                    != manifest["target_lifecycle"]
                    or prior_proof.target_mode != manifest["target_mode"]
                    or prior_proof.target_use != manifest["target_use"]
                    or prior_proof.execution_mode
                    != manifest["execution_mode"]
                    or prior_proof.target_record_ids
                    != tuple(manifest["target_record_ids"])
                    or split_policy.previous_policy_version
                    != prior_proof.split_policy_version
                    or split_policy.previous_policy_sha256
                    != prior_proof.split_policy_sha256
                    or split_policy.previous_policy_semantic_sha256
                    != prior_proof.split_policy_semantic_sha256
                    or split_policy.prior_verified_state_sha256
                    != prior_proof.claim_artifact_sha256
                ):
                    findings.append(
                        ReadinessFinding(
                            code="PRIOR_STATE_CURRENT_BINDING",
                            severity="invalid",
                            message=(
                                "verified prior state does not bind the current "
                                "reassignment inputs"
                            ),
                            artifact="prior_verified_state",
                        )
                    )
    elif present_prior_names:
        findings.append(
            ReadinessFinding(
                code="PRIOR_STATE_UNDECLARED",
                severity="invalid",
                message=(
                    "prior-state evidence is present without replacement intent"
                ),
                artifact=sorted(present_prior_names)[0],
            )
        )

    if (
        registry is not None
        and split_policy is not None
        and split_artifact is not None
        and field_registry is not None
        and (not replacement_declared or prior_proof is not None)
    ):
        previous = (
            snapshots["prior_split_assignments"].parsed.assignments
            if replacement_declared
            else ()
        )

        def validate_split_recomputation() -> None:
            generated, generated_report = plan_split(
                registry,
                split_policy,
                previous_assignments=previous,
                prior_verified_state=prior_proof,
                prior_verified_state_artifact_sha256=(
                    snapshots["prior_verified_state"].sha256
                    if replacement_declared
                    else None
                ),
                target_use=manifest["target_use"],
                execution_mode=manifest["execution_mode"],
                registry_artifact_sha256=snapshots[
                    "governance_registry"
                ].sha256,
                field_registry_artifact_sha256=snapshots[
                    "split_field_registry"
                ].sha256,
            )
            if dataset_contract_to_dict(
                split_artifact.assignments
            ) != dataset_contract_to_dict(generated):
                raise ContractValidationError(
                    "split assignments do not match executable policy"
                )
            if split_artifact.balance_report != generated_report:
                raise ContractValidationError(
                    "stored split allocation report differs from recomputation"
                )

        collect_cross_finding(
            code="SPLIT_RECOMPUTATION",
            artifact="split_assignments",
            check=validate_split_recomputation,
        )

    return snapshots, _ordered_findings(findings), prior_proof


def _evaluate_internal(
    manifest_path: Path,
    *,
    repository_root: Optional[Path],
    visited_manifest_sha256: frozenset = frozenset(),
    verification_depth: int = 0,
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
    if manifest_sha in visited_manifest_sha256:
        message = (
            "prior-state manifest cycle detected at "
            f"{manifest_path.resolve()}"
        )
        return (
            _report(
                manifest={},
                manifest_sha256=manifest_sha,
                hashes={},
                policy_references={},
                passed=(),
                failed=("prior_state_cycle",),
                warnings=(),
                blocking=(message,),
                coverage={},
                decision="invalid",
                runtime_code=runtime_code,
                finding_records=(
                    ReadinessFinding(
                        code="PRIOR_STATE_CYCLE",
                        severity="invalid",
                        message=message,
                        artifact="prior_freeze_manifest",
                    ),
                ),
            ),
            None,
        )
    if verification_depth > MAX_PRIOR_VERIFICATION_DEPTH:
        message = (
            "prior-state verification depth exceeds deterministic limit "
            f"{MAX_PRIOR_VERIFICATION_DEPTH}"
        )
        return (
            _report(
                manifest={},
                manifest_sha256=manifest_sha,
                hashes={},
                policy_references={},
                passed=(),
                failed=("prior_state_depth",),
                warnings=(),
                blocking=(message,),
                coverage={},
                decision="invalid",
                runtime_code=runtime_code,
                finding_records=(
                    ReadinessFinding(
                        code="PRIOR_STATE_DEPTH_EXCEEDED",
                        severity="invalid",
                        message=message,
                        artifact="prior_freeze_manifest",
                    ),
                ),
            ),
            None,
        )
    visited = visited_manifest_sha256 | {manifest_sha}
    try:
        manifest = _strict_manifest(
            parse_json_bytes(manifest_payload, "freeze readiness manifest")
        )
        snapshots, preflight_findings, prior_proof = _preflight_artifact_graph(
            manifest_path,
            manifest,
            repository_root=root,
            runtime_code=runtime_code,
            visited_manifest_sha256=visited,
            verification_depth=verification_depth,
        )
        preflight_decision = _reduce_findings(preflight_findings)
        if preflight_findings:
            blocking = tuple(item.message for item in preflight_findings)
            failed_set = {item.code for item in preflight_findings}
            if any(
                item.code in {"ARTIFACT_MISSING", "ARTIFACT_UNREADABLE"}
                for item in preflight_findings
            ):
                failed_set.add("artifact_completeness")
            if any(
                item.code
                in {
                    "ARTIFACT_HASH_INVALID",
                    "ARTIFACT_HASH_MISMATCH",
                }
                for item in preflight_findings
            ):
                failed_set.add("artifact_hash_integrity")
            failed = tuple(sorted(failed_set))
            return (
                _report(
                    manifest=manifest,
                    manifest_sha256=manifest_sha,
                    hashes={
                        name: snapshot.sha256
                        for name, snapshot in snapshots.items()
                    },
                    policy_references={},
                    passed=("manifest_schema",),
                    failed=failed,
                    warnings=(),
                    blocking=blocking,
                    coverage={},
                    decision=preflight_decision,
                    runtime_code=runtime_code,
                    finding_records=preflight_findings,
                ),
                None,
            )
        state, coverage, passed = _parse_and_validate(
            manifest_path,
            manifest_payload,
            manifest,
            snapshots,
            runtime_code,
            prior_proof,
        )
    except _Incomplete as exc:
        combined_findings = (
            *locals().get("preflight_findings", ()),
            ReadinessFinding(
                code="ARTIFACT_COMPLETENESS",
                severity="incomplete",
                message=str(exc),
            ),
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
                passed=("manifest_schema",),
                failed=("artifact_completeness",),
                warnings=(),
                blocking=(str(exc),),
                coverage={},
                decision="incomplete",
                runtime_code=runtime_code,
                finding_records=combined_findings,
            ),
            None,
        )
    except _NotReady as exc:
        policy_refs = locals().get("policy_refs", {})
        combined_findings = (
            *locals().get("preflight_findings", ()),
            ReadinessFinding(
                code="GOVERNANCE_READINESS",
                severity="not_ready",
                message=str(exc),
            ),
        )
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
                finding_records=combined_findings,
            ),
            None,
        )
    except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
        failure = (
            "artifact_hash_integrity"
            if str(exc).startswith("artifact hash mismatch")
            else "semantic_or_cryptographic_integrity"
        )
        combined_findings = (
            *locals().get("preflight_findings", ()),
            ReadinessFinding(
                code=failure.upper(),
                severity="invalid",
                message=str(exc),
            ),
        )
        ordered = _ordered_findings(combined_findings)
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
                blocking=tuple(item.message for item in ordered),
                coverage={},
                decision="invalid",
                runtime_code=runtime_code,
                finding_records=ordered,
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
    _VERIFIED_EVALUATION_STATES[state] = report.readiness_digest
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
    return _create_verified_freeze_context(
        evaluation_state=state,
        readiness_report=report,
    )


def _consume_verified_evaluation_state(
    state: Any,
    report: FreezeReadinessReport,
) -> None:
    """Consume the one-shot proof issued only by a successful evaluation."""
    if (
        type(state) is not _EvaluationState
        or type(report) is not FreezeReadinessReport
        or _VERIFIED_EVALUATION_STATES.get(state)
        != report.readiness_digest
        or report.readiness_decision != "ready"
    ):
        raise ContractValidationError(
            "VerifiedFreezeContext construction lacks a successful "
            "evaluation proof"
        )
    del _VERIFIED_EVALUATION_STATES[state]


def readiness_report_from_dict(raw: Any) -> FreezeReadinessReport:
    required = set(
        FreezeReadinessReport.__dataclass_fields__
    )
    if not isinstance(raw, Mapping) or set(raw) != required:
        raise ContractValidationError(
            "freeze readiness report fields are invalid"
        )
    if not isinstance(raw["findings"], list):
        raise ContractValidationError("readiness findings must be an array")
    findings = []
    finding_fields = set(ReadinessFinding.__dataclass_fields__)
    for item in raw["findings"]:
        if not isinstance(item, Mapping) or set(item) != finding_fields:
            raise ContractValidationError(
                "readiness finding fields are invalid"
            )
        if (
            item["severity"]
            not in ("invalid", "incomplete", "not_ready", "info")
            or not isinstance(item["code"], str)
            or not item["code"].strip()
            or not isinstance(item["message"], str)
            or not item["message"].strip()
            or (
                item["artifact"] is not None
                and (
                    not isinstance(item["artifact"], str)
                    or not item["artifact"].strip()
                )
            )
        ):
            raise ContractValidationError("readiness finding is invalid")
        findings.append(ReadinessFinding(**item))
    report = FreezeReadinessReport(
        report_id=raw["report_id"],
        schema_version=raw["schema_version"],
        target_dataset_id=raw["target_dataset_id"],
        target_dataset_version=raw["target_dataset_version"],
        target_lifecycle=raw["target_lifecycle"],
        target_use=raw["target_use"],
        target_record_ids=tuple(raw["target_record_ids"]),
        target_mode=raw["target_mode"],
        execution_mode=raw["execution_mode"],
        requested_card_mode=raw["requested_card_mode"],
        manifest_sha256=raw["manifest_sha256"],
        evaluated_artifact_hashes=dict(raw["evaluated_artifact_hashes"]),
        policy_references=dict(raw["policy_references"]),
        evaluation_timestamp=raw["evaluation_timestamp"],
        passed_checks=tuple(raw["passed_checks"]),
        failed_checks=tuple(raw["failed_checks"]),
        warnings=tuple(raw["warnings"]),
        blocking_reasons=tuple(raw["blocking_reasons"]),
        findings=tuple(findings),
        coverage=dict(raw["coverage"]),
        readiness_decision=raw["readiness_decision"],
        validator_version=raw["validator_version"],
        code_commit_sha=raw["code_commit_sha"],
        code_worktree_clean=raw["code_worktree_clean"],
        source_tree_sha256=raw["source_tree_sha256"],
        runtime_source_files=tuple(raw["runtime_source_files"]),
        readiness_digest=raw["readiness_digest"],
    )
    validate_readiness_report_integrity(report)
    return report


def validate_readiness_report_integrity(
    report: FreezeReadinessReport,
) -> None:
    if (
        report.schema_version != REPORT_SCHEMA_VERSION
        or report.validator_version != VALIDATOR_VERSION
        or report.readiness_decision
        not in ("invalid", "incomplete", "not_ready", "ready")
    ):
        raise ContractValidationError(
            "freeze readiness report version or decision is unsupported"
        )
    ordered_findings = _ordered_findings(report.findings)
    reduced_decision = _reduce_findings(ordered_findings)
    if report.findings != ordered_findings:
        raise ContractValidationError(
            "freeze readiness findings are not deterministically ordered"
        )
    if report.readiness_decision != reduced_decision:
        raise ContractValidationError(
            "freeze readiness decision does not match its findings"
        )
    if report.readiness_decision == "ready":
        if report.failed_checks or report.blocking_reasons or report.findings:
            raise ContractValidationError(
                "ready freeze report cannot retain blocking evidence"
            )
    elif (
        not report.failed_checks
        or not report.blocking_reasons
        or not any(
            item.severity == report.readiness_decision
            for item in report.findings
        )
    ):
        raise ContractValidationError(
            "non-ready freeze report lacks matching blocking evidence"
        )
    stable = report.to_dict()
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
    return readiness_report_from_dict(raw)
