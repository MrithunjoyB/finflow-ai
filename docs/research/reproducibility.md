# Phase 1B persistence and reproducibility

Each V0 run records the experiment and run IDs, protocol version and SHA-256,
dataset identity and manifest SHA-256, benchmark-record identity and digest,
document SHA-256, V0 variant, code commit, timestamps, terminal status, typed
facts/evidence/claims/metrics, warnings, failures, and relative artefact
references.

## Immutable layout

```text
<output-root>/
  phase1b-v0-engineering/
    <run-id>/
      manifest.json
      report.json
      report.md
      artefacts.json
      checksums.sha256
```

Files are written into a hidden sibling directory whose name contains
`.incomplete-`. Finalization uses one atomic rename and refuses an existing run
directory. A failed analytical run can still be safely finalized with a valid
fatal `FailureRecord`. A storage failure leaves no falsely finalized directory.

JSON uses sorted keys, compact separators, UTF-8, and string-encoded `Decimal`
values. `artefacts.json` records the finalized state and hashes of the manifest
and reports. `checksums.sha256` covers those files plus `artefacts.json`; as the
checksum control file, it cannot self-hash. `verify-run` rejects unsafe checksum
paths, missing or extra entries, invalid manifests, changed content, and
metadata/hash disagreement.

## Normalized digest

The reproducibility digest hashes normalized RunManifest content together with
the structured report. It excludes run ID, wall-clock timestamps, and only the
self-referential digest artefact entry. It retains protocol, dataset,
record/document, code, evidence, fact, claim, metric, warning, failure, and
stable report hashes. Equivalent runs on the same input and code therefore have
different run IDs but identical normalized digests.

The digest proves deterministic engineering equivalence; it is not a research
quality result or a claim of novelty.
