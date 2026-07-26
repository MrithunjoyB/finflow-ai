"""Evidence-grounded, provider-free V0 deterministic reporting."""

from __future__ import annotations

import hashlib
import json
import subprocess
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from finflow_core.contracts import (
    ArtefactReference,
    AtomicClaim,
    DocumentRef,
    FailureRecord,
    MetricResult,
    RunManifest,
    contract_to_dict,
)
from finflow_core.enums import (
    ClaimKind,
    FailureSeverity,
    MetricFamily,
    PipelineStage,
    RunStatus,
    RunVariant,
)
from finflow_core.validation import validate_run_manifest

from .dataset import (
    BenchmarkRecord,
    DatasetManifest,
    PROTOCOL_VERSION,
    record_digest,
)
from .extraction import ExtractionResult, extract_document
from .ingestion import HarnessError, ingest_record


EXPERIMENT_ID = "phase1b-v0-engineering"
V0_VERSION = "0.1.0"


@dataclass(frozen=True)
class V0RunResult:
    manifest: RunManifest
    report: Mapping[str, Any]
    report_markdown: str
    reproducibility_digest: str


def _canonical_json(data: object) -> str:
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def report_to_json(report: Mapping[str, Any]) -> str:
    return _canonical_json(report)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _content_id(prefix: str, payload: object) -> str:
    return f"{prefix}_{_sha256_bytes(_canonical_json(payload).encode('utf-8'))[:24]}"


def _git_sha() -> str:
    repository = Path(__file__).resolve().parents[1]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repository),
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HarnessError(
            "VALID_CODE_IDENTITY",
            "validation",
            "Code commit identity could not be determined.",
        ) from exc
    return result.stdout.strip()


def _protocol_metadata(protocol_path: Path) -> Tuple[str, str]:
    try:
        raw = protocol_path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise HarnessError(
            "VALID_PROTOCOL",
            "validation",
            "Research protocol could not be read and validated.",
        ) from exc
    required_strata = [
        "revenue_performance",
        "expense_cost_control",
        "invoice_payables",
        "cashflow_liquidity",
        "marketing_finance",
        "mixed_ambiguous",
    ]
    v0 = next(
        (
            item
            for item in data.get("primary_variants", [])
            if item.get("id") == "V0_DETERMINISTIC"
        ),
        None,
    )
    if (
        data.get("protocol_version") != PROTOCOL_VERSION
        or data.get("status") != "draft_pre_registration"
        or data.get("dataset_strata") != required_strata
        or data.get("pilot_plan", {}).get("paired_documents_total") != 60
        or data.get("novelty", {}).get("status") != "unverified"
        or not v0
        or v0.get("generative_model_required") is not False
    ):
        raise HarnessError(
            "VALID_PROTOCOL",
            "Protocol identity or Phase 1B freeze invariants do not match.",
        )
    return data["protocol_version"], _sha256_bytes(raw)


def _fact_claims(extraction: ExtractionResult) -> Tuple[AtomicClaim, ...]:
    claims = []
    for fact in extraction.facts:
        derived = fact.derivation_formula is not None
        if fact.numeric_value is not None:
            displayed = (
                f"{fact.currency} {fact.numeric_value}"
                if fact.currency
                else str(fact.numeric_value)
            )
            text = f"{fact.label}: {displayed}."
        else:
            text = f"{fact.label}: {fact.raw_value}."
        payload = {
            "claim_type": (
                "deterministically_derived" if derived else "directly_extracted"
            ),
            "text": text,
            "evidence_ids": list(fact.evidence_ids),
            "source_fact_ids": [fact.fact_id],
        }
        claims.append(
            AtomicClaim(
                claim_id=_content_id("claim", payload),
                claim_text=text,
                claim_kind=ClaimKind.CALCULATION if derived else ClaimKind.OBSERVATION,
                producing_role=None,
                evidence_ids=fact.evidence_ids,
                source_fact_ids=(fact.fact_id,),
                uncertainty=(
                    "Deterministically derived from cited source facts."
                    if derived
                    else "Directly extracted from cited evidence."
                ),
                is_numeric_assertion=fact.numeric_value is not None,
                generation_stage=(
                    PipelineStage.METRIC_COMPUTATION
                    if derived
                    else PipelineStage.FACT_EXTRACTION
                ),
            )
        )
    return tuple(claims)


def _warning_claims(warnings: Sequence[str]) -> Tuple[AtomicClaim, ...]:
    return tuple(
        AtomicClaim(
            claim_id=_content_id(
                "claim", {"claim_type": "limitation_warning", "text": warning}
            ),
            claim_text=warning,
            claim_kind=ClaimKind.INTERPRETATION,
            producing_role=None,
            evidence_ids=(),
            source_fact_ids=(),
            uncertainty="Limitation or deterministic warning; not a verified fact.",
            is_numeric_assertion=False,
            generation_stage=PipelineStage.SYNTHESIS,
        )
        for warning in warnings
    )


def _metric(
    name: str,
    value: Decimal,
    unit: str,
    *,
    count: int = 1,
    numerator: Optional[Decimal] = None,
    denominator: Optional[Decimal] = None,
    warnings: Sequence[str] = (),
) -> MetricResult:
    return MetricResult(
        metric_name=name,
        metric_family=MetricFamily.OBJECTIVE,
        value=value,
        unit=unit,
        applicable_sample_count=count,
        numerator=numerator,
        denominator=denominator,
        calculation_version=V0_VERSION,
        warnings=tuple(warnings),
    )


def _metrics(
    extraction: ExtractionResult,
    factual_claims: Sequence[AtomicClaim],
    all_claims: Sequence[AtomicClaim],
) -> Tuple[MetricResult, ...]:
    linked = sum(
        bool(claim.evidence_ids or claim.source_fact_ids) for claim in factual_claims
    )
    unsupported = sum(
        claim.is_numeric_assertion
        and not claim.evidence_ids
        and not claim.source_fact_ids
        for claim in factual_claims
    )
    calculated = sum(fact.derivation_formula is not None for fact in extraction.facts)
    if factual_claims:
        link_rate = _metric(
            "evidence_linked_claim_rate",
            Decimal(linked) / Decimal(len(factual_claims)),
            "proportion",
            count=len(factual_claims),
            numerator=Decimal(linked),
            denominator=Decimal(len(factual_claims)),
        )
    else:
        link_rate = _metric(
            "evidence_linked_claim_rate",
            Decimal("0"),
            "not_applicable",
            count=0,
            warnings=("No factual claims were available for this document.",),
        )
    return (
        _metric("evidence_span_count", Decimal(len(extraction.evidence_spans)), "count"),
        _metric("fact_count", Decimal(len(extraction.facts)), "count"),
        _metric("claim_count", Decimal(len(all_claims)), "count"),
        link_rate,
        _metric("schema_validity_result", Decimal("1"), "boolean"),
        _metric("completion_status", Decimal("1"), "succeeded"),
        _metric("warning_count", Decimal(len(extraction.warnings)), "count"),
        _metric("deterministic_calculation_count", Decimal(calculated), "count"),
        _metric("unsupported_claim_count", Decimal(unsupported), "count"),
    )


def _report(
    record: BenchmarkRecord,
    extraction: ExtractionResult,
    claims: Sequence[AtomicClaim],
    status: RunStatus,
) -> Dict[str, Any]:
    fact_ids = {fact.fact_id: fact for fact in extraction.facts}
    claim_entries = []
    for claim in claims:
        source_fact = (
            fact_ids.get(claim.source_fact_ids[0]) if claim.source_fact_ids else None
        )
        claim_entries.append(
            {
                "claim_id": claim.claim_id,
                "claim_type": (
                    "limitation_warning"
                    if not claim.source_fact_ids
                    else (
                        "deterministically_derived"
                        if source_fact and source_fact.derivation_formula
                        else "directly_extracted"
                    )
                ),
                "statement": claim.claim_text,
                "evidence_ids": list(claim.evidence_ids),
                "source_fact_ids": list(claim.source_fact_ids),
                "derivation_formula": (
                    source_fact.derivation_formula if source_fact else None
                ),
            }
        )
    return {
        "report_schema_version": "1.0.0",
        "variant": RunVariant.V0_DETERMINISTIC.value,
        "document_identity": {
            "dataset_id": record.dataset_id,
            "dataset_version": record.dataset_version,
            "record_id": record.record_id,
            "document_id": record.document_id,
            "document_sha256": record.expected_sha256,
        },
        "detected_record_task_metadata": {
            "task_stratum": record.task_stratum,
            "media_type": record.media_type,
            "data_classification": record.data_classification.value,
            "fixture_only": record.data_status == "synthetic",
        },
        "extracted_facts": [contract_to_dict(item) for item in extraction.facts],
        "deterministic_calculations": [
            contract_to_dict(item)
            for item in extraction.facts
            if item.derivation_formula is not None
        ],
        "claims": claim_entries,
        "evidence_references": [
            {
                "evidence_id": item.evidence_id,
                "source_reference": item.source_reference,
                "source_excerpt": item.source_excerpt,
            }
            for item in extraction.evidence_spans
        ],
        "warnings": list(extraction.warnings),
        "unavailable_analyses": [
            "Executive recommendations are unavailable in V0.",
            "Trend analysis is unavailable unless sufficient ordered observations are supported.",
            "Currency conversion is unavailable; V0 never infers exchange rates.",
            "OCR is unavailable for image-only PDF content.",
        ],
        "run_status": status.value,
    }


def report_to_markdown(report: Mapping[str, Any]) -> str:
    identity = report["document_identity"]
    metadata = report["detected_record_task_metadata"]
    lines = [
        "# FinFlow V0 deterministic report",
        "",
        "This engineering-fixture report was generated without an LLM or provider.",
        "",
        "## Document identity",
        "",
        f"- Dataset: `{identity['dataset_id']}` `{identity['dataset_version']}`",
        f"- Record: `{identity['record_id']}`",
        f"- Document: `{identity['document_id']}`",
        f"- SHA-256: `{identity['document_sha256']}`",
        f"- Task stratum: `{metadata['task_stratum']}`",
        f"- Media type: `{metadata['media_type']}`",
        "",
        "## Grounded claims",
        "",
    ]
    claims = report["claims"]
    if claims:
        for item in claims:
            citations = item["evidence_ids"] or item["source_fact_ids"]
            citation_text = ", ".join(f"`{value}`" for value in citations)
            suffix = f" ({citation_text})" if citation_text else ""
            lines.append(f"- {item['statement']}{suffix}")
    else:
        lines.append("- No supported financial facts were available.")
    lines.extend(["", "## Warnings", ""])
    warnings = report["warnings"]
    lines.extend(f"- {item}" for item in warnings)
    if not warnings:
        lines.append("- None.")
    lines.extend(["", "## Unavailable analyses", ""])
    lines.extend(f"- {item}" for item in report["unavailable_analyses"])
    lines.extend(["", f"Run status: `{report['run_status']}`", ""])
    return "\n".join(lines)


def _base_references(
    protocol_hash: str,
    manifest: DatasetManifest,
    record: BenchmarkRecord,
    report: Mapping[str, Any],
    report_markdown: str,
) -> Tuple[ArtefactReference, ...]:
    report_json = report_to_json(report).encode("utf-8")
    return (
        ArtefactReference(
            artefact_id="protocol-sha256",
            artefact_type="protocol_metadata",
            uri="research/protocol.json",
            sha256=protocol_hash,
        ),
        ArtefactReference(
            artefact_id="dataset-manifest-sha256",
            artefact_type="dataset_metadata",
            uri="dataset-manifest",
            sha256=manifest.manifest_sha256,
        ),
        ArtefactReference(
            artefact_id="benchmark-record",
            artefact_type="dataset_record",
            uri=f"record:{record.record_id}",
            sha256=record_digest(record),
        ),
        ArtefactReference(
            artefact_id="report-json",
            artefact_type="report",
            uri="report.json",
            sha256=_sha256_bytes(report_json),
        ),
        ArtefactReference(
            artefact_id="report-markdown",
            artefact_type="report",
            uri="report.md",
            sha256=_sha256_bytes(report_markdown.encode("utf-8")),
        ),
    )


def _normalized_manifest(manifest: RunManifest) -> Dict[str, Any]:
    data = contract_to_dict(manifest)
    data["run_id"] = None
    data["started_at"] = None
    data["ended_at"] = None
    for failure in data["failures"]:
        failure["timestamp"] = None
    for execution in data["role_executions"]:
        execution["started_at"] = None
        execution["ended_at"] = None
        for failure in execution["failures"]:
            failure["timestamp"] = None
    for result in data["verification_results"]:
        result["timestamp"] = None
    data["artefact_references"] = [
        item
        for item in data["artefact_references"]
        if item["artefact_id"] != "reproducibility-digest"
    ]
    return data


def reproducibility_digest(
    manifest: RunManifest, report: Mapping[str, Any]
) -> str:
    normalized = {
        "manifest": _normalized_manifest(manifest),
        "report": report,
    }
    return _sha256_bytes(_canonical_json(normalized).encode("utf-8"))


def _finalize_digest(
    manifest: RunManifest, report: Mapping[str, Any]
) -> Tuple[RunManifest, str]:
    digest = reproducibility_digest(manifest, report)
    reference = ArtefactReference(
        artefact_id="reproducibility-digest",
        artefact_type="normalized_content_digest",
        uri=f"sha256:{digest}",
        sha256=digest,
    )
    finalized = replace(
        manifest,
        artefact_references=manifest.artefact_references + (reference,),
    )
    validate_run_manifest(finalized)
    return finalized, digest


def _run_id(record: BenchmarkRecord, started_at: datetime) -> str:
    stamp = started_at.strftime("%Y%m%dT%H%M%S%fZ")
    return f"v0-{record.record_id}-{stamp}-{uuid.uuid4().hex[:8]}"


def _success_result(
    *,
    manifest: DatasetManifest,
    record: BenchmarkRecord,
    ingested: Any,
    extraction: ExtractionResult,
    protocol_hash: str,
    code_sha: str,
    started_at: datetime,
) -> V0RunResult:
    ended_at = datetime.now(timezone.utc)
    fact_claims = _fact_claims(extraction)
    limitation_claims = _warning_claims(extraction.warnings)
    claims = fact_claims + limitation_claims
    report = _report(record, extraction, claims, RunStatus.SUCCEEDED)
    markdown = report_to_markdown(report)
    run_manifest = RunManifest(
        schema_version="1.0.0",
        run_id=_run_id(record, started_at),
        experiment_id=EXPERIMENT_ID,
        protocol_version=manifest.protocol_version,
        dataset_id=manifest.dataset_id,
        dataset_version=manifest.dataset_version,
        document=ingested.document,
        variant=RunVariant.V0_DETERMINISTIC,
        seed=None,
        started_at=started_at,
        ended_at=ended_at,
        final_status=RunStatus.SUCCEEDED,
        routing_decision=None,
        role_executions=(),
        facts=extraction.facts,
        evidence_spans=extraction.evidence_spans,
        atomic_claims=claims,
        verification_results=(),
        metric_results=_metrics(extraction, fact_claims, claims),
        failures=(),
        model_configurations=(),
        prompt_references=(),
        code_commit_sha=code_sha,
        artefact_references=_base_references(
            protocol_hash, manifest, record, report, markdown
        ),
        reproducibility_warnings=(
            "Synthetic engineering fixture; not benchmark evidence or a research result.",
            "V0 used no LLM, provider, prompt, router, or role execution.",
            "Protocol 0.1.0 is frozen for Phase 1B engineering validation while remaining draft_pre_registration.",
        ),
    )
    validate_run_manifest(run_manifest)
    run_manifest, digest = _finalize_digest(run_manifest, report)
    return V0RunResult(run_manifest, report, markdown, digest)


def _failed_result(
    *,
    manifest: DatasetManifest,
    record: BenchmarkRecord,
    failure: HarnessError,
    protocol_hash: str,
    code_sha: str,
    started_at: datetime,
) -> V0RunResult:
    ended_at = datetime.now(timezone.utc)
    stage = PipelineStage(failure.stage)
    failure_record = FailureRecord(
        stage=stage,
        error_code=failure.error_code,
        redacted_message=failure.redacted_message,
        severity=FailureSeverity.ERROR,
        retryable=failure.retryable,
        fatal=True,
        role=None,
        provider=None,
        timestamp=ended_at,
        artefact_reference=None,
    )
    document = DocumentRef(
        schema_version="1.0.0",
        document_id=record.document_id,
        sha256=failure.document_sha256 or record.expected_sha256,
        original_filename=Path(record.document_path).name,
        media_type=record.media_type,
        byte_size=failure.byte_size or 0,
        data_classification=record.data_classification,
        source_name=record.source,
        source_uri=None,
        licence=record.licence,
        synthetic=record.data_status == "synthetic",
        annotation_version=record.annotation_version,
    )
    extraction = ExtractionResult((), (), ())
    report = _report(record, extraction, (), RunStatus.FAILED)
    report["warnings"] = [f"{failure.error_code}: {failure.redacted_message}"]
    markdown = report_to_markdown(report)
    run_manifest = RunManifest(
        schema_version="1.0.0",
        run_id=_run_id(record, started_at),
        experiment_id=EXPERIMENT_ID,
        protocol_version=manifest.protocol_version,
        dataset_id=manifest.dataset_id,
        dataset_version=manifest.dataset_version,
        document=document,
        variant=RunVariant.V0_DETERMINISTIC,
        seed=None,
        started_at=started_at,
        ended_at=ended_at,
        final_status=RunStatus.FAILED,
        routing_decision=None,
        role_executions=(),
        facts=(),
        evidence_spans=(),
        atomic_claims=(),
        verification_results=(),
        metric_results=(
            _metric("completion_status", Decimal("0"), "failed"),
            _metric("schema_validity_result", Decimal("1"), "boolean"),
        ),
        failures=(failure_record,),
        model_configurations=(),
        prompt_references=(),
        code_commit_sha=code_sha,
        artefact_references=_base_references(
            protocol_hash, manifest, record, report, markdown
        ),
        reproducibility_warnings=(
            "Failed run preserved with a redacted stable failure code.",
            "No LLM, provider, prompt, router, or role execution was used.",
        ),
    )
    validate_run_manifest(run_manifest)
    run_manifest, digest = _finalize_digest(run_manifest, report)
    return V0RunResult(run_manifest, report, markdown, digest)


def execute_v0(
    manifest: DatasetManifest,
    record: BenchmarkRecord,
    manifest_path: Path,
    *,
    protocol_path: Optional[Path] = None,
) -> V0RunResult:
    """Execute V0 and represent supported ingestion failures as failed runs."""
    started_at = datetime.now(timezone.utc)
    repository = Path(__file__).resolve().parents[1]
    selected_protocol = protocol_path or repository / "research" / "protocol.json"
    protocol_version, protocol_hash = _protocol_metadata(selected_protocol)
    if protocol_version != manifest.protocol_version:
        raise HarnessError(
            "VALID_PROTOCOL",
            "validation",
            "Dataset and research protocol versions do not agree.",
        )
    code_sha = _git_sha()
    try:
        ingested = ingest_record(manifest_path, record)
        extraction = extract_document(ingested)
        return _success_result(
            manifest=manifest,
            record=record,
            ingested=ingested,
            extraction=extraction,
            protocol_hash=protocol_hash,
            code_sha=code_sha,
            started_at=started_at,
        )
    except HarnessError as exc:
        return _failed_result(
            manifest=manifest,
            record=record,
            failure=exc,
            protocol_hash=protocol_hash,
            code_sha=code_sha,
            started_at=started_at,
        )
