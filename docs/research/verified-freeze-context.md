# Verified freeze context

`VerifiedFreezeContext` is the only accepted input for a frozen dataset card.
It is constructed from manifest schema `2.0.0` by
`finflow_experiments.freeze_readiness.build_verified_freeze_context`.

Construction reads the manifest once and each referenced artefact once as
immutable bytes. The validator hashes those bytes, parses those same bytes
through strict contracts, performs all cross-artefact checks, and retains the
bytes, hashes, typed objects, target semantics, evaluation instant, policy
references, clean code identity, and final `FreezeReadinessReport`. No
post-verification path reread participates in card rendering.

The context binds:

- dataset ID/version, lifecycle, mode, exact sorted record IDs, and exact use;
- protocol `0.1.0` and the policy/schema `3.0.0` references;
- the manifest hash and every supporting artefact hash;
- lifecycle lineage, annotation/adjudication/gold/agreement evidence;
- current and prior split evidence where replacement is declared;
- complete recomputed leakage output; and
- latest Git commit affecting the load-bearing research modules,
  relevant-worktree state, exact source-tree digest, and validator version.

The code commit is deliberately the latest commit touching `finflow_core/` or
`finflow_experiments/`, rather than repository `HEAD`: a manifest cannot embed
the SHA of the commit that contains that same manifest. Clean-tree validation
and the source-tree digest still require the executed module bytes to match the
recorded code state.

A file changed after context creation does not alter the immutable snapshot.
Constructing a new context detects the changed bytes. This property prevents a
hash-then-reread or report-then-reread time-of-check/time-of-use gap.
