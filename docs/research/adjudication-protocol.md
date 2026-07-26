# Adjudication protocol

Phase 1D-A makes material-disagreement detection part of freeze validation.
Every material field must be covered by an independent adjudication record, and
the final gold record requires rationale, identity, confidence, timestamp,
quality control, and resolvable references. See
[Governance integrity invariants](governance-integrity.md).

Independent annotations are retained; one annotator's values do not silently
overwrite another's. Material disagreement includes task or document labels,
fact presence or value, units or currency, expected warnings, material risks,
and evidence references.

1. Complete two blind, independent assignments.
2. Calculate field-appropriate agreement and enumerate material disagreements.
3. Move the record to `disagreement_review` when material fields disagree.
4. Assign a pseudonymous adjudicator who is not either annotator.
5. Review the source evidence and both preserved annotations.
6. Record disputed fields, both annotation IDs, resolution, rationale,
   confidence, escalation state, adjudicator, and timestamp.
7. Escalate unresolved domain ambiguity; do not force consensus.
8. Create the final gold annotation only after resolution and quality control.

An adjudicated gold record is invalid without an adjudicator and rationale.
Early calibration may expose ambiguities without finalising gold, but pilot and
main records cannot be frozen without the required independent review.

Agreement uses exact categorical agreement, Cohen's kappa where defined, set
precision/recall/F1 for evidence and warnings, tolerance-aware numeric
agreement, absolute and relative differences, disagreement counts, and
field-level missingness. One statistic is never forced onto incompatible field
types, and undefined cases remain null with warnings.

Phase 1D-A.1 additionally requires same-record annotation identities, a stable
adjudication ID and schema version, exact disputed/resolved fields, and no
duplicate decision. Adjudicated gold records embed the adjudication ID, digest,
and resolved fields. Each resolved field selects one cited independent
annotation as its machine-readable value source; final material labels, facts,
evidence, calculations, warnings, risks, and boundaries must match that
selection. The persisted agreement report is typed, timestamped,
bundle-digest-bound, record-set exact, and compared with metric and warning
recomputation.
