# FinFlow AI Corporation

## Overview

FinFlow AI Corporation is a task-routed multi-agent finance operations prototype. It accepts financial documents, detects the task type, routes work to relevant AI agents, logs execution traces, evaluates output completeness, and synthesizes a final CFO-style report.

The project is a research and engineering prototype for review and testing. It is not a production finance platform.

## Research Rebuild

The professional research study, **FinFlow: Evidence-Grounded, Cost-Aware Routing for Financial Document Analysis**, remains pre-acquisition and pre-registration. Completed research-foundation milestones are Phase 1A (the [draft protocol](research/protocol.json) and typed contracts), Phase 1B (the provider-free V0 offline harness), Phase 1C (the dataset-governance scaffold), and Phase 1D-A (cross-artifact governance hardening and freeze-readiness validation). No comparative result has been demonstrated, and academic novelty remains unverified pending literature review. Real-data quarantine and admission controls are deferred to Phase 1D-B. The audited legacy prototype remains preserved by the `prototype-v1-audited` tag and `archive/prototype-ui` branch.

## Problem

Small businesses, freelancers, student startups, and small finance teams spend hours manually reading invoices, CSV exports, expenses, and finance reports. These workflows often involve repeated document review, manual categorization, spreadsheet checking, and delayed decision-making.

## Solution

FinFlow compresses that workflow into a guided multi-agent pipeline:

Upload PDF/CSV/TXT -> FinFlow parses content -> task router detects workflow -> selected AI agents analyze -> the legacy evaluator performs prototype keyword and completeness checks -> synthesis agent generates final report.

The legacy evaluator does not establish factual correctness or evidence grounding.

The system keeps the 9-agent AI corporation concept while adding runtime routing, trace logging, demo mode, and a clearer API contract.

## Key Features

- PDF, CSV, and TXT financial document upload
- Demo mode without a provider API key
- 9-agent AI corporation architecture
- Runtime task routing
- Agent trace logging
- Prototype keyword/completeness evaluator
- Synthesis/final report agent
- React/Vite command-center frontend
- Fake sample files for safe demos
- Pytest coverage for routing, API behavior, tracing, and evaluator checks

## Architecture

```mermaid
flowchart TD
    A["User Upload"] --> B["Flask API"]
    B --> C["Safe File Handler"]
    C --> D["Document Parser"]
    D --> E["Task Router"]
    E --> F["Founder AI"]
    F --> G["Co-Founder AI"]
    G --> H["CEO AI"]
    H --> I["Selected Department Agents"]
    I --> J["Evaluator"]
    J --> K["Synthesis Agent"]
    K --> L["Final Report + Trace Logs"]
```

## AI Agent Architecture

Leadership agents:

- Founder AI
- Co-Founder AI
- CEO AI

Department agents:

- CFO AI
- CMO AI
- CTO AI
- COO AI
- Creative Director AI
- HR Manager AI

Worker and legacy agents:

- Analyst
- Reporter
- Advisor

The leadership agents always run first in routed mode so the system keeps the strategic company hierarchy. Department agents are selected by task type unless `full_analysis=true` is used.

## Runtime Task Routing

| Task Type | Trigger Keywords | Selected Agents | Purpose |
| --- | --- | --- | --- |
| `invoice_analysis` | invoice, payment, due, vendor, bill | Founder, Co-Founder, CEO, CFO, COO | Review invoices, vendor bills, due dates, totals, and payment status. |
| `revenue_analysis` | revenue, income, sales, client payment | Founder, Co-Founder, CEO, CFO | Analyze revenue, income, sales, and client payment signals. |
| `expense_review` | expense, cost, spend, subscription | Founder, Co-Founder, CEO, CFO, COO | Review vendor spend, subscriptions, recurring costs, and cost-control opportunities. |
| `risk_assessment` | risk, anomaly, fraud, late, overdue | Founder, Co-Founder, CEO, CFO, COO | Identify finance and operations risks. |
| `market_summary` | marketing, ad, campaign, seo, social | Founder, Co-Founder, CEO, CMO | Summarize marketing and growth signals. |
| `technical_audit` | server, api, security, backend, frontend | Founder, Co-Founder, CEO, CTO, COO | Review technical and security-related signals. |
| `operations_review` | workflow, process, operations, productivity | Founder, Co-Founder, CEO, COO | Review process, productivity, and operational bottlenecks. |
| `content_generation` | design, brand, content, creative | Founder, Co-Founder, CEO, Creative, CMO | Review or generate brand/content direction. |
| `general_finance_review` | fallback route | Founder, Co-Founder, CEO, CFO, COO | General finance review when no specialized route matches. |

## Demo Mode

`DEMO_MODE=true` runs without a provider API key.

The code contains adapters for Groq, OpenAI, Anthropic, Gemini, OpenRouter, and Ollama. Adapter presence is not the same as an installed dependency, configured provider, tested integration, or production validation. The checked-in requirements install Groq and the shared HTTP client used by OpenRouter/Ollama; OpenAI, Anthropic, and Gemini need their optional SDKs. Automated tests cover configuration and provider-selection behaviour without making provider calls; they do not establish that every live integration is production-ready.

One possible live configuration is:

```text
DEMO_MODE=false
GROQ_API_KEY=your_real_groq_api_key
```

## Setup Instructions

Backend:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
python3 server.py
```

Open the health endpoint:

```text
http://127.0.0.1:5050/api/health
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the React frontend:

```text
http://localhost:5173
```

The backend must be running on port `5050` because the frontend API layer points to `http://127.0.0.1:5050`.

The previous vanilla HTML experience is preserved at `legacy/index.html`.

## Frontend Stack

- Vite
- React
- TypeScript
- Tailwind CSS
- Framer Motion
- Lucide React

The frontend is located in `frontend/` and is designed as an AI finance mission-control surface. It keeps the same backend API contract while improving the visual hierarchy, upload experience, routing display, final report readability, evaluator view, and trace timeline.

## API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Current health endpoint |
| GET | `/health` | Backward-compatible health endpoint |
| POST | `/api/analyze` | Current analysis endpoint |
| POST | `/analyze` | Backward-compatible analysis endpoint |

Example:

```bash
curl -X POST http://127.0.0.1:5050/api/analyze \
  -F "file=@samples/sample_invoice.txt" \
  -F "full_analysis=false"
```

Use `full_analysis=true` for the complete 9-agent demo. Use `full_analysis=false` for routed execution.

## API Response Example

```json
{
  "success": true,
  "run_id": "example-run-id",
  "routing": {
    "task_type": "invoice_analysis",
    "priority": "high",
    "selected_agents": ["founder", "cofounder", "ceo", "cfo", "coo"],
    "reason": "Detected invoice/payment/amount keywords",
    "confidence": 0.82
  },
  "agents": {
    "founder": "...",
    "cofounder": "...",
    "ceo": "...",
    "cfo": "...",
    "coo": "..."
  },
  "trace": [
    {
      "agent_name": "Founder AI",
      "role": "Strategic vision and master oversight",
      "status": "completed",
      "started_at": "2026-07-04T00:00:00+00:00",
      "ended_at": "2026-07-04T00:00:01+00:00",
      "duration_ms": 1000,
      "output_preview": "...",
      "error": null
    }
  ],
  "evaluation": {
    "score": 100,
    "passed": true,
    "missing_sections": [],
    "recommendations": []
  },
  "final_report": "..."
}
```

Selected agent outputs are also returned as backward-compatible top-level keys. Routed execution returns only the selected/required outputs; `full_analysis=true` selects all nine corporation roles.

## Sample Files

- `samples/sample_transactions.csv`
- `samples/sample_invoice.txt`
- `samples/sample_expenses.csv`

These files use fake data only and are safe for demos.

## Testing

```bash
python3 -m pytest
```

Tests cover task routing, demo-mode API behavior, trace logging, the prototype evaluator output, backward-compatible endpoints, the offline research harness, and governance controls.

Frontend build check:

```bash
cd frontend
npm run build
```

## Security Notes

- `.env` is gitignored.
- `data/` and `outputs/` are gitignored.
- Do not upload real financial documents in a public demo.
- Demo mode avoids exposing API keys.
- File uploads are restricted to PDF, CSV, and TXT.
- This is not production financial advice.

## Current Limitations

- No database yet
- No user authentication yet
- No encrypted file storage yet
- Routing is rule-based
- Demo mode uses mock AI outputs
- The legacy evaluator is a keyword/completeness heuristic; it does not verify factual correctness or evidence grounding
- Financial outputs are informational, not financial, tax, legal, or investment advice

## Roadmap

- Real-time trace UI
- Stronger evaluator
- Financial metric calculator
- Anomaly detection
- Cash-flow forecasting
- PDF report export
- RAG knowledge base
- QuickBooks/Xero integrations
- Secure user accounts
- Deployment

## Portfolio Summary

FinFlow AI Corporation is a prototype for studying task routing, multi-agent orchestration, traceable execution, heuristic completeness checks, synthesis reporting, and provider-free demo operation. A full root README rewrite is recommended after Phase 1D-B, when real-data security and admission boundaries have been implemented and verified.
