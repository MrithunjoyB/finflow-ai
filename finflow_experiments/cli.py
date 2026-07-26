"""Command-line entry point for the offline FinFlow research harness."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from finflow_core.contracts import ContractValidationError
from finflow_core.dataset_contracts import (
    dataset_contract_to_dict,
    load_annotation_bundle,
    load_governance_registry,
    load_split_assignments,
)

from .annotation import agreement_report, validate_annotations
from .dataset_card import render_dataset_card
from .dataset import load_dataset_manifest
from .governance import governance_summary, validate_governance
from .ingestion import HarnessError, validate_dataset_files
from .leakage import audit_leakage
from .freeze_readiness import (
    build_verified_freeze_context,
    evaluate_freeze_readiness,
)
from .persistence import PersistenceError, inspect_run, persist_run, verify_run
from .preregistration import check_preregistration
from .splits import load_policy, plan_split, split_plan_to_dict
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
    elif data.get("command") == "validate-governance":
        print(
            f"valid governance registry {data['dataset_name']} "
            f"{data['dataset_version']}: {data['record_count']} candidates"
        )
    elif data.get("command") == "validate-annotations":
        print(
            f"valid annotation bundle {data['bundle_id']}: "
            f"{data['annotation_count']} annotations"
        )
    elif data.get("command") == "plan-split":
        print(
            f"wrote {data['assignment_count']} deterministic assignments "
            f"to {data['output']}"
        )
    elif data.get("command") == "audit-leakage":
        if data.get("qualification_status") == "unqualified_pass" and data.get(
            "passed"
        ):
            print(
                f"unqualified leakage audit passed: "
                f"{data['finding_count']} findings; "
                f"coverage={data.get('coverage_ratio', 'unknown')}"
            )
        else:
            print(
                "leakage audit not eligible for unqualified pass: "
                f"qualification={data.get('qualification_status', 'unknown')}; "
                f"coverage={data.get('coverage_ratio', 'unknown')}; "
                f"{data['finding_count']} findings"
            )
            skipped = [
                item["dimension"]
                for item in data.get("dimensions", ())
                if not item.get("executed", False)
            ]
            if skipped:
                print("skipped dimensions: " + ", ".join(skipped))
    elif data.get("command") == "agreement-report":
        print(
            f"agreement report for {data['bundle_id']}: "
            f"{data['metric_count']} field-appropriate metrics"
        )
    elif data.get("command") == "render-dataset-card":
        print(f"wrote deterministic dataset card to {data['output']}")
    elif data.get("command") == "preregistration-check":
        print(
            f"valid {data['status']} snapshot: "
            f"{data['checked_reference_count']} hashes verified"
        )
    elif data.get("command") == "freeze-readiness":
        print(
            f"freeze readiness {data['readiness_decision']}: "
            f"{data['report_id']}"
        )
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
            "Validate research fixtures, govern candidate data and annotations, "
            "and execute the offline, provider-free V0 deterministic baseline."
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

    governance = subparsers.add_parser(
        "validate-governance",
        help="strictly validate a governed candidate registry without writes",
    )
    governance.add_argument("--registry", required=True, type=Path)
    governance.add_argument(
        "--evaluated-at",
        help="timezone-aware ISO 8601 governance evaluation timestamp",
    )
    governance.add_argument(
        "--target-use",
        default="governance_development",
        help="explicit consent scope being evaluated",
    )
    _add_json_flag(governance)

    annotations = subparsers.add_parser(
        "validate-annotations",
        help="strictly validate assignments, annotations, adjudication, and gold records",
    )
    annotations.add_argument("--annotations", required=True, type=Path)
    _add_json_flag(annotations)

    split = subparsers.add_parser(
        "plan-split",
        help="create a deterministic group-aware split plan at an explicit output path",
    )
    split.add_argument("--registry", required=True, type=Path)
    split.add_argument("--policy", required=True, type=Path)
    split.add_argument("--output", required=True, type=Path)
    split.add_argument(
        "--previous-assignments",
        type=Path,
        help="required when replacing a protected assignment plan",
    )
    _add_json_flag(split)

    leakage = subparsers.add_parser(
        "audit-leakage",
        help="audit exact, normalised, near-duplicate, and related-group leakage",
    )
    leakage.add_argument("--registry", required=True, type=Path)
    leakage.add_argument("--assignments", required=True, type=Path)
    leakage.add_argument(
        "--executed-at",
        help="timezone-aware ISO 8601 audit execution timestamp",
    )
    _add_json_flag(leakage)

    agreement = subparsers.add_parser(
        "agreement-report",
        help="compute field-appropriate two-rater agreement without result claims",
    )
    agreement.add_argument("--annotations", required=True, type=Path)
    _add_json_flag(agreement)

    card = subparsers.add_parser(
        "render-dataset-card",
        help="render a deterministic claim-conservative dataset card",
    )
    card.add_argument("--registry", type=Path)
    card.add_argument("--output", required=True, type=Path)
    card.add_argument(
        "--mode",
        choices=("development", "frozen", "release"),
        default="development",
    )
    card.add_argument(
        "--readiness-report",
        type=Path,
        help="legacy detached reports are rejected for frozen cards",
    )
    card.add_argument(
        "--manifest",
        type=Path,
        help="required to construct a fresh verified context for frozen cards",
    )
    _add_json_flag(card)

    preregistration = subparsers.add_parser(
        "preregistration-check",
        help="verify candidate status and every frozen protocol/policy hash",
    )
    preregistration.add_argument("--snapshot", required=True, type=Path)
    _add_json_flag(preregistration)

    readiness = subparsers.add_parser(
        "freeze-readiness",
        help="validate the complete governed dataset artifact graph",
    )
    readiness.add_argument(
        "--manifest",
        required=True,
        type=Path,
        help="manifest containing explicit paths and SHA-256 hashes",
    )
    readiness.add_argument(
        "--output",
        type=Path,
        help="optional explicit output path for the deterministic report",
    )
    _add_json_flag(readiness)
    return parser


def _optional_datetime(value: Optional[str], name: str) -> Optional[datetime]:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(f"{name} must be ISO 8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ContractValidationError(f"{name} must be timezone-aware")
    return parsed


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


def _validate_governance_command(args: argparse.Namespace) -> int:
    registry = validate_governance(
        args.registry,
        evaluated_at=_optional_datetime(
            args.evaluated_at,
            "evaluated_at",
        ),
        intended_use=args.target_use,
    )
    data = governance_summary(registry)
    data.update({"command": "validate-governance", "ok": True})
    _emit(data, args.json)
    return EXIT_OK


def _validate_annotations_command(args: argparse.Namespace) -> int:
    bundle = validate_annotations(args.annotations)
    _emit(
        {
            "command": "validate-annotations",
            "ok": True,
            "bundle_id": bundle.bundle_id,
            "lifecycle_class": bundle.lifecycle_class.value,
            "assignment_count": len(bundle.assignments),
            "annotation_count": len(bundle.annotations),
            "adjudication_count": len(bundle.adjudications),
            "gold_count": len(bundle.gold_annotations),
        },
        args.json,
    )
    return EXIT_OK


def _write_text(path: Path, payload: str) -> None:
    if not path.parent.is_dir():
        raise ContractValidationError("output parent directory does not exist")
    try:
        path.write_text(payload, encoding="utf-8")
    except OSError as exc:
        raise ContractValidationError("output could not be written safely") from exc


def _plan_split_command(args: argparse.Namespace) -> int:
    registry = load_governance_registry(args.registry)
    policy = load_policy(args.policy)
    previous = (
        ()
        if args.previous_assignments is None
        else load_split_assignments(args.previous_assignments)
    )
    assignments, report = plan_split(
        registry,
        policy,
        previous_assignments=previous,
    )
    payload = split_plan_to_dict(assignments, report)
    _write_text(
        args.output,
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
    )
    _emit(
        {
            "command": "plan-split",
            "ok": True,
            "assignment_count": len(assignments),
            "policy_version": policy.policy_version,
            "seed": policy.random_seed,
            "output": str(args.output),
            "balance_report": report["balance"],
        },
        args.json,
    )
    return EXIT_OK


def _audit_leakage_command(args: argparse.Namespace) -> int:
    registry = load_governance_registry(args.registry)
    assignments = load_split_assignments(args.assignments)
    result = audit_leakage(
        registry,
        assignments,
        executed_at=_optional_datetime(args.executed_at, "executed_at"),
    )
    finding_count = (
        len(result.exact_duplicates)
        + len(result.normalised_duplicates)
        + len(result.near_duplicate_pairs)
        + len(result.group_leakage)
    )
    data = dataset_contract_to_dict(result)
    data.update(
        {
            "command": "audit-leakage",
            "ok": (
                result.passed
                and result.qualification_status == "unqualified_pass"
            ),
            "finding_count": finding_count,
        }
    )
    _emit(data, args.json)
    return (
        EXIT_OK
        if result.passed
        and result.qualification_status == "unqualified_pass"
        else EXIT_ARTEFACT
    )


def _agreement_report_command(args: argparse.Namespace) -> int:
    bundle = load_annotation_bundle(args.annotations)
    report = agreement_report(bundle)
    payload = dataset_contract_to_dict(report)
    payload.update(
        {
            "command": "agreement-report",
            "ok": True,
            "metric_count": len(report["metrics"]),
        }
    )
    _emit(payload, args.json)
    return EXIT_OK


def _render_dataset_card_command(args: argparse.Namespace) -> int:
    if args.mode == "release":
        raise ContractValidationError(
            "release mode is disabled until release-specific governance is implemented"
        )
    if args.readiness_report is not None:
        raise ContractValidationError(
            "detached readiness reports cannot render frozen dataset cards"
        )
    if args.mode == "development":
        if args.registry is None:
            raise ContractValidationError(
                "development dataset cards require --registry"
            )
        registry = load_governance_registry(args.registry)
        context = None
    else:
        if args.manifest is None:
            raise ContractValidationError(
                "frozen dataset cards require --manifest"
            )
        context = build_verified_freeze_context(args.manifest)
        registry = context.registry
    rendered = render_dataset_card(
        registry,
        mode=args.mode,
        verified_context=context,
    )
    _write_text(args.output, rendered)
    _emit(
        {
            "command": "render-dataset-card",
            "ok": True,
            "dataset_name": registry.dataset_name,
            "dataset_version": registry.dataset_version,
            "mode": args.mode,
            "output": str(args.output),
            "sha256": hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
        },
        args.json,
    )
    return EXIT_OK


def _freeze_readiness_command(args: argparse.Namespace) -> int:
    report = evaluate_freeze_readiness(args.manifest)
    payload = report.to_dict()
    if args.output is not None:
        _write_text(
            args.output,
            json.dumps(
                payload,
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
            + "\n",
        )
    payload.update(
        {
            "command": "freeze-readiness",
            "ok": report.readiness_decision == "ready",
        }
    )
    _emit(payload, args.json)
    return (
        EXIT_OK
        if report.readiness_decision == "ready"
        else EXIT_ARTEFACT
    )


def _preregistration_check_command(args: argparse.Namespace) -> int:
    result = check_preregistration(args.snapshot)
    snapshot = result["snapshot"]
    _emit(
        {
            "command": "preregistration-check",
            "ok": True,
            "snapshot_version": snapshot.snapshot_version,
            "status": snapshot.status,
            "protocol_version": snapshot.protocol_version,
            "checked_reference_count": len(result["checked_references"]),
            "blockers": list(snapshot.blockers),
            "external_registration_completed": False,
            "result_claim_count": 0,
        },
        args.json,
    )
    return EXIT_OK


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
        if args.command == "validate-governance":
            return _validate_governance_command(args)
        if args.command == "validate-annotations":
            return _validate_annotations_command(args)
        if args.command == "plan-split":
            return _plan_split_command(args)
        if args.command == "audit-leakage":
            return _audit_leakage_command(args)
        if args.command == "agreement-report":
            return _agreement_report_command(args)
        if args.command == "render-dataset-card":
            return _render_dataset_card_command(args)
        if args.command == "preregistration-check":
            return _preregistration_check_command(args)
        if args.command == "freeze-readiness":
            return _freeze_readiness_command(args)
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
