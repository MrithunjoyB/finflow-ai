# Leakage prevention and splitting

Phase 1D-A replaces decorative split fields with a versioned allowed-field
registry. Every accepted grouping field constrains components; every accepted
balancing field is measured against an enforced tolerance. Pilot strata are
validated by the six protocol identities, not count alone.

Leakage identity now binds the registry, eligible set, content fingerprints,
group identities, assignments, normalisation version, shingle size, threshold,
algorithm version, exclusions, and screening coverage. Registry creation time
and audit execution time are distinct. Each leakage dimension reports
executed/skipped status, inputs, inspection coverage, parameters, findings,
warnings, and qualified/unqualified status. Missing screening text cannot yield
an unqualified clean pass.

Splitting is group-first. Before assigning any boundary, the planner joins
records related by exact document fingerprint, deterministic normalised-text
fingerprint, token-shingle near-duplicate similarity, entity, template,
source-family, underlying record, repeated entity/reporting period, synthetic
generator family, or translation/reformat family. A joined component is
assigned as one unit under a recorded seed and algorithm version.

Normalisation uses Unicode NFKC, case-folding, punctuation-to-space
replacement, and collapsed whitespace. Near duplicates use transparent
three-token shingles and Jaccard similarity with a recorded threshold. This is
a screening aid, not perfect duplicate detection.

The balance report counts every split by stratum, media type, source type, data
classification, entity group, and template family. The same policy, seed, and
input deterministically reproduce assignments and assignment digests.

Engineering fixtures remain outside research evaluation. Calibration remains
outside confirmatory evaluation. The future pilot is one separately frozen set
of exactly 60 records, with 10 per stratum. Main-study development and
protected-evaluation proportions are intentionally unresolved until pilot power
analysis. Protected assignments cannot change without a new policy version and
amendment record.

The Phase 1C split policy freezes only the future pilot rule:
[`research/dataset-governance/split-policy.json`](../../research/dataset-governance/split-policy.json).
No pilot assignment exists in Phase 1C.

## Evidence-bound correction

Phase 1D-A.1 uses the typed, hashed
`research/dataset-governance/split-field-registry.json`; a version string alone
is insufficient. Fixed and proportional targets must be met exactly by the
current algorithm, and grouped infeasibility fails explicitly. Assignment
digests bind every declared grouping/balancing value, lifecycle, stratum,
content fingerprint, unresolved state, policy/field-registry/algorithm
version, seed, and prior assignment digest.

For proportional policies, allocations except the final declared split use
floor rounding in policy order and the final split receives the exact
remainder. The resulting integer target counts are mandatory. Version `3.0.0`
does not support an implicit tolerance or undocumented allocation deviation.

Declared protected replacement intent makes the complete prior assignment
artefact mandatory. Old/new policy versions, old assignment digest, changed
record IDs, reviewer, reason, and timestamp are checked; unchanged records
remain auditable in both complete artefacts.

## Phase 1D-A.2 semantic and prior-state sealing

Split policy `3.0.0` is the canonical benchmark profile. The distinct
engineering-only simulation profile is `3.0.1`; it is not benchmark evidence.
Each accepted version/mode pair has a pinned canonical semantic digest over its
complete executable meaning: lifecycle/mode, algorithm, allocations, fixed and
proportional rules, rounding, tolerance, exact grouping/balancing profiles,
missing/unresolved/unknown handling, protected restrictions, amendment and
reassignment rules, leakage grouping, and field-registry semantics. Changing
any executable rule under the same version is invalid even if all file hashes
are regenerated.

The exact protected grouping profile includes `underlying_record_id`. Missing,
explicitly unresolved, or placeholder underlying identities block a protected
split. Equal underlying identities join one component and cannot cross a
protected boundary. Underlying identity participates in assignment
recomputation, assignment digest, persisted leakage identity, coverage, and
the required leakage dimensions.

A prior assignment, supplied report, manifest, attestation, or unkeyed digest is
not authority by itself. Protected reassignment re-reads and re-evaluates the
actual prior manifest graph. Only a recomputed `ready` decision issues the
sealed proof accepted by direct split planning. That proof binds dataset and
version, lifecycle/mode, execution mode, exact target use and IDs, registry
bytes and semantics, prior split-policy bytes and semantics, field-registry
bytes and semantics, exact assignments, prior manifest, recomputed readiness
digest, runtime provenance, and evaluation time. Another state, a non-ready
state, missing or substituted inner bytes, a copied/reconstructed proof, a
manifest cycle, or a chain deeper than eight links is invalid.

The simulation-only `3.0.2` split profile is reserved for a protected
reassignment whose executable allocation changes from the verified `3.0.1`
prior profile. Its semantic identity pins the evaluator-issued-proof rule.

Persisted leakage uses a strict typed contract and must equal full
recomputation: outcome, qualification, counts, coverage, every dimension,
parameters, findings, warnings, exclusions, algorithms, normalization,
threshold, shingle size, assignments, and registry/content/group fingerprints.
Only a complete `unqualified_pass` is ready.

For `audit-leakage`, exit code `0` means an unqualified pass, `4` means a
qualified, incomplete, or failed audit, and `2` means invalid input. Human
output names qualification, coverage, and skipped dimensions; JSON retains the
exact typed result fields.
