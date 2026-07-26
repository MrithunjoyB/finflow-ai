# Limitations, privacy, and ethics

## Current boundaries

FinFlow remains an audited prototype plus an isolated research foundation. The
Phase 1A contracts are not integrated with runtime parsing, routing, agents,
verification, synthesis, APIs, or the frontend. No comparative experiments have
run, financial accuracy has not been established, and novelty is unverified.
Outputs are not financial, legal, tax, or investment advice.

## Privacy and data governance

No private financial document may enter the benchmark without documented
consent, purpose, handling controls, access restrictions, retention/deletion
rules, and redaction review. Synthetic data must be labelled; public data must
retain source and licence. Data classification, permitted/prohibited uses, and
provenance travel with every item.

Contracts intentionally exclude secrets and raw provider credentials. Logs,
failures, evidence excerpts, and artefact references must be redacted where
they could expose confidential or personal data. Prompt-injection and misleading
document instructions are untrusted test content.

The current prototype lacks authentication, encrypted storage, malware scanning,
formal retention controls, and production audit logging. Filename sanitisation,
extension restrictions, and ignored upload folders are not a production
security guarantee.

## Validity threats

Material threats include synthetic-data realism, benchmark leakage, provider
drift, model-version and pricing changes, prompt-budget differences, rater
expertise, model-as-judge bias, same-model evaluator circularity, limited task
coverage, routing-label uncertainty, annotation disagreement, selection bias,
pilot overfitting, and generalisation beyond the supported workflows.

Mitigations include versioned documents/prompts/models, hashes, paired
evaluation, blinded human review, explicit ambiguity, source-family split
controls, separate robustness reporting, actual usage/cost capture, protocol
amendments, and uncertainty reporting. These reduce risk but do not eliminate
it.

## Responsible claims

The [claim ledger](../../research/claim_ledger.json) is the wording control.
“Fully autonomous,” “guaranteed accuracy,” “quality verified,” “production
secure,” “privacy safe,” “state-of-the-art,” “award-winning,” “proven superior,”
and “zero hallucination” are prohibited without applicable evidence—and several
remain categorically inappropriate for this phase.
