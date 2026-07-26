# Offline research harness

`finflow_experiments` is the isolated Phase 1B execution package for validating
versioned datasets and running `V0_DETERMINISTIC`. It is not imported by the
Flask server, prototype pipeline, router, agents, evaluator, synthesis code, or
frontend.

## Commands

Run commands from the repository root with the project environment active:

```bash
python -m finflow_experiments.cli validate-dataset \
  --manifest tests/fixtures/research/phase1b/manifest.json

python -m finflow_experiments.cli run-v0 \
  --manifest tests/fixtures/research/phase1b/manifest.json \
  --record-id fixture-revenue-performance \
  --output-root /tmp/finflow-runs

python -m finflow_experiments.cli inspect-run \
  --run-dir /tmp/finflow-runs/phase1b-v0-engineering/<run-id>

python -m finflow_experiments.cli verify-run \
  --run-dir /tmp/finflow-runs/phase1b-v0-engineering/<run-id>
```

Every command accepts `--json`. Validation is read-only. `run-v0` requires an
explicit output root so it cannot silently write runtime artefacts into tracked
source. Exit codes are `0` for success, `2` for invalid input, `3` for a safely
persisted failed analysis run, and `4` for persistence or checksum failure.

## Supported input

- `.csv` declared as `text/csv`;
- UTF-8 `.txt` declared as `text/plain`;
- text-layer `.pdf` declared as `application/pdf`.

The harness checks safe relative paths, extension/media agreement, byte limits,
non-empty content, UTF-8 decoding, PDF signatures, CSV structure, document
SHA-256, and parser failures. It rejects encrypted, malformed, and image-only
PDFs. OCR and silent content fallback are intentionally absent. Documents are
read in place and are not copied into run directories.

Dataset records and manifests are frozen dataclasses reconstructed with exact
field sets. Unknown fields, unknown strata, bad hashes, unsafe paths, missing
source/licence data, contradictory classifications, and private data without
consent metadata are rejected.

This package makes no provider call, needs no environment secret, and contains
no production API.
