"""Factory-attested, deeply immutable evidence snapshots for frozen cards."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Mapping, Optional, Tuple
from weakref import WeakKeyDictionary

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import GovernanceRegistry

if TYPE_CHECKING:
    from .freeze_readiness import FreezeReadinessReport


@dataclass(frozen=True)
class ArtifactSnapshot:
    name: str
    path: Path
    payload: bytes
    sha256: str
    parsed: Any


@dataclass(frozen=True, init=False, eq=False)
class VerifiedFreezeContext:
    """An attested immutable snapshot; ordinary construction is unsupported."""

    manifest_path: Path
    manifest_payload: bytes
    manifest_sha256: str
    artifacts: Mapping[str, ArtifactSnapshot]
    target_dataset_id: str
    target_dataset_version: str
    target_lifecycle: str
    target_use: str
    target_record_ids: Tuple[str, ...]
    target_mode: str
    execution_mode: str
    requested_card_mode: str
    evaluated_at: datetime
    protocol_version: str
    policy_references: Mapping[str, str]
    code_commit_sha: Optional[str]
    code_worktree_clean: bool
    source_tree_sha256: Optional[str]
    registry: GovernanceRegistry
    readiness_report: "FreezeReadinessReport"

    @classmethod
    def from_manifest(
        cls,
        manifest_path: Path,
        *,
        repository_root: Optional[Path] = None,
    ) -> "VerifiedFreezeContext":
        from .freeze_readiness import build_verified_freeze_context

        return build_verified_freeze_context(
            manifest_path,
            repository_root=repository_root,
        )

    def artifact(self, name: str) -> ArtifactSnapshot:
        return self.artifacts[name]


_CONTEXT_ATTESTATIONS: "WeakKeyDictionary[VerifiedFreezeContext, str]" = (
    WeakKeyDictionary()
)


def _deep_freeze(value: Any) -> Any:
    """Recursively remove mutable containers while preserving validated types."""
    if isinstance(value, Mapping):
        return MappingProxyType(
            {key: _deep_freeze(item) for key, item in value.items()}
        )
    if isinstance(value, (list, tuple)):
        return tuple(_deep_freeze(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_deep_freeze(item) for item in value)
    if is_dataclass(value) and not isinstance(value, type):
        frozen = object.__new__(type(value))
        for definition in fields(value):
            object.__setattr__(
                frozen,
                definition.name,
                _deep_freeze(getattr(value, definition.name)),
            )
        return frozen
    return value


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return hashlib.sha256(value).hexdigest()
    if isinstance(value, Mapping):
        return {
            str(key): _plain(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (tuple, list, set, frozenset)):
        return [_plain(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {
            definition.name: _plain(getattr(value, definition.name))
            for definition in fields(value)
        }
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise TypeError(
        f"unsupported verified-context value: {type(value).__name__}"
    )


def _context_attestation_digest(context: VerifiedFreezeContext) -> str:
    from .evidence_contracts import canonical_sha256

    basis = {
        "manifest_path": context.manifest_path,
        "manifest_payload": context.manifest_payload,
        "manifest_sha256": context.manifest_sha256,
        "artifacts": context.artifacts,
        "target_dataset_id": context.target_dataset_id,
        "target_dataset_version": context.target_dataset_version,
        "target_lifecycle": context.target_lifecycle,
        "target_use": context.target_use,
        "target_record_ids": context.target_record_ids,
        "target_mode": context.target_mode,
        "execution_mode": context.execution_mode,
        "requested_card_mode": context.requested_card_mode,
        "evaluated_at": context.evaluated_at,
        "protocol_version": context.protocol_version,
        "policy_references": context.policy_references,
        "code_commit_sha": context.code_commit_sha,
        "code_worktree_clean": context.code_worktree_clean,
        "source_tree_sha256": context.source_tree_sha256,
        "registry": context.registry,
        "readiness_report": context.readiness_report,
    }
    return canonical_sha256(_plain(basis))


def _create_verified_freeze_context(
    *,
    evaluation_state: Any,
    readiness_report: "FreezeReadinessReport",
) -> VerifiedFreezeContext:
    """Private construction path called only after successful verification."""
    from .freeze_readiness import _consume_verified_evaluation_state

    _consume_verified_evaluation_state(
        evaluation_state,
        readiness_report,
    )
    state = evaluation_state
    manifest = state.manifest
    frozen_artifacts = MappingProxyType(
        {
            name: ArtifactSnapshot(
                name=snapshot.name,
                path=snapshot.path,
                payload=bytes(snapshot.payload),
                sha256=snapshot.sha256,
                parsed=_deep_freeze(snapshot.parsed),
            )
            for name, snapshot in state.snapshots.items()
        }
    )
    frozen_registry = frozen_artifacts["governance_registry"].parsed
    if type(frozen_registry) is not GovernanceRegistry:
        raise ContractValidationError(
            "verified registry snapshot has an unsupported type"
        )
    context = object.__new__(VerifiedFreezeContext)
    values = {
        "manifest_path": state.manifest_path.resolve(),
        "manifest_payload": bytes(state.manifest_payload),
        "manifest_sha256": state.manifest_sha256,
        "artifacts": frozen_artifacts,
        "target_dataset_id": manifest["target_dataset_id"],
        "target_dataset_version": manifest["target_dataset_version"],
        "target_lifecycle": manifest["target_lifecycle"],
        "target_use": manifest["target_use"],
        "target_record_ids": tuple(manifest["target_record_ids"]),
        "target_mode": manifest["target_mode"],
        "execution_mode": manifest["execution_mode"],
        "requested_card_mode": manifest["requested_card_mode"],
        "evaluated_at": state.evaluated_at,
        "protocol_version": manifest["protocol_version"],
        "policy_references": MappingProxyType(
            dict(state.policy_references)
        ),
        "code_commit_sha": state.runtime_code.commit_sha,
        "code_worktree_clean": state.runtime_code.worktree_clean,
        "source_tree_sha256": state.runtime_code.source_tree_sha256,
        "registry": frozen_registry,
        "readiness_report": _deep_freeze(readiness_report),
    }
    for name, value in values.items():
        object.__setattr__(context, name, value)
    _CONTEXT_ATTESTATIONS[context] = _context_attestation_digest(context)
    return context


def assert_verified_freeze_context(context: Any) -> VerifiedFreezeContext:
    """Revalidate a sealed snapshot without consulting external paths."""
    if type(context) is not VerifiedFreezeContext:
        raise ContractValidationError(
            "frozen cards require an exact factory-attested VerifiedFreezeContext"
        )
    attestation = _CONTEXT_ATTESTATIONS.get(context)
    if attestation is None:
        raise ContractValidationError(
            "VerifiedFreezeContext lacks factory attestation"
        )
    try:
        current_digest = _context_attestation_digest(context)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ContractValidationError(
            "VerifiedFreezeContext internal snapshot is invalid"
        ) from exc
    if current_digest != attestation:
        raise ContractValidationError(
            "VerifiedFreezeContext attestation no longer matches its snapshot"
        )

    from .freeze_readiness import (
        REQUIRED_ARTIFACTS,
        FreezeReadinessReport,
        _sha256_bytes,
        _strict_manifest,
        validate_readiness_report_integrity,
    )
    from .evidence_contracts import parse_json_bytes

    if type(context.readiness_report) is not FreezeReadinessReport:
        raise ContractValidationError(
            "VerifiedFreezeContext report has an unsupported type"
        )
    validate_readiness_report_integrity(context.readiness_report)
    if _sha256_bytes(context.manifest_payload) != context.manifest_sha256:
        raise ContractValidationError(
            "VerifiedFreezeContext manifest bytes do not match their digest"
        )
    manifest = _strict_manifest(
        parse_json_bytes(context.manifest_payload, "captured freeze manifest")
    )
    if set(REQUIRED_ARTIFACTS) - set(context.artifacts):
        raise ContractValidationError(
            "VerifiedFreezeContext is missing required captured artifacts"
        )
    for name, snapshot in context.artifacts.items():
        if (
            type(snapshot) is not ArtifactSnapshot
            or snapshot.name != name
            or _sha256_bytes(snapshot.payload) != snapshot.sha256
        ):
            raise ContractValidationError(
                "VerifiedFreezeContext artifact snapshot is inconsistent"
            )
        declared = manifest["artifacts"].get(name)
        if declared is None or declared["sha256"] != snapshot.sha256:
            raise ContractValidationError(
                "VerifiedFreezeContext artifact hashes do not match its manifest"
            )
    if context.registry is not context.artifacts["governance_registry"].parsed:
        raise ContractValidationError(
            "VerifiedFreezeContext registry was replaced"
        )
    expected_context = {
        "target_dataset_id": context.target_dataset_id,
        "target_dataset_version": context.target_dataset_version,
        "target_lifecycle": context.target_lifecycle,
        "target_use": context.target_use,
        "target_record_ids": list(context.target_record_ids),
        "target_mode": context.target_mode,
        "execution_mode": context.execution_mode,
        "requested_card_mode": context.requested_card_mode,
        "protocol_version": context.protocol_version,
    }
    if any(manifest[name] != value for name, value in expected_context.items()):
        raise ContractValidationError(
            "VerifiedFreezeContext target or lifecycle was replaced"
        )
    report = context.readiness_report
    if (
        report.readiness_decision != "ready"
        or report.target_dataset_id != context.target_dataset_id
        or report.target_dataset_version != context.target_dataset_version
        or report.target_lifecycle != context.target_lifecycle
        or report.target_use != context.target_use
        or report.target_record_ids != context.target_record_ids
        or report.target_mode != context.target_mode
        or report.execution_mode != context.execution_mode
        or report.requested_card_mode != context.requested_card_mode
        or report.manifest_sha256 != context.manifest_sha256
        or dict(report.policy_references) != dict(context.policy_references)
        or dict(report.evaluated_artifact_hashes)
        != {name: item.sha256 for name, item in context.artifacts.items()}
    ):
        raise ContractValidationError(
            "VerifiedFreezeContext report does not bind the captured snapshot"
        )
    if (
        context.registry.dataset_name != context.target_dataset_id
        or context.registry.dataset_version != context.target_dataset_version
        or tuple(
            sorted(item.candidate_id for item in context.registry.records)
        )
        != context.target_record_ids
    ):
        raise ContractValidationError(
            "VerifiedFreezeContext registry target identity is inconsistent"
        )
    return context
