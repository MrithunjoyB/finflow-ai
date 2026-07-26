# Failure taxonomy

Error codes are stable identifiers; messages must not contain credentials,
unredacted document content, or personal financial data. A run can succeed only
without fatal failures. Failed runs require a fatal failure; partial success
preserves explicit failures.

| Stage | Representative codes | Typical severity | Recoverability and run-state effect | Redact user wording? | Retry |
| --- | --- | --- | --- | --- | --- |
| Ingestion | `INGEST_EMPTY`, `INGEST_UNSUPPORTED_TYPE`, `INGEST_SIZE_LIMIT` | error | Reject before analysis; failed | Yes for path/content detail | No, unless user supplies a valid file |
| Validation | `VALID_SCHEMA`, `VALID_HASH_MISMATCH`, `VALID_CLASSIFICATION` | error/critical | Block invalid contract or dataset item; failed | Yes | No until input is corrected |
| Parsing | `PARSE_MALFORMED`, `PARSE_ENCODING`, `PARSE_TIMEOUT` | warning/error | Partial if safe evidence remains; otherwise failed | Yes | Once for transient timeout, not malformed input |
| Fact extraction | `FACT_TYPE`, `FACT_DECIMAL`, `FACT_MISSING_REQUIRED` | warning/error | Partial if omissions are explicit; fatal if required ground truth cannot be formed | Yes | Only with a recorded alternative method |
| Evidence mapping | `EVID_LOCATOR`, `EVID_HASH`, `EVID_ORPHAN` | error | Unsupported claims cannot pass; partial or failed | Yes | No without corrected evidence |
| Routing | `ROUTE_NO_LABEL`, `ROUTE_INVALID_ROLE`, `ROUTE_LOW_CONFIDENCE` | warning/error | Use only a declared fallback/abstention; partial when route is unresolved | No, except document excerpts | At most one policy-defined retry |
| Provider request | `PROVIDER_AUTH`, `PROVIDER_RATE_LIMIT`, `PROVIDER_TIMEOUT`, `PROVIDER_RESPONSE` | warning/error | Partial when another recorded execution succeeds; otherwise failed | Always | Only transient rate-limit/timeout failures under capped policy |
| Role execution | `ROLE_PROMPT`, `ROLE_SCHEMA`, `ROLE_RUNTIME` | warning/error | Preserve failed role; partial or failed depending on required role | Yes | Capped and recorded |
| Verification | `VERIFY_NO_EVIDENCE`, `VERIFY_CONFLICT`, `VERIFY_SCHEMA` | warning/error | Claim stays unsupported/unverifiable; V5 partial if verification cannot complete | Yes | One controlled retry only for transient failure |
| Synthesis | `SYNTH_SCHEMA`, `SYNTH_MISSING_CLAIM`, `SYNTH_RUNTIME` | error | Facts/claims may remain, but report run is partial or failed | Yes | One capped retry when transient |
| Metric computation | `METRIC_DENOMINATOR`, `METRIC_MISSING_INPUT`, `METRIC_VERSION` | warning/error | Metric omitted with warning; analysis cannot silently impute | No | No until inputs/version are corrected |
| Persistence | `PERSIST_WRITE`, `PERSIST_HASH`, `PERSIST_CONFLICT` | error/critical | Run cannot be reproducible; failed or partial by artefact criticality | Always | Transient write retry under idempotent key |
| API serialisation | `API_SCHEMA`, `API_DECIMAL`, `API_DATETIME` | error | Response/run failed; never coerce silently | Always | No until contract is corrected |
| Frontend presentation | `UI_UNKNOWN_STATUS`, `UI_MISSING_SECTION`, `UI_RENDER` | warning/error | Backend artefact remains; presentation may be partial | Yes | Client retry allowed after safe response validation |

Unexpected exceptions map to a stage-specific `*_UNEXPECTED` code with redacted
text and retained internal correlation metadata. Retries must record attempt
count, timing, and provider usage; they may not conceal a partial failure.
