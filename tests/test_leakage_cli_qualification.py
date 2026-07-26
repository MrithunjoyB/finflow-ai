import json
from pathlib import Path

from finflow_experiments.cli import main

from phase1d_a1_helpers import read_json, write_json


PHASE1C = Path(__file__).parent / "fixtures" / "research" / "phase1c"


def test_qualified_human_output_never_says_passed(tmp_path: Path, capsys):
    registry = read_json(PHASE1C / "valid-registry.json")
    registry["records"][0]["screening_text"] = None
    registry_path = tmp_path / "registry.json"
    write_json(registry_path, registry)
    assignments_path = PHASE1C / "leakage-assignments.json"

    code = main(
        [
            "audit-leakage",
            "--registry",
            str(registry_path),
            "--assignments",
            str(assignments_path),
            "--executed-at",
            "2026-07-26T12:00:00+00:00",
        ]
    )
    output = capsys.readouterr().out.lower()

    assert code != 0
    assert "leakage audit passed" not in output
    assert "qualified" in output
    assert "coverage" in output
