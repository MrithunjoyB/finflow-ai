import json
import subprocess
import sys
from pathlib import Path

from finflow_experiments.cli import main


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1b"
MANIFEST_PATH = ROOT / "manifest.json"


def test_module_help_is_useful():
    completed = subprocess.run(
        [sys.executable, "-m", "finflow_experiments.cli", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0
    assert "validate-dataset" in completed.stdout
    assert "run-v0" in completed.stdout
    assert "provider-free" in completed.stdout


def test_validate_dataset_json_success_and_no_writes(capsys):
    before = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in ROOT.rglob("*")
        if path.is_file()
    }
    code = main(
        [
            "validate-dataset",
            "--manifest",
            str(MANIFEST_PATH),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    after = {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in ROOT.rglob("*")
        if path.is_file()
    }

    assert code == 0
    assert payload["ok"] is True
    assert payload["record_count"] == 6
    assert before == after


def test_run_inspect_and_verify_commands(tmp_path, capsys):
    run_code = main(
        [
            "run-v0",
            "--manifest",
            str(MANIFEST_PATH),
            "--record-id",
            "fixture-cashflow-liquidity",
            "--output-root",
            str(tmp_path),
            "--json",
        ]
    )
    run_payload = json.loads(capsys.readouterr().out)
    run_dir = run_payload["run_dir"]

    inspect_code = main(["inspect-run", "--run-dir", run_dir, "--json"])
    inspect_payload = json.loads(capsys.readouterr().out)
    verify_code = main(["verify-run", "--run-dir", run_dir, "--json"])
    verify_payload = json.loads(capsys.readouterr().out)

    assert run_code == inspect_code == verify_code == 0
    assert run_payload["status"] == "succeeded"
    assert inspect_payload["checksum_valid"] is True
    assert verify_payload["valid"] is True


def test_invalid_record_has_stable_nonzero_exit(capsys, tmp_path):
    code = main(
        [
            "run-v0",
            "--manifest",
            str(MANIFEST_PATH),
            "--record-id",
            "not-present",
            "--output-root",
            str(tmp_path),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert code == 2
    assert payload["error_code"] == "VALID_DATASET_RECORD"
    assert not list(tmp_path.iterdir())


def test_validate_missing_manifest_is_redacted(capsys, tmp_path):
    missing = tmp_path / "private-name.json"
    code = main(
        ["validate-dataset", "--manifest", str(missing), "--json"]
    )
    payload = json.loads(capsys.readouterr().out)

    assert code == 2
    assert payload["error_code"] == "VALID_DATASET_RECORD"
    assert "private-name" not in payload["message"]


def test_verify_tampering_returns_artefact_exit_code(tmp_path, capsys):
    main(
        [
            "run-v0",
            "--manifest",
            str(MANIFEST_PATH),
            "--record-id",
            "fixture-expense-cost-control",
            "--output-root",
            str(tmp_path),
            "--json",
        ]
    )
    run_payload = json.loads(capsys.readouterr().out)
    run_dir = Path(run_payload["run_dir"])
    (run_dir / "report.json").write_text("{}", encoding="utf-8")

    code = main(["verify-run", "--run-dir", str(run_dir), "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert code == 4
    assert payload["valid"] is False


def test_failed_v0_is_persisted_and_returns_run_failure_exit(tmp_path, capsys):
    import shutil
    from finflow_experiments.dataset import compute_manifest_sha256

    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    data["records"][0]["expected_sha256"] = "a" * 64
    data["manifest_sha256"] = compute_manifest_sha256(data)
    copied_root = tmp_path / "dataset"
    copied_root.mkdir()
    shutil.copytree(ROOT / "documents", copied_root / "documents")
    bad_manifest = copied_root / "manifest.json"
    bad_manifest.write_text(json.dumps(data), encoding="utf-8")

    code = main(
        [
            "run-v0",
            "--manifest",
            str(bad_manifest),
            "--record-id",
            "fixture-revenue-performance",
            "--output-root",
            str(tmp_path / "runs"),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert code == 3
    assert payload["status"] == "failed"
    assert payload["failure_codes"] == ["VALID_HASH_MISMATCH"]
    assert Path(payload["run_dir"]).is_dir()
