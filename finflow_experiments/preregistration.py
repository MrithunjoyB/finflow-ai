"""Validation for the Phase 1C preregistration-candidate snapshot."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Optional

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    PreregistrationSnapshot,
    load_preregistration_snapshot,
    load_split_policy,
)
from finflow_experiments.evidence_contracts import (
    split_field_registry_from_dict,
    validate_split_policy_semantics,
)
from finflow_experiments.protocol_contracts import (
    protocol_from_dict,
    validate_preregistration_protocol_alignment,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repository_root(start: Path) -> Path:
    for candidate in (start,) + tuple(start.parents):
        if (candidate / ".git").exists():
            return candidate
    raise ContractValidationError(
        "preregistration snapshot is not inside the canonical repository"
    )


def _resolve_reference(root: Path, reference: str) -> Path:
    target = (root / reference).resolve()
    resolved_root = root.resolve()
    if resolved_root != target and resolved_root not in target.parents:
        raise ContractValidationError(
            "preregistration references must remain inside the repository"
        )
    if not target.is_file():
        raise ContractValidationError(
            "a preregistration reference was not found"
        )
    return target


def check_preregistration(
    path: Path, repository_root: Optional[Path] = None
) -> Dict[str, object]:
    snapshot = load_preregistration_snapshot(path)
    root = (
        repository_root.resolve()
        if repository_root is not None
        else _repository_root(path.resolve().parent)
    )
    protocol_path = _resolve_reference(root, snapshot.protocol_reference)
    annotation_path = _resolve_reference(
        root, snapshot.annotation_schema_reference
    )
    split_path = _resolve_reference(root, snapshot.split_policy_reference)
    expected = {
        snapshot.protocol_reference: snapshot.protocol_sha256,
        snapshot.annotation_schema_reference: snapshot.annotation_schema_sha256,
        snapshot.split_policy_reference: snapshot.split_policy_sha256,
    }
    for reference_and_hash in snapshot.dataset_policy_hashes:
        reference, digest = reference_and_hash.rsplit(":", 1)
        expected[reference] = digest
    checked = []
    for reference in sorted(expected):
        target = _resolve_reference(root, reference)
        if _sha256(target) != expected[reference]:
            raise ContractValidationError(
                "preregistration reference hash does not match"
            )
        checked.append(reference)

    try:
        protocol_raw = json.loads(protocol_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(
            "canonical protocol could not be parsed safely"
        ) from exc
    protocol = protocol_from_dict(protocol_raw)
    if protocol.protocol_version != snapshot.protocol_version:
        raise ContractValidationError("snapshot protocol version does not match")
    if protocol.status != "draft_pre_registration":
        raise ContractValidationError(
            "canonical protocol status must remain draft_pre_registration"
        )
    validate_preregistration_protocol_alignment(snapshot, protocol)
    annotation_schema = json.loads(annotation_path.read_text(encoding="utf-8"))
    if annotation_schema.get("schema_version") != snapshot.annotation_schema_version:
        raise ContractValidationError("snapshot annotation schema version does not match")
    split_policy = load_split_policy(split_path)
    if split_policy.policy_version != snapshot.split_policy_version:
        raise ContractValidationError("snapshot split policy version does not match")
    field_registry_reference = next(
        (
            reference
            for reference in expected
            if reference.endswith("split-field-registry.json")
        ),
        None,
    )
    if field_registry_reference is None:
        raise ContractValidationError(
            "snapshot does not bind the split field registry"
        )
    field_registry_path = _resolve_reference(root, field_registry_reference)
    try:
        field_registry_raw = json.loads(
            field_registry_path.read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(
            "split field registry could not be parsed safely"
        ) from exc
    field_registry = split_field_registry_from_dict(field_registry_raw)
    validate_split_policy_semantics(
        split_policy,
        field_registry,
        target_mode="benchmark_freeze",
    )
    return {
        "snapshot": snapshot,
        "checked_references": tuple(checked),
        "protocol_status": protocol.status,
        "external_registration_completed": False,
        "result_claim_count": 0,
    }
