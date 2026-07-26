# Annotation handbook

For pilot/main freeze completeness and full cross-reference rules, see
[Governance integrity invariants](governance-integrity.md). Calibration outputs
remain explicitly calibration-only and cannot enter evaluation splits.

Schema `2.0.0` records task stratum, document type, facts, evidence,
calculations, warnings, risks, ambiguity, unsupported-conclusion boundaries,
acceptable variations, confidence, and reviewer notes.

## Source grounding

- A canonical fact requires one or more evidence references traceable to the
  governed source.
- Evidence uses a stable document reference plus a page, row/column, character,
  table, cell, or equivalent locator and a minimal excerpt.
- Ground truth requires deterministic or human source verification. A
  model-generated answer alone is prohibited.
- Financial numeric values use base-10 `Decimal` strings. Unknown values remain
  unknown.
- Currency must be explicit in the source or resolved by documented human
  review; locale alone is not evidence.
- Calculated facts record a formula and source fact IDs.

## Roles and independence

Annotators use pseudonymous IDs; unnecessary personal details are not retained.
Assignments record schema version, blind status, timestamps, state, and
quality-control flags.

Calibration may single-annotate document type, initial ambiguity, and reviewer
notes while instructions are being refined. Frozen pilot and main records
require two blind independent annotations for task labels, facts, evidence,
calculations, warnings, material risks, acceptable boundaries, and unsupported
conclusions. Final gold creation requires completed assignments, quality
control, and the recorded schema version.

The complete machine-readable schema is
[`research/dataset-governance/annotation-schema.json`](../../research/dataset-governance/annotation-schema.json).
Metrics computed from the synthetic calibration fixture validate tooling only
and must not be reported as study agreement.
