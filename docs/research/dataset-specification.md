# Dataset and ground-truth specification

## Primary quality strata

The benchmark contains exactly six primary strata:

1. `revenue_performance`
2. `expense_cost_control`
3. `invoice_payables`
4. `cashflow_liquidity`
5. `marketing_finance`
6. `mixed_ambiguous`

The pilot targets 10 documents per stratum (60 paired documents). The main
study size will be selected by pilot-informed power analysis within the proposed
180–300 range.

## Separate robustness suite

Robustness cases must not be mixed into primary quality estimates: empty
documents, malformed files, unsupported encodings, conflicting values, missing
totals, prompt-injection attempts, misleading embedded instructions,
intentionally irrelevant documents, unsupported file types, and oversized or
parser-stress inputs.

## Document record

Every benchmark item must include or reference:

- document ID, version, and SHA-256;
- task stratum;
- source, licence, and permitted/prohibited uses;
- data classification and synthetic/public-licensed/private-consented status;
- redaction status;
- canonical structured facts and expected calculations;
- evidence spans and expected warnings;
- acceptable answer variants where applicable;
- annotation version; and
- annotator or generation provenance.

Synthetic items must be visibly labelled. Public items require retained source
and licence records. Private documents require documented consent, handling
controls, and redaction review before admission.

## Ground truth

Facts use typed values and `Decimal` for financial quantities. Evidence spans
must identify valid page, row/column, character, table, or cell locations.
Expected calculations include inputs, formula, tolerance, unit, currency, and
period. Task labels may be multi-label and must record ambiguity or adjudication.

Annotations should be independently reviewed for material numerical facts,
expected warnings, acceptable alternatives, and task labels. Disagreement is
preserved and adjudicated rather than silently overwritten. Annotation changes
create a new version and retain provenance.

## Leakage and splits

Source-family and near-duplicate detection must precede splitting. Documents
derived from one template or source family must not leak across development and
held-out evaluation partitions. Provider-access or model-training leakage is a
threat to record, not something the protocol assumes away.

Phase 1A creates only a fictional contract fixture. It does not create benchmark
data.
