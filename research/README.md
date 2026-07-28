# Machine-readable research foundation

Phase 1D-A is the pre-acquisition governance-hardening checkpoint. It adds
versioned global-state validation, executable split/leakage controls, and
freeze-readiness evidence without changing protocol `0.1.0`, admitting real
data, or implementing V1-V6. See
[`docs/research/freeze-readiness.md`](../docs/research/freeze-readiness.md).

Phase 1D-A.1 binds that gate to a read-once verified context, strict
policy/agreement/lineage contracts, exact target semantics, complete leakage
recomputation, executable split targets, and clean code provenance. It remains
pre-acquisition and makes no research-result claim.

Phase 1D-A.2 seals that context with factory attestation and deep immutability,
pins complete protocol/split semantics, enforces causal evidence order,
machine-readable processing rights, captured prior-state claims, strict
schema-3 inputs, typed findings, and transitive local source provenance.

Phase 1D-A.3 re-evaluates actual prior artefact bytes before issuing a sealed
reassignment proof, completes dependency-safe global finding reduction, and
adds literal dynamic-import provenance with fail-closed unresolved names.
Protocol `0.1.0` remains unchanged and draft; no real data, provider call,
variant execution, or result was added.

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
- [`dataset-governance`](dataset-governance/) contains Phase 1C versioned
  lifecycle, annotation, split, privacy, licence, and
  preregistration-candidate policies.
- Phase 1C contracts are isolated in
  [`finflow_core/dataset_contracts.py`](../finflow_core/dataset_contracts.py);
  governed CLI operations remain provider-free in
  [`finflow_experiments`](../finflow_experiments/).

No pilot benchmark data has been generated and no comparative experiment has
been run. Phase 1B fixture runs are engineering validation only. Academic
novelty remains unverified pending the documented literature review.

Phase 1C still contains no pilot or main-study document. Its small fixtures are
explicitly `engineering_fixture` or `annotation_calibration`, and neither class
may enter final evaluation. The preregistration snapshot status is
`preregistration_candidate`, not preregistered; all unresolved decisions and
the absence of research results remain explicit.
