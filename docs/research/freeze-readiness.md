# Cross-artifact freeze readiness

Phase 1D-A adds a pre-acquisition gate that validates a governed dataset as one
state rather than treating locally valid JSON files as sufficient evidence.
The implementation is in `finflow_experiments/freeze_readiness.py`; it has no
provider or production-pipeline dependency.

The manifest binds explicit paths and SHA-256 hashes for the governance
registry, lifecycle/privacy/licence policies, annotation schema, assignments,
annotation bundle, adjudications, gold records, agreement report, split policy,
split field registry, split assignments, leakage audit, governance amendment,
machine-readable processing rights, preregistration candidate, and protocol.
Optional protected-reassignment evidence binds the prior assignments, exact
prior manifest, prior ready report, and typed prior-state attestation.

`FreezeReadinessReport` records the target identity and lifecycle, evaluation
timestamp, evaluated hashes, passed and failed checks, warnings, blocking
reasons, coverage, validator version, current commit when available, and a
deterministic digest. The validator does not mutate inputs. Equivalent inputs
at the same recorded timestamp produce the same readiness identity.

The CLI uses an explicit manifest to avoid a decorative argument list:

```bash
python -m finflow_experiments.cli freeze-readiness \
  --manifest path/to/freeze-readiness-manifest.json \
  --output path/to/untracked-readiness-report.json \
  --json
```

Invalid, incomplete, qualified, or not-ready states return non-zero. The
synthetic successful fixture is an engineering simulation only; it is
explicitly prohibited from becoming pilot or main-study evidence.

## Phase 1D-A.1 correction

Manifest schema `2.0.0` additionally binds exact target use, target mode,
sorted record IDs, requested card mode, lifecycle lineage, the real split-field
registry, and clean code provenance. Code identity is the latest commit
affecting the load-bearing research modules, paired with a clean relevant
worktree and exact source-tree digest. Persisted leakage is strictly typed and
compared field-for-field with complete recomputation.

Governance schema `3.0.0` represents intended, prohibited, and consent-scoped
uses as canonical machine identifiers. Readiness requires an exact intended-use
match and rejects an exact prohibited-use match, avoiding descriptive-text
aliases in the executable permission decision.

Frozen cards now consume a
[`VerifiedFreezeContext`](verified-freeze-context.md), not a detached report or
paths. Development cards remain conservative; release mode is disabled pending
release-specific governance. Decision precedence is defined in
[readiness decision semantics](readiness-decision-semantics.md).

## Phase 1D-A.2 sealed evidence graph

Manifest and report schema `3.0.0` add the execution mode, typed deterministic
findings, runtime source-file manifest, processing-rights artefact, pinned
protocol and split-policy semantic identities, and authenticated prior-state
references. Schema-3 loaders reject missing required fields; compatibility
defaults remain confined to explicitly loaded schema-1/schema-2 history.

Loading, strict parsing, independently safe cross-checks, and final decision
reduction are separate. The evaluator inspects every safely readable present
artefact, preserves lower-severity findings, sorts them deterministically, and
reduces them as `invalid > incomplete > not_ready > ready`. Malformed evidence
therefore cannot be hidden by a prohibited target use, and a missing artefact
cannot be presented as an ordinary not-ready condition.

The evidence graph also enforces causal dependencies. Assignment precedes its
annotation; cited annotations precede adjudication; required annotations and
adjudication precede gold/QC finalisation; bundle inputs precede agreement;
amendment, registry, rights, lineage and record review inputs precede split
generation; split generation precedes leakage; and every required artefact
must be no later than the recorded evaluation instant.

Timestamp comparison uses timezone-aware instants. Equality is accepted on
edges expressed as “input no later than output”; a one-microsecond reversal is
invalid; equivalent instants in different UTC offsets compare equal. Naive
timestamps are invalid. Consent dates retain their existing exclusive
start-of-next-UTC-day expiry rule. Independent artefacts receive no invented
ordering edge.

The runtime code identity is derived deterministically from the load-bearing
entry trees and every repository-local Python import reachable from them.
Paths and byte digests are both bound. Cycles are deduplicated, external
packages are excluded, and symlink or repository-escape ambiguity invalidates
provenance.
