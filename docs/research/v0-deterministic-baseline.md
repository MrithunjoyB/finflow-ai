# V0 deterministic baseline

`V0_DETERMINISTIC` is an offline extraction-and-template baseline. It invokes
no LLM, provider, prompt, router, persona, role execution, evaluator, or
generated synthesis.

## Evidence and facts

Evidence IDs are SHA-256-derived from document identity, exact excerpt, and
source locator. TXT evidence records line and character ranges. CSV evidence
records source row, column, and cell. PDF evidence records page and extracted
text character ranges. Every span retains its exact excerpt, extraction method,
confidence, source reference, and warnings.

The extractor recognizes only explicit fixture patterns for revenue, expense,
invoice amount and lines, due date, inflow, outflow, balances, campaign spend,
and attributed revenue. Financial numbers use `Decimal`; raw strings are
preserved. Currency and period are retained only when the source states them.
The code does not infer missing values as zero, infer currency from locale,
convert currencies, or fabricate totals.

Deterministic calculations currently cover component revenue and expense sums,
invoice reconciliation, net cash movement, closing-balance reconciliation, and
return on ad spend. Derived facts cite source fact IDs, evidence IDs, and a
formula. Missing inputs, conflicting currencies/periods/totals, and division by
zero produce explicit warnings.

## Claims and report

The Phase 1A `AtomicClaim` contract now permits `producing_role=null` so a V0
claim does not falsely imply that an agent role ran. Report claims explicitly
identify one of:

- `directly_extracted`;
- `deterministically_derived`;
- `limitation_warning`.

Direct and derived factual claims cite both evidence and source facts; derived
facts retain formulas. V0 does not mark its own claims verified. The structured
report contains document identity, task metadata, facts, calculations, claims,
evidence references, warnings, unavailable analyses, and run status. It gives
no executive recommendation, exchange-rate conversion, unsupported trend, or
uncited financial assertion. Unknown analysis remains stated as unavailable.

Phase 1B metrics are mechanical counts and validity indicators only. They are
not human-rubric, model-as-judge, latency, cost, or comparative results.
