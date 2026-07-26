# Preregistration candidate

Phase 1C creates snapshot `1.0.0` with status
`preregistration_candidate`. It is not preregistered and has no external
registration reference.

The snapshot verifies exact SHA-256 hashes for protocol `0.1.0`, lifecycle,
privacy, licence, annotation-schema, and split-policy files, plus a canonical
hash of the protocol metric registry. It freezes the research question, H0–H6,
V0–V5, optional V6, candidate primary outcomes, comparison regimes, the
60-record/10-per-stratum pilot design, statistical plan, exclusions,
failure-handling rules, and amendment policy.

The protocol itself remains unchanged at `draft_pre_registration`. The snapshot
permits no result claims.

Explicit blockers are:

- literature review incomplete;
- actual pilot dataset not acquired;
- human annotation process not yet executed;
- final non-inferiority margin unresolved;
- final sample size unresolved;
- provider/model selection unresolved; and
- external registration not completed.

The candidate is
[`research/dataset-governance/preregistration-candidate.json`](../../research/dataset-governance/preregistration-candidate.json).
Any policy edit invalidates its hash until an intentional new snapshot version
is created.
