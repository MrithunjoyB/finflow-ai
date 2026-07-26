import hashlib
import json
import shutil
from pathlib import Path


READY = (
    Path(__file__).parent
    / "fixtures"
    / "research"
    / "phase1d_a"
    / "valid_bundle"
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def copied_ready_bundle(tmp_path: Path) -> Path:
    destination = tmp_path / "bundle"
    shutil.copytree(READY, destination)
    manifest_path = destination / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    for item in manifest["artifacts"].values():
        referenced = Path(item["path"])
        if not referenced.is_absolute():
            original = (READY / referenced).resolve()
            try:
                relative = original.relative_to(READY.resolve())
            except ValueError:
                item["path"] = str(original)
            else:
                item["path"] = str((destination / relative).resolve())
    write_json(manifest_path, manifest)
    return destination


def bind_artifact(bundle: Path, name: str, path: Path) -> None:
    manifest_path = bundle / "freeze-readiness-manifest.json"
    manifest = read_json(manifest_path)
    manifest["artifacts"][name] = {
        "path": str(path.resolve()),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    write_json(manifest_path, manifest)


def mutate_artifact(bundle: Path, name: str, mutation) -> Path:
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    path = Path(manifest["artifacts"][name]["path"])
    if not path.is_absolute():
        path = bundle / path
    if not path.resolve().is_relative_to(bundle.resolve()):
        copied = bundle / f"{name}.json"
        shutil.copyfile(path, copied)
        path = copied
    payload = read_json(path)
    mutation(payload)
    write_json(path, payload)
    bind_artifact(bundle, name, path)
    return path


def assume_manifest_code_provenance(monkeypatch, manifest_path: Path) -> None:
    import finflow_experiments.freeze_readiness as readiness

    manifest = read_json(manifest_path)
    monkeypatch.setattr(
        readiness,
        "_runtime_code_provenance",
        lambda _root: readiness._RuntimeCodeIdentity(
            commit_sha=manifest["code_commit_sha"],
            worktree_clean=True,
            source_tree_sha256=manifest["load_bearing_source_sha256"],
        ),
    )


def refresh_lifecycle_lineage(bundle: Path) -> None:
    from finflow_experiments.evidence_contracts import canonical_sha256

    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    registry_path = Path(
        manifest["artifacts"]["governance_registry"]["path"]
    )
    lineage_path = Path(manifest["artifacts"]["lifecycle_lineage"]["path"])
    registry = read_json(registry_path)
    lineage = read_json(lineage_path)
    lineage["registry_sha256"] = hashlib.sha256(
        registry_path.read_bytes()
    ).hexdigest()
    for record, evidence in zip(registry["records"], lineage["records"]):
        evidence["immutable_origin_sha256"] = canonical_sha256(
            {
                "record_id": record["candidate_id"],
                "origin_lifecycle_class": record["origin_lifecycle_class"],
                "source_id": record["source_provenance"]["source_id"],
                "source_fingerprint": record["source_provenance"][
                    "source_fingerprint"
                ],
                "document_fingerprint": record["document_fingerprint"],
            }
        )
        evidence["lifecycle_history_sha256"] = canonical_sha256(
            record["lifecycle_transitions"]
        )
        evidence["workflow_history_sha256"] = canonical_sha256(
            {
                "states": record["workflow_history"],
                "transitions": record["workflow_transition_records"],
            }
        )
    write_json(lineage_path, lineage)
    bind_artifact(bundle, "lifecycle_lineage", lineage_path)


def refresh_agreement_report(bundle: Path) -> None:
    from finflow_core.dataset_contracts import (
        annotation_bundle_from_dict,
        dataset_contract_to_dict,
    )
    from finflow_experiments.annotation import agreement_report
    from finflow_experiments.evidence_contracts import canonical_sha256

    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    annotation_path = Path(
        manifest["artifacts"]["annotation_bundle"]["path"]
    )
    agreement_path = Path(manifest["artifacts"]["agreement_report"]["path"])
    parsed_bundle = annotation_bundle_from_dict(read_json(annotation_path))
    recomputed = agreement_report(parsed_bundle)
    agreement = read_json(agreement_path)
    agreement["annotation_bundle_sha256"] = hashlib.sha256(
        annotation_path.read_bytes()
    ).hexdigest()
    agreement["record_pair_count"] = recomputed["record_pair_count"]
    agreement["metrics"] = dataset_contract_to_dict(recomputed["metrics"])
    agreement["warnings"] = list(recomputed["warnings"])
    stable = {
        key: value
        for key, value in agreement.items()
        if key not in ("report_id", "report_digest")
    }
    agreement["report_digest"] = canonical_sha256(stable)
    agreement["report_id"] = "agreement-" + agreement["report_digest"][:16]
    write_json(agreement_path, agreement)
    bind_artifact(bundle, "agreement_report", agreement_path)


def refresh_annotation_sidecars(bundle: Path) -> None:
    manifest = read_json(bundle / "freeze-readiness-manifest.json")
    annotation_path = Path(
        manifest["artifacts"]["annotation_bundle"]["path"]
    )
    annotation = read_json(annotation_path)
    for artifact, key, source in (
        ("annotation_assignments", "assignments", "assignments"),
        ("adjudications", "adjudications", "adjudications"),
        ("gold_records", "gold_records", "gold_annotations"),
    ):
        path = Path(manifest["artifacts"][artifact]["path"])
        write_json(
            path,
            {
                "schema_version": "3.0.0",
                key: annotation[source],
            },
        )
        bind_artifact(bundle, artifact, path)


def adjudicated_annotation_payload(
    timestamp: str,
    *,
    selected_annotation_id: str = "annotation-ready-a",
):
    from finflow_core.dataset_contracts import (
        _adjudication_from_dict,
        deterministic_json,
    )

    payload = read_json(READY / "annotation-bundle.json")
    payload["annotations"][1]["task_stratum"] = "mixed_ambiguous"
    decision = {
        "record_id": "phase1d-a-ready-001",
        "disputed_fields": ["task_stratum"],
        "independent_annotation_ids": [
            "annotation-ready-a",
            "annotation-ready-b",
        ],
        "resolution": "retain revenue_performance from the first source review",
        "resolution_rationale": "fixture source-grounded resolution",
        "adjudicator_id": "fixture-independent-adjudicator",
        "escalation_status": "resolved",
        "confidence": "1",
        "timestamp": timestamp,
        "adjudication_id": "adjudication-ready-001",
        "annotation_schema_version": "3.0.0",
        "resolved_fields": ["task_stratum"],
        "field_resolutions": [
            {
                "field_name": "task_stratum",
                "selected_annotation_id": selected_annotation_id,
            }
        ],
    }
    parsed_decision = _adjudication_from_dict(decision)
    payload["adjudications"] = [decision]
    payload["gold_annotations"][0].update(
        {
            "adjudication_status": "completed",
            "final_adjudicator_id": "fixture-independent-adjudicator",
            "adjudication_rationale": decision["resolution_rationale"],
            "adjudication_id": decision["adjudication_id"],
            "adjudication_digest": hashlib.sha256(
                deterministic_json(parsed_decision).encode("utf-8")
            ).hexdigest(),
            "resolved_fields": ["task_stratum"],
        }
    )
    return payload
