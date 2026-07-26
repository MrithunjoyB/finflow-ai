# Dataset governance

Phase 1D-A supersedes the Phase 1C freeze assumptions with the
[cross-artifact readiness gate](freeze-readiness.md) and reconciled
[governance integrity invariants](governance-integrity.md). A locally valid
registry is not sufficient for freeze or release.

Phase 1C adds a governed candidate registry; it does not assemble the pilot.
Every candidate records provenance, licence/permission, consent, privacy,
retention, eligibility, lifecycle, annotation state, related-group identifiers,
and split eligibility before it can enter a dataset.

## Four data classes

`engineering_fixture` exists only for parsers, contracts, extraction, CLI, and
failure tests. The six Phase 1B records and Phase 1C engineering examples are in
this class and cannot be promoted by relabelling.

`annotation_calibration` trains annotators and exercises instructions,
adjudication, effort estimation, and ambiguity handling. It never enters final
comparative evaluation.

`pilot_benchmark` is the future separately frozen 60-record paired pilot: 10
records in each of six strata. It estimates variance, routing reliability,
metric behavior, cost, runtime, and main-study power. It must be frozen before
V1–V5 execution and cannot be tuned after result inspection.

`main_benchmark` is the future powered confirmatory dataset, with a development
portion and protected evaluation boundary. Its final size and split proportions
remain unresolved pending the pilot power analysis.

## Lifecycle

The machine-readable state machine is:

`candidate → privacy_reviewed → eligible → assigned → independently_annotated`
then either `quality_checked`, or `disagreement_review → adjudicated →
quality_checked`, and finally `frozen`. `excluded` and `withdrawn` are explicit
terminal alternatives. Invalid or skipped transitions fail validation.

The canonical policy is
[`research/dataset-governance/lifecycle-policy.json`](../../research/dataset-governance/lifecycle-policy.json).
No class transition converts an engineering or calibration record into research
evidence.

## Phase boundary

No real document is downloaded, scraped, copied, or committed in Phase 1C. No
60-document collection is generated. The small fixtures prove only that the
governance process is executable; they are not a benchmark and yield no
research result.

## Offline CLI

All commands support `--json`, make no provider call, and require explicit paths:

```text
python -m finflow_experiments.cli validate-governance --registry <path>
python -m finflow_experiments.cli validate-annotations --annotations <path>
python -m finflow_experiments.cli agreement-report --annotations <path>
python -m finflow_experiments.cli plan-split --registry <path> --policy <path> --output <path>
python -m finflow_experiments.cli audit-leakage --registry <path> --assignments <path>
python -m finflow_experiments.cli render-dataset-card --registry <path> --output <path>
python -m finflow_experiments.cli preregistration-check --snapshot <path>
```

Validation commands do not mutate inputs. Commands that write require an
explicit output whose parent already exists; there is no tracked-tree default.
