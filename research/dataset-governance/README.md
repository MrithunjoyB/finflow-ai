# Dataset governance

Current governance semantics are version `2.0.0`; the transition from Phase 1C
is recorded in
`amendments/phase1d-a-governance-hardening.json`. Version `1.0.0` development
artefacts remain historical evidence but cannot satisfy protected freeze
readiness.

This directory contains versioned policy infrastructure for candidate-source
registration, privacy and consent review, human annotation, group-aware
splitting, leakage auditing, dataset-card generation, and a preregistration
candidate.

It contains no pilot dataset and no research result. The Phase 1B records remain
`engineering_fixture` testing artefacts. Small Phase 1C synthetic records live
under `tests/fixtures/research/phase1c` and are also restricted to engineering
or annotation-calibration use.

Machine-readable policies:

- `lifecycle-policy.json` separates the four dataset classes and governs state
  transitions.
- `annotation-schema.json` fixes source-grounded, Decimal-preserving annotation
  fields and dual-review requirements.
- `split-policy.json` records the future 60-record pilot freeze without
  acquiring any pilot record or fixing main-study proportions.
- `privacy-policy.json` records screening, human review, redaction, processing,
  and retention controls.
- `licence-policy.json` separates analysis, redistribution, and derived-
  annotation permission.
- `preregistration-candidate.json` (added after policy hashes are calculated)
  remains a candidate until every listed blocker is resolved and an external
  registration is recorded.
