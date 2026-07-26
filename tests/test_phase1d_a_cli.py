import json
import subprocess
import sys
from pathlib import Path

from finflow_experiments.cli import main
from phase1d_a1_helpers import assume_manifest_code_provenance


ROOT = Path(__file__).parent / "fixtures" / "research"
PHASE1C = ROOT / "phase1c"
READY = ROOT / "phase1d_a" / "valid_bundle"


def test_help_lists_freeze_readiness():
    completed = subprocess.run(
        [sys.executable, "-m", "finflow_experiments.cli", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0
    assert "freeze-readiness" in completed.stdout


def test_freeze_readiness_cli_accepts_complete_bundle(capsys, monkeypatch):
    assume_manifest_code_provenance(
        monkeypatch, READY / "freeze-readiness-manifest.json"
    )
    code = main(
        [
            "freeze-readiness",
            "--manifest",
            str(READY / "freeze-readiness-manifest.json"),
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 0
    assert result["readiness_decision"] == "ready"
    assert result["ok"] is True


def test_qualified_leakage_is_not_unconditional_cli_success(
    tmp_path,
    capsys,
):
    registry = json.loads(
        (PHASE1C / "valid-registry.json").read_text(encoding="utf-8")
    )
    registry["records"][0]["screening_text"] = None
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    assignments = json.loads(
        (PHASE1C / "leakage-assignments.json").read_text(encoding="utf-8")
    )
    assigned_ids = {
        item["record_id"] for item in assignments["assignments"]
    }
    assignments["assignments"] = [
        item
        for item in assignments["assignments"]
        if item["record_id"] in {
            record["candidate_id"] for record in registry["records"]
        }
    ]
    assert assignments["assignments"] or assigned_ids
    assignments_path = tmp_path / "assignments.json"
    assignments_path.write_text(json.dumps(assignments), encoding="utf-8")

    code = main(
        [
            "audit-leakage",
            "--registry",
            str(registry_path),
            "--assignments",
            str(assignments_path),
            "--executed-at",
            "2026-07-26T12:00:00+00:00",
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code != 0
    assert result["qualification_status"] == "qualified_pass"
    assert result["ok"] is False


def test_dataset_card_cli_modes(tmp_path, capsys, monkeypatch):
    assume_manifest_code_provenance(
        monkeypatch, READY / "freeze-readiness-manifest.json"
    )
    development = tmp_path / "development.md"
    code = main(
        [
            "render-dataset-card",
            "--registry",
            str(PHASE1C / "valid-registry.json"),
            "--output",
            str(development),
            "--mode",
            "development",
            "--json",
        ]
    )
    assert code == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "development"

    report_path = tmp_path / "readiness.json"
    code = main(
        [
            "freeze-readiness",
            "--manifest",
            str(READY / "freeze-readiness-manifest.json"),
            "--output",
            str(report_path),
            "--json",
        ]
    )
    assert code == 0
    capsys.readouterr()
    frozen = tmp_path / "frozen.md"
    code = main(
        [
            "render-dataset-card",
            "--registry",
            str(READY / "registry.json"),
            "--output",
            str(frozen),
            "--mode",
            "frozen",
            "--manifest",
            str(READY / "freeze-readiness-manifest.json"),
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 0
    assert result["mode"] == "frozen"
    assert "Supporting artefact hashes" in frozen.read_text(encoding="utf-8")
