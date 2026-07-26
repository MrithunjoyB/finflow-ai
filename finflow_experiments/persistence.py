"""Immutable filesystem persistence for offline research runs."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Mapping, Tuple

from finflow_core.contracts import (
    ContractValidationError,
    RunManifest,
    run_manifest_from_json,
    run_manifest_to_json,
)

from .v0 import V0RunResult, report_to_json


SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
EXPECTED_CHECKSUM_FILES = {
    "artefacts.json",
    "manifest.json",
    "report.json",
    "report.md",
}
SECRET_MARKERS = (
    '"api_key"',
    '"apikey"',
    "authorization: bearer",
    "-----begin private key-----",
)


class PersistenceError(RuntimeError):
    def __init__(self, error_code: str, redacted_message: str) -> None:
        super().__init__(redacted_message)
        self.error_code = error_code
        self.redacted_message = redacted_message


@dataclass(frozen=True)
class VerificationSummary:
    valid: bool
    checked_files: int
    mismatches: Tuple[str, ...]


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _validate_segment(value: str, field_name: str) -> None:
    if not SAFE_SEGMENT.fullmatch(value) or value in (".", ".."):
        raise PersistenceError(
            "PERSIST_PATH",
            f"{field_name} is not safe for immutable artefact persistence.",
        )


def _contains_secret_marker(files: Mapping[str, bytes]) -> bool:
    searchable = "\n".join(
        content.decode("utf-8", errors="ignore").casefold()
        for content in files.values()
    )
    return any(marker in searchable for marker in SECRET_MARKERS)


def persist_run(result: V0RunResult, output_root: Path) -> Path:
    """Write a run to a temporary sibling and atomically finalize it once."""
    manifest = result.manifest
    _validate_segment(manifest.experiment_id, "experiment_id")
    _validate_segment(manifest.run_id, "run_id")
    try:
        manifest_bytes = run_manifest_to_json(manifest).encode("utf-8")
    except ContractValidationError as exc:
        raise PersistenceError(
            "PERSIST_MANIFEST_INVALID",
            "Run manifest failed validation before persistence.",
        ) from exc
    report_json_bytes = report_to_json(result.report).encode("utf-8")
    report_markdown_bytes = result.report_markdown.encode("utf-8")
    initial_files = {
        "manifest.json": manifest_bytes,
        "report.json": report_json_bytes,
        "report.md": report_markdown_bytes,
    }
    if _contains_secret_marker(initial_files):
        raise PersistenceError(
            "PERSIST_SECRET",
            "Potential credential material was rejected from run artefacts.",
        )
    reference_hashes = {
        item.uri: item.sha256
        for item in manifest.artefact_references
        if item.uri in ("report.json", "report.md")
    }
    for filename in ("report.json", "report.md"):
        if reference_hashes.get(filename) != _digest(initial_files[filename]):
            raise PersistenceError(
                "PERSIST_HASH",
                "Report artefact hash does not match its RunManifest reference.",
            )

    try:
        root = output_root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        experiment_dir = root / manifest.experiment_id
        experiment_dir.mkdir(parents=True, exist_ok=True)
        final_dir = experiment_dir / manifest.run_id
        if final_dir.exists():
            raise PersistenceError(
                "PERSIST_CONFLICT",
                "A completed run with this identity already exists.",
            )
        temporary = Path(
            tempfile.mkdtemp(
                prefix=f".{manifest.run_id}.incomplete-",
                dir=str(experiment_dir),
            )
        )
        for filename, content in initial_files.items():
            (temporary / filename).write_bytes(content)
        artefacts = {
            "schema_version": "1.0.0",
            "state": "finalised",
            "run_id": manifest.run_id,
            "reproducibility_digest": result.reproducibility_digest,
            "artefacts": [
                {
                    "path": filename,
                    "sha256": _digest(content),
                    "byte_size": len(content),
                }
                for filename, content in sorted(initial_files.items())
            ],
        }
        artefacts_bytes = _json_bytes(artefacts)
        (temporary / "artefacts.json").write_bytes(artefacts_bytes)
        checksummed = dict(initial_files)
        checksummed["artefacts.json"] = artefacts_bytes
        checksum_text = "".join(
            f"{_digest(content)}  {filename}\n"
            for filename, content in sorted(checksummed.items())
        )
        (temporary / "checksums.sha256").write_bytes(checksum_text.encode("utf-8"))
        os.rename(str(temporary), str(final_dir))
        return final_dir
    except PersistenceError:
        raise
    except OSError as exc:
        raise PersistenceError(
            "PERSIST_WRITE",
            "Run artefacts could not be finalized safely.",
        ) from exc


def _load_checksums(run_dir: Path) -> Dict[str, str]:
    checksum_path = run_dir / "checksums.sha256"
    try:
        lines = checksum_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise PersistenceError(
            "CHECKSUM_MANIFEST_MISSING",
            "Checksum manifest could not be read.",
        ) from exc
    output: Dict[str, str] = {}
    for line in lines:
        parts = line.split("  ", 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            raise PersistenceError(
                "CHECKSUM_MANIFEST_INVALID",
                "Checksum manifest contains an invalid entry.",
            )
        filename = parts[1]
        path = PurePosixPath(filename)
        if (
            path.is_absolute()
            or len(path.parts) != 1
            or filename in ("", ".", "..")
        ):
            raise PersistenceError(
                "CHECKSUM_PATH_INVALID",
                "Checksum manifest contains an unsafe artefact path.",
            )
        if filename in output:
            raise PersistenceError(
                "CHECKSUM_MANIFEST_INVALID",
                "Checksum manifest contains duplicate paths.",
            )
        output[filename] = parts[0]
    return output


def verify_run(run_dir: Path) -> VerificationSummary:
    if ".incomplete-" in run_dir.name:
        return VerificationSummary(False, 0, ("run is incomplete",))
    try:
        checksums = _load_checksums(run_dir)
    except PersistenceError as exc:
        return VerificationSummary(False, 0, (exc.error_code,))
    mismatches = []
    if set(checksums) != EXPECTED_CHECKSUM_FILES:
        missing = EXPECTED_CHECKSUM_FILES - set(checksums)
        extra = set(checksums) - EXPECTED_CHECKSUM_FILES
        if missing:
            mismatches.append("missing checksums: " + ", ".join(sorted(missing)))
        if extra:
            mismatches.append("unexpected checksums: " + ", ".join(sorted(extra)))
    checked = 0
    for filename, expected in sorted(checksums.items()):
        target = run_dir / filename
        try:
            actual = _digest(target.read_bytes())
        except OSError:
            mismatches.append(f"{filename}: missing")
            continue
        checked += 1
        if actual != expected:
            mismatches.append(f"{filename}: checksum mismatch")
    try:
        metadata = json.loads((run_dir / "artefacts.json").read_text(encoding="utf-8"))
        if metadata.get("state") != "finalised":
            mismatches.append("artefacts.json: run is not finalised")
        for item in metadata.get("artefacts", []):
            filename = item.get("path")
            if filename not in {"manifest.json", "report.json", "report.md"}:
                mismatches.append("artefacts.json: unsafe or unexpected path")
                continue
            target_digest = _digest((run_dir / filename).read_bytes())
            if item.get("sha256") != target_digest:
                mismatches.append(f"artefacts.json: {filename} hash mismatch")
    except (OSError, ValueError, TypeError):
        mismatches.append("artefacts.json: invalid")
    try:
        run_manifest_from_json(
            (run_dir / "manifest.json").read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, ContractValidationError):
        mismatches.append("manifest.json: invalid RunManifest")
    return VerificationSummary(not mismatches, checked, tuple(mismatches))


def inspect_run(run_dir: Path) -> Dict[str, Any]:
    try:
        manifest = run_manifest_from_json(
            (run_dir / "manifest.json").read_text(encoding="utf-8")
        )
        artefacts = json.loads(
            (run_dir / "artefacts.json").read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, ValueError, ContractValidationError) as exc:
        raise PersistenceError(
            "INSPECT_INVALID_RUN",
            "Run directory does not contain valid finalized artefacts.",
        ) from exc
    verification = verify_run(run_dir)
    return {
        "run_id": manifest.run_id,
        "experiment_id": manifest.experiment_id,
        "variant": manifest.variant.value,
        "status": manifest.final_status.value,
        "dataset_id": manifest.dataset_id,
        "dataset_version": manifest.dataset_version,
        "record_document_id": manifest.document.document_id,
        "reproducibility_digest": artefacts.get("reproducibility_digest"),
        "facts": len(manifest.facts),
        "evidence_spans": len(manifest.evidence_spans),
        "claims": len(manifest.atomic_claims),
        "failures": [
            {
                "error_code": item.error_code,
                "stage": item.stage.value,
                "severity": item.severity.value,
                "fatal": item.fatal,
            }
            for item in manifest.failures
        ],
        "checksum_valid": verification.valid,
    }
