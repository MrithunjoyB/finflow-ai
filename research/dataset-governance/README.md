# Dataset governance

Current evidence-bound governance semantics are version `3.0.0`; the bounded
correction is recorded in
`amendments/phase1d-a1-evidence-binding.json`; Phase 1D-A.2 sealed-graph
corrections are recorded in
`amendments/phase1d-a2-sealed-evidence-graph.json`; Phase 1D-A.3 prior-authority,
global-reducer, and dynamic-provenance corrections are recorded in
`amendments/phase1d-a3-prior-authority-readiness.json`. The transition from
Phase 1C remains recorded in `amendments/phase1d-a-governance-hardening.json`. Version `1.0.0` development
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
- `split-field-registry.json` defines executable field types, extraction
  sources, grouping/balancing behavior, missing/unknown rules, protected
  boundary relevance, and algorithm compatibility.
- `privacy-policy.json` records screening, human review, redaction, processing,
  and retention controls.
- `licence-policy.json` separates analysis, redistribution, and derived-
  annotation permission.
- Per-freeze processing-rights artefacts bind source-purpose and local/provider
  execution permission to an exact target use and record set. The
  engineering-only valid fixture contains the current schema-`1.0.0` example.
- `preregistration-candidate.json` (added after policy hashes are calculated)
  remains a candidate until every listed blocker is resolved and an external
  registration is recorded.
