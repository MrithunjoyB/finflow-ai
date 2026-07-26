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
