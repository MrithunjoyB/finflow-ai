# Metrics and analysis

Metric definitions, tolerances, aggregation levels, missing-value treatment, and
calculation versions must be fixed before headline main-study results.

## Metric families

**Objective:** numeric extraction accuracy with task-specific tolerance,
calculation accuracy, citation precision/recall, evidence-span validity, routing
macro-F1, routing exact match, unnecessary-role activation, schema validity,
completion, partial failure, unsupported claims, and contradictions.

**Human/rubric:** task relevance, financial specificity, completeness,
actionability, risk coverage, clarity, redundancy, and reviewability.

**Operational:** input/output/total tokens, provider request count, actual
recorded API cost and billing currency, median and p95 latency, retries,
timeouts, and partial failures. Unknown provider cost remains null, never an
invented zero.

**Consistency:** claim-level replicate agreement, numeric variance, route
stability, required-section presence, and run-to-run verification agreement.

**Human evaluation:** blinded quality, factual/financial correctness
adjudication, material-risk identification, reviewer confidence, review time,
and inter-rater agreement.

Model-as-judge measures are secondary and must be calibrated against blinded
human ratings. A model's self-evaluation is not ground truth.

## Pilot analysis

- paired descriptive differences;
- paired bootstrap confidence intervals;
- effect sizes;
- routing confusion matrices;
- failure-rate summaries;
- metric-distribution inspection; and
- inter-rater agreement where human ratings exist.

The pilot is used to estimate variance, feasibility, reliability, runtime, route
failure, and practical effects—not to select a flattering main-study result.

## Main-study analysis

Primary outcomes will be preregistered. The plan uses paired bootstrap
confidence intervals, suitable paired permutation or non-parametric tests,
effect sizes, multiple-comparison correction, and routed-versus-all-role
non-inferiority analysis. A non-inferiority margin must be justified and fixed
before analysis. Mixed-effects modelling is allowed only if the final repeated
measure structure warrants it.

Results must report uncertainty and denominators, keep primary operational and
secondary budget-matched regimes separate, and distinguish confirmatory from
exploratory analysis. Sophisticated models are not introduced for appearance.
