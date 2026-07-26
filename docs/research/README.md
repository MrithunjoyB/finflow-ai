# FinFlow research foundation

This directory is the human-readable Phase 1A foundation for **FinFlow:
Evidence-Grounded, Cost-Aware Routing for Financial Document Analysis**. The
study is under construction: no benchmark has been generated, no comparative
result has been demonstrated, and academic novelty is unverified.

## Research documents

- [Problem and proposed contribution](problem-and-contribution.md)
- [Draft protocol](protocol.md)
- [Dataset and ground-truth specification](dataset-specification.md)
- [Metrics and analysis](metrics-and-analysis.md)
- [Failure taxonomy](failure-taxonomy.md)
- [Literature-review protocol](literature-review-protocol.md)
- [Limitations, privacy, and ethics](limitations-and-ethics.md)
- [Offline research harness](offline-harness.md)
- [V0 deterministic baseline](v0-deterministic-baseline.md)
- [Phase 1B engineering fixture policy](fixture-policy.md)
- [Persistence and reproducibility](reproducibility.md)

## Machine-readable sources

- [`research/protocol.json`](../../research/protocol.json) is the canonical
  versioned protocol (`0.1.0`, `draft_pre_registration`).
- [`research/claim_ledger.json`](../../research/claim_ledger.json) controls
  material project wording and evidence status.
- [`finflow_core`](../../finflow_core/) defines isolated future contracts.
- [`finflow_experiments`](../../finflow_experiments/) implements the isolated,
  offline Phase 1B dataset-validation and V0 workflow.
- [`research/phase1b-protocol-freeze.json`](../../research/phase1b-protocol-freeze.json)
  records that protocol `0.1.0` is frozen for Phase 1B engineering validation
  while remaining `draft_pre_registration`.

Phase 1B does not integrate the harness into the current server, production
parsing, routing, agents, evaluator, synthesis, providers, API, or frontend.
The six synthetic records are engineering fixtures, not the pilot dataset, and
no comparative result has been run.
