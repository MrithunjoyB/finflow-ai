# Governance policy amendments

Governance semantics changed in Phase 1D-A, so the Phase 1C `1.0.0` meanings
were not silently overwritten. Lifecycle, privacy, licence, annotation, split,
split-algorithm, and leakage-algorithm versions advance to `2.0.0`. Phase 1C
artefacts remain loadable as historical development evidence but cannot satisfy
a protected freeze.

The machine-readable amendment is
`research/dataset-governance/amendments/phase1d-a-governance-hardening.json`.
It records previous/new versions, changed invariants, reason, compatibility
impact, and explicit absence of real data or results.

The research question, hypotheses, variants, metrics, pilot sample plan, and
statistical commitments did not change. Therefore `research/protocol.json`
remains version `0.1.0` with status `draft_pre_registration`. The
preregistration snapshot advances only to refresh governance references and
remains `preregistration_candidate`.

Any future semantic change requires another amendment. Protected split
reassignment additionally requires the previous assignment artefact, a new
policy version, reason, reviewer, timezone-aware timestamp, prior assignment
digest, and changed assignment digest.

Phase 1D-A.1 advances governance, lifecycle, privacy, licence, annotation, and
split semantics to `3.0.0`; manifest/readiness schemas advance to `2.0.0`.
The bounded correction is recorded in
`research/dataset-governance/amendments/phase1d-a1-evidence-binding.json`.
It records the migrated synthetic fixture and unchanged protocol and
preregistration meaning. The Phase 1D-A amendment remains unchanged history.

Phase 1D-A.2 is recorded separately in
`research/dataset-governance/amendments/phase1d-a2-sealed-evidence-graph.json`.
Manifest/readiness contracts advance to `3.0.0`; processing-rights and bounded
prior-state attestation contracts are `1.0.0`. The benchmark split policy
retains `3.0.0` because its intended complete executable content did not
change; its semantic identity is now pinned. The simulation-only split profile
is corrected to `3.0.1` because its content differs from the benchmark policy.

Protocol `0.1.0` remains unchanged and `draft_pre_registration`; the accepted
canonical protocol now has a pinned complete semantic digest. The
preregistration candidate advances to `1.2.0` only to bind that digest and
refresh the split-policy byte hash. It remains
`preregistration_candidate`. No real data or result was introduced.

Phase 1D-A.3 is recorded in
`research/dataset-governance/amendments/phase1d-a3-prior-authority-readiness.json`.
Manifest and report schemas remain `3.0.0`; the unkeyed prior-state
attestation remains a schema-`1.0.0` claim rather than authority. A new
simulation-only split profile `3.0.2` governs protected reassignment from an
actually re-evaluated `3.0.1` prior state and requires the evaluator-issued
sealed proof. Protocol `0.1.0` and preregistration status remain unchanged; no
real data or result was introduced.
