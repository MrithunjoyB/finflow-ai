# Draft research protocol

The canonical machine-readable source is
[`research/protocol.json`](../../research/protocol.json), version `0.1.0`,
status `draft_pre_registration`. It is not a completed preregistration.

## Hypotheses

- **H0:** After controlling for document, model, prompt version, and token
  budget, routed execution does not improve report quality over the comparison
  baselines.
- **H1:** Routed specialists improve grounded task relevance, financial
  specificity, and actionability compared with a generic single agent.
- **H2:** Routed specialists are non-inferior to all-role execution in overall
  report quality while using fewer model calls, tokens, cost, and latency.
- **H3:** An evidence verifier followed by one controlled revision reduces
  unsupported numerical claims and contradictions compared with routed
  execution without verification.
- **H4:** Unnecessary role activation increases redundancy and operational cost
  without producing a consistent quality benefit.
- **H5:** Routing errors predict measurable downstream loss in grounded quality
  and report completeness.
- **H6:** An oracle-selected specialist establishes an upper-bound estimate of
  the quality achievable through improved routing.

Each statement is a hypothesis, not a result.

## Controlled variants

| ID | Variant | Control purpose |
| --- | --- | --- |
| `V0_DETERMINISTIC` | Typed extraction, calculations, and template report; no generative model required | Non-LLM grounding baseline |
| `V1_GENERIC` | One generic finance prompt | No-specialisation LLM baseline |
| `V2_ORACLE_SPECIALIST` | Ground-truth task label selects one specialist | Perfect single-role router upper-bound estimate |
| `V3_ROUTED` | Versioned router selects the minimal role set | Primary routed system without verification |
| `V4_ALL_SPECIALISTS` | Every eligible scientific specialist runs | Quality/cost comparison for unnecessary activation |
| `V5_ROUTED_VERIFIED` | V3, independent atomic-claim verification, exactly one revision | Verification ablation |
| `V6_RANDOM_ROUTING` | Seeded random role set | Optional negative control |

The historical nine corporate personas are not the scientific `V4` role set.

## Scientific role registry

- `financial_analyst`
- `risk_controls_analyst`
- `operations_analyst`
- `market_analyst` — eligible only for marketing-finance or
  market-performance work
- `evidence_verifier`
- `synthesis_agent`

The router/planner is a system component, not automatically an analytical role.

## Study stages

The pilot uses 10 paired documents in each of six strata: 60 documents total.
It estimates variance, route failures, metric reliability, runtime, and
practical effect sizes. Stochastic runs receive at least three replicates when
determinism cannot be enforced; seeds and provider parameters are recorded.
Deterministic runs are not duplicated unnecessarily.

The main study remains power-analysis driven after the pilot, with an expected
range of 180–300 documents. Its final size must be justified. Paired comparison
is preferred wherever possible.

## Comparison regimes

The primary operational comparison fixes provider/model family, model
parameters, prompt versions, and source documents while allowing each variant
its natural call count. Actual tokens, provider requests, recorded API cost,
currency, and latency are measured.

The secondary budget-matched comparison fixes total output-token budget where
technically possible. It is reported separately so unconstrained and
budget-matched evidence cannot be silently mixed.

## Change control

Pre-pilot changes require a protocol version increment and rationale.
Pilot-informed changes must be recorded and fixed before headline main-study
results are inspected. Material changes after the main study begins require a
labelled amendment and cannot be described as preregistered. No result claim is
allowed without a referenced result artefact.
