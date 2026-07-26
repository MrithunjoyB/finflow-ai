"""Immutable, read-once evidence snapshot for freeze and card decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Mapping, Optional, Tuple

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


@dataclass(frozen=True)
class VerifiedFreezeContext:
    """A single immutable byte snapshot and its final readiness decision."""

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
    requested_card_mode: str
    evaluated_at: datetime
    protocol_version: str
    policy_references: Mapping[str, str]
    code_commit_sha: Optional[str]
    code_worktree_clean: bool
    source_tree_sha256: Optional[str]
    registry: GovernanceRegistry
    readiness_report: "FreezeReadinessReport"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "artifacts",
            MappingProxyType(dict(self.artifacts)),
        )
        object.__setattr__(
            self,
            "policy_references",
            MappingProxyType(dict(self.policy_references)),
        )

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
