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
