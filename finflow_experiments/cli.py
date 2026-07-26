"""Command-line entry point for the offline FinFlow research harness."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from finflow_core.contracts import ContractValidationError

from .dataset import load_dataset_manifest
from .ingestion import HarnessError, validate_dataset_files
from .persistence import PersistenceError, inspect_run, persist_run, verify_run
from .v0 import execute_v0


EXIT_OK = 0
EXIT_INPUT = 2
EXIT_RUN_FAILED = 3
EXIT_ARTEFACT = 4


def _emit(data: Dict[str, Any], machine_readable: bool) -> None:
    if machine_readable:
        print(json.dumps(data, ensure_ascii=False, sort_keys=True))
        return
    if data.get("command") == "validate-dataset":
        print(
            f"valid dataset {data['dataset_id']} {data['dataset_version']}: "
            f"{data['record_count']} records, {data['document_count']} documents"
        )
    elif data.get("command") == "run-v0":
        print(
            f"{data['status']} V0 run {data['run_id']} "
            f"for {data['record_id']}"
        )
        print(f"run directory: {data['run_dir']}")
        print(f"reproducibility digest: {data['reproducibility_digest']}")
        if data.get("failure_codes"):
            print("failures: " + ", ".join(data["failure_codes"]))
    elif data.get("command") == "inspect-run":
        print(
            f"run {data['run_id']}: {data['status']} "
            f"({data['facts']} facts, {data['claims']} claims, "
            f"checksums {'valid' if data['checksum_valid'] else 'invalid'})"
        )
        print(f"reproducibility digest: {data['reproducibility_digest']}")
    elif data.get("command") == "verify-run":
        print(
            f"checksums {'valid' if data['valid'] else 'invalid'}: "
            f"{data['checked_files']} files checked"
        )
        for mismatch in data["mismatches"]:
            print(f"- {mismatch}")
    else:
        print(data.get("message", "Command completed."))


def _emit_error(
    command: str,
    error_code: str,
    message: str,
    machine_readable: bool,
) -> None:
    payload = {
        "command": command,
        "ok": False,
        "error_code": error_code,
        "message": message,
    }
    if machine_readable:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    else:
        print(f"{error_code}: {message}", file=sys.stderr)


def _add_json_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit one machine-readable JSON object",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m finflow_experiments.cli",
        description=(
            "Validate synthetic research fixtures and execute the offline, "
            "provider-free V0 deterministic baseline."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-dataset",
        help="strictly validate a manifest and all referenced documents without writes",
    )
    validate.add_argument("--manifest", required=True, type=Path)
    _add_json_flag(validate)

    run = subparsers.add_parser(
        "run-v0",
        help="execute and immutably persist one deterministic V0 fixture run",
    )
    run.add_argument("--manifest", required=True, type=Path)
    run.add_argument("--record-id", required=True)
    run.add_argument(
        "--output-root",
        required=True,
        type=Path,
        help="explicit untracked output directory; no source-tree default is used",
    )
    _add_json_flag(run)

    inspect = subparsers.add_parser(
        "inspect-run",
        help="show a concise summary of one finalized run",
    )
    inspect.add_argument("--run-dir", required=True, type=Path)
    _add_json_flag(inspect)

    verify = subparsers.add_parser(
        "verify-run",
        help="verify persisted artefact checksums and manifest validity",
    )
    verify.add_argument("--run-dir", required=True, type=Path)
    _add_json_flag(verify)
    return parser


def _validate_command(args: argparse.Namespace) -> int:
    manifest = load_dataset_manifest(args.manifest)
    documents = validate_dataset_files(args.manifest, manifest.records)
    _emit(
        {
            "command": "validate-dataset",
            "ok": True,
            "dataset_id": manifest.dataset_id,
            "dataset_version": manifest.dataset_version,
            "classification": manifest.classification,
            "manifest_sha256": manifest.manifest_sha256,
            "record_count": len(manifest.records),
            "document_count": len(documents),
            "strata": [item.task_stratum for item in manifest.records],
        },
        args.json,
    )
    return EXIT_OK


def _run_command(args: argparse.Namespace) -> int:
    manifest = load_dataset_manifest(args.manifest)
    record = manifest.record(args.record_id)
    result = execute_v0(manifest, record, args.manifest)
    run_dir = persist_run(result, args.output_root)
    failure_codes = [item.error_code for item in result.manifest.failures]
    _emit(
        {
            "command": "run-v0",
            "ok": result.manifest.final_status.value == "succeeded",
            "run_id": result.manifest.run_id,
            "record_id": record.record_id,
            "status": result.manifest.final_status.value,
            "run_dir": str(run_dir),
            "reproducibility_digest": result.reproducibility_digest,
            "failure_codes": failure_codes,
        },
        args.json,
    )
    return EXIT_OK if not failure_codes else EXIT_RUN_FAILED


def _inspect_command(args: argparse.Namespace) -> int:
    data = inspect_run(args.run_dir)
    data.update({"command": "inspect-run", "ok": True})
    _emit(data, args.json)
    return EXIT_OK


def _verify_command(args: argparse.Namespace) -> int:
    summary = verify_run(args.run_dir)
    data = {
        "command": "verify-run",
        "ok": summary.valid,
        "valid": summary.valid,
        "checked_files": summary.checked_files,
        "mismatches": list(summary.mismatches),
    }
    _emit(data, args.json)
    return EXIT_OK if summary.valid else EXIT_ARTEFACT


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate-dataset":
            return _validate_command(args)
        if args.command == "run-v0":
            return _run_command(args)
        if args.command == "inspect-run":
            return _inspect_command(args)
        if args.command == "verify-run":
            return _verify_command(args)
    except ContractValidationError as exc:
        _emit_error(
            args.command,
            "VALID_DATASET_RECORD",
            str(exc),
            args.json,
        )
        return EXIT_INPUT
    except HarnessError as exc:
        _emit_error(
            args.command,
            exc.error_code,
            exc.redacted_message,
            args.json,
        )
        return EXIT_INPUT
    except PersistenceError as exc:
        _emit_error(
            args.command,
            exc.error_code,
            exc.redacted_message,
            args.json,
        )
        return EXIT_ARTEFACT
    except Exception:
        _emit_error(
            args.command,
            "HARNESS_UNEXPECTED",
            "Offline harness command failed unexpectedly.",
            args.json,
        )
        return EXIT_ARTEFACT
    parser.error("unknown command")
    return EXIT_INPUT


if __name__ == "__main__":
    raise SystemExit(main())
