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

## Machine-readable sources

- [`research/protocol.json`](../../research/protocol.json) is the canonical
  versioned protocol (`0.1.0`, `draft_pre_registration`).
- [`research/claim_ledger.json`](../../research/claim_ledger.json) controls
  material project wording and evidence status.
- [`finflow_core`](../../finflow_core/) defines isolated future contracts.

Phase 1A does not integrate these contracts into the current server, parsing,
routing, agent, evaluator, synthesis, provider, API, or frontend code.
