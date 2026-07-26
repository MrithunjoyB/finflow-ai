# Machine-readable research foundation

Phase 1A establishes research definitions and future runtime contracts without
changing the audited prototype pipeline.

- [`protocol.json`](protocol.json) is protocol version `0.1.0` with status
  `draft_pre_registration`.
- [`claim_ledger.json`](claim_ledger.json) records implementation, limitation,
  hypothesis, and unverified claims. It contains no research result claim.
- The human-readable index is
  [`docs/research/README.md`](../docs/research/README.md).
- The isolated typed contracts are in
  [`finflow_core`](../finflow_core/).
- [`phase1b-protocol-freeze.json`](phase1b-protocol-freeze.json) records the
  engineering freeze of protocol `0.1.0`; its status remains
  `draft_pre_registration`.
- The isolated offline harness is in
  [`finflow_experiments`](../finflow_experiments/), with its six synthetic
  fixture records under
  [`tests/fixtures/research/phase1b`](../tests/fixtures/research/phase1b/).

No pilot benchmark data has been generated and no comparative experiment has
been run. Phase 1B fixture runs are engineering validation only. Academic
novelty remains unverified pending the documented literature review.
