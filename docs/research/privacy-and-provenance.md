# Privacy, consent, licence, and provenance

Consent is evaluated at a recorded timezone-aware timestamp with explicit
expiry and target-use scope. Unknown expiry is ineligible. The enforceable PII,
redaction, exclusion, exception, and provider-processing matrix is defined in
[Governance integrity invariants](governance-integrity.md). Automated screening
remains an incomplete aid, not human or legal approval.

Every source records title, organisation, stable reference where applicable,
acquisition date, version, ownership status, fingerprint, provenance notes,
source-family ID, reviewer, and timestamp. Non-synthetic candidates also
require a licence or permission identifier and reference.

Permission is not a single flag. The registry separates permission to analyse,
permission to redistribute the source, and permission to publish derived
annotations, plus derivative-work status and citation requirements. A source
can therefore be locally analysable while redistribution remains prohibited.

Private or restricted candidates cannot be eligible without required consent
in granted status, a safe evidence reference, permitted research uses, and
human privacy approval. Consent documents themselves are not committed.
Provider processing is a separate explicit boolean and is never inferred.

Phase 1D-A.2 adds a strict per-freeze processing-rights artefact. It binds the
dataset/version, exact target use, execution mode, record coverage, local
analysis, external provider processing, annotation, derived-data publication,
redistribution, source purpose, allowed research uses, prohibited uses, and a
canonical semantic digest. `local_only` does not require provider permission;
`provider_backed` requires compatible grants in both privacy and rights
evidence. The current synthetic simulation is explicitly `local_only`.

Privacy review covers direct and contact identifiers; account, customer,
employee, and vendor identifiers; bank/payment details; sensitive business
values; private contracts; PDF metadata and document properties; and
spreadsheet comments or hidden fields where detectable. Redaction-required
records remain ineligible until redaction is complete. Retention policy and any
deletion deadline are recorded per candidate.

Automated pattern checks are incomplete screening aids, not legal
determinations. Every non-synthetic candidate requires human review. Phase 1C
contains no real financial or private document.

See
[`privacy-policy.json`](../../research/dataset-governance/privacy-policy.json)
and
[`licence-policy.json`](../../research/dataset-governance/licence-policy.json).
