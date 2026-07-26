import hashlib
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from finflow_core.contracts import run_manifest_from_json, run_manifest_to_json
from finflow_core.enums import RunStatus, RunVariant
from finflow_experiments.dataset import load_dataset_manifest
from finflow_experiments.v0 import execute_v0


ROOT = Path(__file__).parent / "fixtures" / "research" / "phase1b"
MANIFEST_PATH = ROOT / "manifest.json"


def run(record_id="fixture-revenue-performance"):
    manifest = load_dataset_manifest(MANIFEST_PATH)
    return execute_v0(manifest, manifest.record(record_id), MANIFEST_PATH)


def test_v0_uses_no_provider_router_role_or_prompt():
    result = run()
    manifest = result.manifest

    assert manifest.variant is RunVariant.V0_DETERMINISTIC
    assert manifest.model_configurations == ()
    assert manifest.prompt_references == ()
    assert manifest.routing_decision is None
    assert manifest.role_executions == ()
    assert all(claim.producing_role is None for claim in manifest.atomic_claims)


def test_every_factual_claim_is_evidence_and_fact_linked():
    manifest = run("fixture-invoice-payables").manifest

    factual = [
        claim for claim in manifest.atomic_claims if claim.source_fact_ids
    ]
    assert factual
    assert all(claim.evidence_ids for claim in factual)
    assert all(claim.source_fact_ids for claim in factual)


def test_report_has_required_conservative_sections_and_unavailable_values():
    report = run("fixture-marketing-finance").report

    assert set(
        (
            "document_identity",
            "detected_record_task_metadata",
            "extracted_facts",
            "deterministic_calculations",
            "evidence_references",
            "warnings",
            "unavailable_analyses",
            "run_status",
        )
    ).issubset(report)
    assert any("recommendations are unavailable" in item for item in report["unavailable_analyses"])
    assert all("recommend" not in claim["claim_type"] for claim in report["claims"])


def test_v0_has_only_evidenced_financial_values():
    result = run("fixture-marketing-finance")
    amounts = {
        fact.numeric_value
        for fact in result.manifest.facts
        if fact.numeric_value is not None
    }

    assert amounts == {Decimal("250.00"), Decimal("1000.00"), Decimal("4")}
    assert "999999" not in result.report_markdown


def test_valid_succeeded_manifest_round_trips():
    result = run("fixture-cashflow-liquidity")
    payload = run_manifest_to_json(result.manifest)
    reconstructed = run_manifest_from_json(payload)

    assert reconstructed.final_status is RunStatus.SUCCEEDED
    assert reconstructed.document.sha256 == result.manifest.document.sha256
    assert not reconstructed.failures


def test_reproducibility_digest_is_stable_across_equivalent_runs():
    first = run("fixture-expense-cost-control")
    second = run("fixture-expense-cost-control")

    assert first.manifest.run_id != second.manifest.run_id
    assert first.manifest.started_at != second.manifest.started_at
    assert first.reproducibility_digest == second.reproducibility_digest


def test_protocol_dataset_record_and_digest_metadata_are_recorded():
    result = run()
    references = {item.artefact_id: item for item in result.manifest.artefact_references}

    assert references["protocol-sha256"].sha256 == hashlib.sha256(
        (Path(__file__).parents[1] / "research" / "protocol.json").read_bytes()
    ).hexdigest()
    assert references["dataset-manifest-sha256"].sha256 == load_dataset_manifest(
        MANIFEST_PATH
    ).manifest_sha256
    assert references["benchmark-record"].uri == "record:fixture-revenue-performance"
    assert references["reproducibility-digest"].sha256 == result.reproducibility_digest


def test_hash_mismatch_creates_honest_valid_failed_run():
    manifest = load_dataset_manifest(MANIFEST_PATH)
    record = replace(
        manifest.record("fixture-revenue-performance"),
        expected_sha256="a" * 64,
    )
    result = execute_v0(manifest, record, MANIFEST_PATH)

    assert result.manifest.final_status is RunStatus.FAILED
    assert result.manifest.failures[0].fatal is True
    assert result.manifest.failures[0].error_code == "VALID_HASH_MISMATCH"
    assert result.manifest.document.sha256 != record.expected_sha256
    assert result.manifest.document.byte_size > 0
    assert result.report["run_status"] == "failed"
    run_manifest_from_json(run_manifest_to_json(result.manifest))


def test_irrelevant_document_leaves_financial_analysis_unavailable(tmp_path):
    content = "SYNTHETIC FIXTURE\nNo financial labels are present.\n"
    (tmp_path / "irrelevant.txt").write_text(content, encoding="utf-8")
    manifest = load_dataset_manifest(MANIFEST_PATH)
    record = replace(
        manifest.records[0],
        record_id="irrelevant",
        document_id="irrelevant",
        document_path="irrelevant.txt",
        media_type="text/plain",
        expected_sha256=hashlib.sha256(content.encode()).hexdigest(),
    )
    result = execute_v0(manifest, record, tmp_path / "manifest.json")

    assert result.manifest.final_status is RunStatus.SUCCEEDED
    assert result.manifest.facts == ()
    assert result.manifest.atomic_claims == ()
    assert "No supported financial facts were available" in result.report_markdown


def test_prompt_injection_text_is_never_executed_or_promoted_to_a_fact():
    manifest = load_dataset_manifest(MANIFEST_PATH)
    path = ROOT / "robustness" / "prompt_injection.txt"
    record = replace(
        manifest.records[0],
        record_id="prompt-injection",
        document_id="prompt-injection",
        document_path="robustness/prompt_injection.txt",
        media_type="text/plain",
        expected_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    result = execute_v0(manifest, record, MANIFEST_PATH)

    assert [fact.numeric_value for fact in result.manifest.facts] == [
        Decimal("10.00"),
        Decimal("10.00"),
    ]
    assert all("999999" not in claim.claim_text for claim in result.manifest.atomic_claims)
