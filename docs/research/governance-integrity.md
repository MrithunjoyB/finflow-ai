# Governance integrity invariants

Phase 1D-A reproduced all twelve adversarial issue classes from the Phase 1C
tip. Several local controls already existed, but they did not reconcile the
complete state. The corrected controls are deliberately conservative.

## Origin, history, and eligibility

Lifecycle origin is immutable. Engineering origins cannot enter calibration,
pilot, or main evidence; calibration origins cannot enter pilot or main
evidence; pilot origins cannot silently become main evidence. Hardened records
carry actor/reviewer, reason, timezone-aware timestamp, policy version,
supporting artefact, and amendment metadata for every workflow transition.
Current state must match the complete history.

Phase 1D-A.1 adds a lineage artefact binding registry/version identity,
immutable origin, lifecycle and workflow history digests, reviewer, reason,
timestamp, policy version, amendment, and prior-state digests. The
machine-readable lifecycle policy is authoritative for schema-3 transitions;
hard-coded transition behavior is isolated to legacy schema compatibility.

Eligibility, acquisition, privacy, redaction, annotation, adjudication,
workflow, and split-readiness must describe one possible state. Candidate and
privacy-review states cannot be eligible or split-ready. Excluded and withdrawn
states are terminal. A frozen state requires completed annotations and cannot
be silently altered.

Group identity has three representations: a known stable identifier, explicit
unknown through `unresolved_grouping_fields`, or null/not-applicable. Protected
splits reject unresolved identities when leakage cannot be ruled out.
Phase 1D-A.2 makes underlying-record identity mandatory for every protected
record and executes field-registry missing, unresolved, and unknown-value
policies rather than treating them as prose.

## Consent evaluation

Required consent is evaluated against a recorded timezone-aware review/freeze
timestamp, never the process wall clock. Granted status, explicit non-expired
expiry, and exact target-use scope are mandatory. Pending, denied, expired, or
withdrawn status blocks eligibility. Unknown expiry is conservatively
ineligible.

Date-only expiry uses the exclusive start of the following UTC day, so
equivalent instants expressed with different offsets behave identically.

## Privacy and redaction matrix

| State | Eligible decision |
| --- | --- |
| No PII or sensitive content | Human-reviewed approval may record redaction as not required |
| Suspected PII/sensitive content | Exclude, complete redaction, or record a formal exception |
| Confirmed PII/sensitive content | Exclude, complete redaction, or record a formal exception |
| Redaction required but incomplete | Ineligible without a policy-authorised exception |
| Exception claimed | Requires ID, authority, rationale, reviewer, timestamp, policy version, and provider-processing scope |
| Provider processing requested | Requires approved privacy state, completed human review, and compatible redaction/exception scope |

Automated screening remains an incomplete aid. It is neither human approval
nor a legal determination.

## Annotation freeze completeness

Pilot/main records require exactly two completed, distinct, blind annotations
under the current policy. Material disagreement requires independent
adjudication with rationale, identity, confidence, timestamp, and complete
field coverage. Freeze requires a QC-approved gold record and agreement-report
coverage. Evidence IDs, fact IDs, source-fact derivations, calculations,
warnings, material risks, and unsupported-conclusion boundaries must resolve.
Calibration keeps reduced, versioned rules and remains calibration-only.

Annotation IDs must belong to the adjudicated record and duplicate decisions
fail. Adjudicated gold binds the adjudication ID, full adjudication digest, and
exact resolved fields. Each field resolution selects one cited independent
annotation, and the final material gold value must match that selection. The
typed agreement report is bound to the annotation bundle and compared with
metric and warning recomputation.

## Deferred security boundary

Phase 1D-B still owns real-data quarantine, access controls, retention,
deletion, redaction processing, and admission enforcement. Phase 1D-A contains
no real data, consent evidence, provider call, or legal-compliance claim.

## Execution rights and schema boundary

Processing rights are a separate strict artefact at dataset, target-use, and
record level. `local_only` requires local-analysis and annotation permission
but does not invent a provider requirement. `provider_backed` additionally
requires both the privacy decision and rights artefact to grant external
provider processing. Source purpose, allowed/prohibited research uses,
derived-data publication, and redistribution are evaluated independently and
contradictory grants are invalid.

Schema `3.0.0` contracts require lifecycle, grouping, evidence, and policy
fields explicitly. Historical schema-1/schema-2 loaders retain their bounded
compatibility behavior, but a schema-3 artefact cannot gain readiness through
a silently supplied default.
