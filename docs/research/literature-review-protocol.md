# Literature-review protocol

Purpose: determine related work and comparison dimensions before approving any
novelty statement. This document is a search plan, not a fabricated review.

## Sources and search

Search IEEE Xplore, ACM Digital Library, Scopus, Web of Science, arXiv, SSRN,
Google Scholar, and relevant ACL Anthology venues. Record the database, complete
query, search date, result count, and export version.

Combine terms from these groups:

- finance: `financial LLM`, `financial document understanding`, invoice,
  accounting, annual report, cash flow;
- architecture: multi-agent LLM, role specialisation, task routing,
  mixture-of-experts, planner, orchestrator;
- grounding: grounded generation, citation attribution, evidence verification,
  claim verification, hallucination;
- evaluation: financial benchmark, LLM evaluation, model-as-judge, human
  evaluation, reliability, calibration; and
- efficiency: cost-quality trade-off, token efficiency, latency, routing cost.

Use database-appropriate Boolean variants and retain every exact string. Record
the searched date range rather than retroactively selecting one.

## Screening

Include peer-reviewed or clearly identified preprint/system work that evaluates
financial-document analysis, relevant agent routing/specialisation, grounded
generation/verification, LLM evaluation, or cost-quality-latency trade-offs.
Include benchmark and survey papers when they define relevant methods or
measures.

Exclude work without enough methodological detail, unrelated finance use,
opinion/marketing pages presented as evidence, duplicates, inaccessible records
that cannot be verified, and papers whose claimed domain does not cover
document-grounded analysis. Record exclusion reason at full-text screening.

Two-pass screening covers title/abstract then full text. Deduplicate by DOI,
title, authors, and preprint/published-version relationship. A second reviewer
checks ambiguous eligibility and a sample of exclusions. Preserve disagreements
and adjudication.

## Extraction and comparison matrix

Record citation, persistent identifier, venue/status, publication and accessed
dates, version, task/domain, dataset/licence, model/provider, role and routing
design, baselines, grounding representation, verification method, quality
metrics, human evaluation, operational metrics, statistical analysis,
reproducibility artefacts, limitations, and directly supported contribution
claims.

The comparison matrix must distinguish agent count from executed role count,
oracle from learned/deterministic routing, operational from budget-matched
comparison, and claimed from measured grounding.

Use a versioned citation manager export and store notes with source locations.
Corrections retain history.

## Novelty approval

Novelty remains `unverified` until searches, deduplication, screening, extraction,
and comparison are complete and independently checked. Any approved novelty
wording must identify the comparison scope, supporting literature records,
review date/version, and known counterexamples. Otherwise use “proposed
contribution” or “novelty pending literature review.”
