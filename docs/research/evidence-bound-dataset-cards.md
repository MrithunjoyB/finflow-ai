# Evidence-bound dataset cards

Development cards accept a validated registry, retain unresolved information,
and make no freeze or release claim.

Frozen cards accept only a freshly constructed
[`VerifiedFreezeContext`](verified-freeze-context.md) whose decision is
`ready`. They render the context's registry snapshot and embed the exact target
use, target record IDs, target mode, manifest hash, readiness digest,
evaluation instant, code identity, coverage, and all supporting hashes.
Detached readiness reports and arbitrary current paths are rejected.

Release mode is disabled in Phase 1D-A.1. It is not an alias for frozen mode.
Enabling it requires a later release-governance contract covering released
status, release version, redistribution and annotation-publication rights,
public artefact restrictions, retention, and access disclosure.
