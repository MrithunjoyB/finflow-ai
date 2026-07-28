# Preregistration candidate

Phase 1D-A updates governance policy/schema hashes and records the change in a
[machine-readable policy amendment](policy-amendments.md). Protocol version
`0.1.0`, status `draft_pre_registration`, and snapshot status
`preregistration_candidate` remain unchanged in meaning. No result claim is
added.

Phase 1C created snapshot `1.0.0`; Phase 1D-A advances its governance references
in snapshot `1.1.0` with status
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

Phase 1D-A.1 refreshes governance references to semantic version `3.0.0` and
adds the real split-field-registry hash. Protocol `0.1.0`, status
`draft_pre_registration`, snapshot status `preregistration_candidate`, and the
absence of result claims remain unchanged.

Phase 1D-A.2 advances the candidate snapshot to `1.2.0` and adds the pinned
canonical semantic digest for protocol `0.1.0`. Strict validation now requires
the snapshot and protocol to agree on the research question, H0–H6, V0–V6,
primary outcomes, comparison regimes, pilot counts and strata, analysis
strategy, exclusions, and metric registry. Regenerating file hashes cannot
make post-hoc preregistration meaning valid. Protocol meaning and status remain
unchanged; external registration is still incomplete.
