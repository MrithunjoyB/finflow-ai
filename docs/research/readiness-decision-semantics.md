# Readiness decision semantics

The readiness evaluator uses the following precedence:

1. `invalid`: malformed or unsupported contracts, unknown fields,
   cryptographic mismatch, inconsistent identity, impossible state, stale or
   forged recomputation, or another semantic-contract violation.
2. `incomplete`: a required artefact, prior registry, or prior protected split
   plan is absent or unreadable.
3. `not_ready`: complete valid evidence exists, but a governance condition
   fails, including prohibited use, incomplete eligibility, future evidence,
   qualified leakage, or dirty relevant code.
4. `ready`: all required evidence exists, parses from its hashed bytes, agrees
   across identities and versions, predates evaluation, permits the exact use,
   covers the exact record set, recomputes identically, and has no blocker.

Earlier categories dominate later ones. A hash mismatch is never softened to
`not_ready`, and missing evidence is never presented as a valid governance
failure. Every decision, including failure decisions, has a digest binding the
manifest, target semantics, hashes, validator, and runtime code identity.

Phase 1D-A.3 completes this as a global reducer over typed findings, not as
first-exception classification. Every present artefact is strictly parsed and
every dependency-safe semantic and cross-binding check runs before reduction.
The stable ordering key is severity, code, artefact name, then message. Invalid
present evidence outranks missing evidence and not-ready governance
conditions; missing evidence outranks ordinary not-ready conditions. Dominated
findings remain in `findings` and in blocking reasons. A loaded report is
rejected if its declared decision does not equal the reduction of its findings
or if a claimed `ready` report retains a blocker.
