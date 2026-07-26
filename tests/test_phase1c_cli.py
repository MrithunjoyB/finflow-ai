import json
import subprocess
import sys
from pathlib import Path

from finflow_experiments.cli import main


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1c"
REPOSITORY = Path(__file__).resolve().parents[1]


def test_help_lists_all_governance_commands():
    completed = subprocess.run(
        [sys.executable, "-m", "finflow_experiments.cli", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0
    for command in (
        "validate-governance",
        "validate-annotations",
        "plan-split",
        "audit-leakage",
        "agreement-report",
        "render-dataset-card",
        "preregistration-check",
    ):
        assert command in completed.stdout


def test_governance_validation_does_not_mutate_input(capsys):
    fixture = ROOT / "valid-registry.json"
    before = fixture.read_bytes()

    code = main(
        ["validate-governance", "--registry", str(fixture), "--json"]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 0
    assert result["record_count"] == 2
    assert fixture.read_bytes() == before


def test_invalid_private_consent_has_stable_redacted_failure(capsys):
    code = main(
        [
            "validate-governance",
            "--registry",
            str(ROOT / "invalid-private-consent.json"),
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 2
    assert result["error_code"] == "VALID_DATASET_RECORD"
    assert "invalid-private-consent.json" not in result["message"]


def test_annotation_agreement_split_and_card_commands(tmp_path, capsys):
    annotation_code = main(
        [
            "validate-annotations",
            "--annotations",
            str(ROOT / "annotations.json"),
            "--json",
        ]
    )
    annotation = json.loads(capsys.readouterr().out)
    agreement_code = main(
        [
            "agreement-report",
            "--annotations",
            str(ROOT / "annotations.json"),
            "--json",
        ]
    )
    agreement = json.loads(capsys.readouterr().out)
    plan_path = tmp_path / "split.json"
    split_code = main(
        [
            "plan-split",
            "--registry",
            str(ROOT / "valid-registry.json"),
            "--policy",
            str(ROOT / "fixture-split-policy.json"),
            "--output",
            str(plan_path),
            "--json",
        ]
    )
    split = json.loads(capsys.readouterr().out)
    card_path = tmp_path / "dataset-card.md"
    card_code = main(
        [
            "render-dataset-card",
            "--registry",
            str(ROOT / "valid-registry.json"),
            "--output",
            str(card_path),
            "--json",
        ]
    )
    card = json.loads(capsys.readouterr().out)

    assert annotation_code == agreement_code == split_code == card_code == 0
    assert annotation["annotation_count"] == 2
    assert agreement["metric_count"] >= 10
    assert split["assignment_count"] == 2
    assert plan_path.is_file()
    assert card["ok"] is True
    assert "Dataset card" in card_path.read_text(encoding="utf-8")


def test_leakage_cli_returns_audit_failure_and_detects_fixture(capsys):
    code = main(
        [
            "audit-leakage",
            "--registry",
            str(ROOT / "leakage-registry.json"),
            "--assignments",
            str(ROOT / "leakage-assignments.json"),
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 4
    assert result["passed"] is False
    assert result["exact_duplicates"]
    assert result["entity_leakage"]


def test_preregistration_cli_verifies_candidate(capsys):
    code = main(
        [
            "preregistration-check",
            "--snapshot",
            str(
                REPOSITORY
                / "research"
                / "dataset-governance"
                / "preregistration-candidate.json"
            ),
            "--json",
        ]
    )
    result = json.loads(capsys.readouterr().out)

    assert code == 0
    assert result["status"] == "preregistration_candidate"
    assert result["external_registration_completed"] is False
    assert result["result_claim_count"] == 0
