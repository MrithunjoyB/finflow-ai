# Evidence-bound dataset cards

Development cards accept a validated registry, retain unresolved information,
and make no freeze or release claim.

Frozen cards accept only a freshly constructed
[`VerifiedFreezeContext`](verified-freeze-context.md) whose decision is
`ready`. They render the context's registry snapshot and embed the exact target
use, target record IDs, target mode, manifest hash, readiness digest,
evaluation instant, code identity, coverage, and all supporting hashes.
Detached readiness reports and arbitrary current paths are rejected.

Phase 1D-A.2 additionally renders the exact execution mode and the sealed
processing-rights snapshot: local analysis, external provider processing,
annotation, derived-data publication, redistribution, source purpose, allowed
uses, prohibited uses, and the rights semantic digest. Provider-backed
permission is never inferred from ordinary analysis permission.

Rendering an already sealed context is historical snapshot rendering. It
describes the exact bytes that passed validation and does not claim that paths
on disk are still current. Fresh current verification always requires building
a new context through the readiness factory.

Release mode is disabled in Phase 1D-A.1. It is not an alias for frozen mode.
Enabling it requires a later release-governance contract covering released
status, release version, redistribution and annotation-publication rights,
public artefact restrictions, retention, and access disclosure.
