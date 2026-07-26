# FinFlow research foundation

Phase 1D-A governance hardening is documented in:

- [Cross-artifact freeze readiness](freeze-readiness.md)
- [Governance integrity invariants](governance-integrity.md)
- [Governance policy amendments](policy-amendments.md)
- [Verified freeze context](verified-freeze-context.md)
- [Evidence-bound dataset cards](evidence-bound-dataset-cards.md)
- [Readiness decision semantics](readiness-decision-semantics.md)

The project remains pre-acquisition and pre-registration. These controls are
engineering evidence, not pilot data or research results. Phase 1D-B remains
the next phase for real-data quarantine and admission infrastructure.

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
- [Dataset governance and lifecycle](dataset-governance.md)
- [Annotation handbook](annotation-handbook.md)
- [Adjudication protocol](adjudication-protocol.md)
- [Leakage prevention and splitting](leakage-and-splitting.md)
- [Privacy, consent, licence, and provenance](privacy-and-provenance.md)
- [Preregistration candidate](preregistration-candidate.md)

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
- [`research/dataset-governance`](../../research/dataset-governance/) contains
  Phase 1C machine-readable lifecycle, annotation, split, privacy, licence, and
  preregistration-candidate policies.
- [`finflow_core/dataset_contracts.py`](../../finflow_core/dataset_contracts.py)
  contains the separate immutable data-governance and annotation contracts.

Phase 1B does not integrate the harness into the current server, production
parsing, routing, agents, evaluator, synthesis, providers, API, or frontend.
The six synthetic records are engineering fixtures, not the pilot dataset, and
no comparative result has been run.

Phase 1C adds only governed candidate-development infrastructure and small
synthetic engineering/calibration fixtures. It acquires no real document,
creates no pilot record, runs no V1–V6 comparison, and does not change the
production pipeline or frontend. The preregistration snapshot remains
`preregistration_candidate`; its unresolved blocker list includes the
literature review, actual pilot acquisition, human annotation, final
non-inferiority margin, final sample size, provider/model choice, and external
registration.
