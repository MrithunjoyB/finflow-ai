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

    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    if protocol.get("protocol_version") != snapshot.protocol_version:
        raise ContractValidationError("snapshot protocol version does not match")
    if protocol.get("status") != "draft_pre_registration":
        raise ContractValidationError(
            "canonical protocol status must remain draft_pre_registration"
        )
    if protocol.get("research_question") != snapshot.research_question:
        raise ContractValidationError("snapshot research question does not match")
    if tuple(item["id"] for item in protocol.get("hypotheses", [])) != snapshot.hypotheses:
        raise ContractValidationError("snapshot hypotheses do not match protocol")
    if tuple(item["id"] for item in protocol.get("primary_variants", [])) != snapshot.primary_variants:
        raise ContractValidationError("snapshot primary variants do not match protocol")
    if tuple(item["id"] for item in protocol.get("optional_variants", [])) != snapshot.optional_variants:
        raise ContractValidationError("snapshot optional variants do not match protocol")
    metric_payload = json.dumps(
        protocol.get("metric_registry"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if hashlib.sha256(metric_payload).hexdigest() != snapshot.metric_registry_sha256:
        raise ContractValidationError("snapshot metric registry hash does not match")
    annotation_schema = json.loads(annotation_path.read_text(encoding="utf-8"))
    if annotation_schema.get("schema_version") != snapshot.annotation_schema_version:
        raise ContractValidationError("snapshot annotation schema version does not match")
    split_policy = load_split_policy(split_path)
    if split_policy.policy_version != snapshot.split_policy_version:
        raise ContractValidationError("snapshot split policy version does not match")
    return {
        "snapshot": snapshot,
        "checked_references": tuple(checked),
        "protocol_status": protocol["status"],
        "external_registration_completed": False,
        "result_claim_count": 0,
    }
