# Cross-artifact freeze readiness

Phase 1D-A adds a pre-acquisition gate that validates a governed dataset as one
state rather than treating locally valid JSON files as sufficient evidence.
The implementation is in `finflow_experiments/freeze_readiness.py`; it has no
provider or production-pipeline dependency.

The manifest binds explicit paths and SHA-256 hashes for the governance
registry, lifecycle/privacy/licence policies, annotation schema, assignments,
annotation bundle, adjudications, gold records, agreement report, split policy,
split assignments, leakage audit, governance amendment, preregistration
candidate, and protocol. Missing artefacts yield `incomplete`; malformed or
hash-mismatched evidence yields `invalid`; a complete graph that fails an
invariant yields `not_ready`; only a complete, consistent, fully covered graph
yields `ready`.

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
