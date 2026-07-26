# Phase 1B engineering fixture policy

`tests/fixtures/research/phase1b/manifest.json` contains exactly six valid
records, one for each primary protocol stratum. The manifest classification is
`fixture`; every record is `synthetic`, fictional, project-generated, and
licensed only for engineering validation and tests.

The documents mix CSV, UTF-8 TXT, and a deterministic text-layer PDF. Their
small values exercise evidence mapping, `Decimal` parsing, totals,
reconciliation, due dates, cash movement, and return on ad spend. Annotation
fields are references only: V0 never loads canonical or expected annotations
while producing facts, claims, or metrics, preventing ground-truth leakage.

`tests/fixtures/research/phase1b/robustness/` is separate from the six valid
quality-stratum records. It covers empty and invalid-encoding text, malformed
CSV, unsupported type, missing values, conflicting totals, prompt injection,
and a PDF without extractable text. Tests construct hash-mismatch, traversal,
media-mismatch, missing-file, and zero-denominator cases without adding them to
the valid manifest.

`generate_binary_fixtures.py` deterministically regenerates the text-layer PDF,
no-text PDF, invalid UTF-8 file, and empty file using only the standard library.
These fixtures are not the 60-document pilot, are never benchmark results, and
must not be used for production financial decisions.
