# Verified freeze context

`VerifiedFreezeContext` is the only accepted input for a frozen dataset card.
It is constructed from manifest schema `3.0.0` by
`finflow_experiments.freeze_readiness.build_verified_freeze_context`.

Construction reads the manifest once and each referenced artefact once as
immutable bytes. The validator hashes those bytes, parses those same bytes
through strict contracts, performs all cross-artefact checks, and retains the
bytes, hashes, typed objects, target semantics, evaluation instant, policy
references, clean code identity, and final `FreezeReadinessReport`. No
post-verification path reread participates in card rendering.

Phase 1D-A.2 treats the context as a sealed capability rather than a
structurally similar object. Ordinary dataclass construction is disabled, the
exact runtime type is required, and the official factory records an
out-of-object attestation over the complete immutable snapshot. Frozen-card
rendering recomputes that attestation and rechecks the captured manifest,
artefact bytes and hashes, parsed registry identity, exact target semantics,
policy references, and readiness-report digest. A `SimpleNamespace`, subclass,
copied field dictionary, detached report, or directly allocated object is not a
verified context.

The context binds:

- dataset ID/version, lifecycle, mode, exact sorted record IDs, and exact use;
- protocol `0.1.0`, its pinned semantic digest, and the policy/schema `3.0.0`
  references;
- the manifest hash and every supporting artefact hash;
- the exact execution mode and machine-readable processing-rights semantics;
- lifecycle lineage, annotation/adjudication/gold/agreement evidence;
- current and prior split evidence where replacement is declared;
- complete recomputed leakage output; and
- latest Git commit affecting the load-bearing research modules and all
  transitively imported repository-local helpers, relevant-worktree state,
  exact path-and-byte source manifest digest, and validator version.

The runtime closure includes static imports plus literal local dynamic imports
through `importlib.import_module` (including statically resolved aliases) and
`__import__`. Constructed or otherwise unresolved dynamic module names fail
closed. Discovery is AST-only: it does not execute imports, and it does not
claim support for arbitrary runtime-generated names.

The code commit is deliberately the latest commit touching `finflow_core/` or
`finflow_experiments/`, rather than repository `HEAD`: a manifest cannot embed
the SHA of the commit that contains that same manifest. Clean-tree validation
and the source-tree digest still require the executed module bytes to match the
recorded code state.

A file changed after context creation does not alter the immutable snapshot.
Constructing a new context detects the changed bytes. This property prevents a
hash-then-reread or report-then-reread time-of-check/time-of-use gap.

There are two deliberately different operations:

1. **Current verification** constructs a new context by reading and validating
   the current manifest and artefact bytes.
2. **Historical snapshot rendering** renders a context that was already
   verified and sealed. It describes those captured bytes and does not claim
   that external paths still contain the same content.

Nested mappings become read-only mappings, sequences become tuples, sets
become frozensets, and nested typed dataclasses are recursively cloned with
immutable members. This includes protocol structures, policy structures,
coverage, findings, target records, and all supporting parsed artefacts.
