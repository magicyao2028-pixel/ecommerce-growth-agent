# System Architecture

## Design goals

- zero paid runtime dependency for the public MVP;
- explainable calculations and findings;
- separation between analysis and presentation;
- human approval for external actions;
- clear path from prototype to a controlled service.

## Logical architecture

```mermaid
flowchart TB
    subgraph Presentation
      W[Static web prototype]
      C[Command-line interface]
    end
    subgraph Application
      A[GrowthAgent orchestrator]
      T1[Input validation tool]
      T2[Metrics tool]
      T3[SKU aggregation tool]
      T4[Diagnosis tool]
      T5[Recommendation tool]
      CFG[Validated business guardrails]
      H[Bounded history store]
      E[Evidence-constrained explanation adapter]
      S[Strict service ingress]
    end
    subgraph Data
      CSV[CSV input]
      JSON[Structured JSON report]
      HIST[Safe summary history JSON]
    end
    CSV --> W
    CSV --> C
    CFG --> W
    CFG --> C
    C --> A
    S --> A
    A --> T1 --> T2 --> T3 --> T4 --> T5
    A --> JSON
    JSON --> E
    JSON --> H --> HIST
```

The browser prototype mirrors the Python domain logic for a zero-setup demonstration. The Python package is the reference implementation for validation and testing.

## Component responsibilities

| Component | Responsibility |
| --- | --- |
| `domain.py` | Parse and validate input rows. |
| `config.py` | Validate, load and serialize business review guardrails. |
| `tools.py` | Perform calculations, diagnosis and recommendation construction. |
| `agent.py` | Select tools in a controlled sequence and preserve a trace. |
| `cli.py` | Provide a local execution interface and JSON export. |
| `history.py` | Fingerprint source data and persist only bounded, data-minimized summary records. |
| `explanation.py` | Build a row-free adapter context, validate citations/numbers/actions and provide deterministic fallback. |
| `request_limits.py` | Reject unknown/non-string fields and enforce row/canonical-JSON limits before service analysis; validate the non-writing limit receipt. |
| `service_contract.py` | Apply the service boundary and return the report, retry receipt, request-limit receipt and governance declarations. |
| `service.py` | Expose the optional FastAPI adapter without adding it to the default runtime. |
| `site/` | Demonstrate the product experience without a server. |

## Current service-ingress boundary

The offline service accepts only the documented request and sales-row fields. Every object key must be a string, `include_explanation` must be boolean when present, requests may contain at most 500 rows, and the canonical UTF-8 compact JSON representation may contain at most 262,144 bytes. These checks finish before `GrowthAgent.run` starts. An accepted response includes observed counts and policy limits in `request_limit_receipt`.

This is an application-level parsed-payload control. It does not cap the raw HTTP body or concurrent connections, authenticate a caller, isolate tenants, rate-limit traffic or prove a deployed gateway is safe.

## Future service architecture

```mermaid
flowchart LR
    U[Browser] --> API[FastAPI service]
    API --> Q[Job queue]
    Q --> A[Agent worker]
    A --> DB[(PostgreSQL)]
    A --> OBJ[(Object storage)]
    A --> LLM[Optional LLM adapter]
    API --> OBS[Logs, metrics and traces]
    A --> OBS
```

### Production decisions still required

- tenant and role model;
- deployment location and data residency;
- encrypted object storage;
- retention and deletion policy;
- idempotency for repeated uploads;
- queue, retry and timeout policy;
- model provider, budget and fallback;
- audit logging and incident response.

## Optional explanation adapter boundary

An optional adapter may:

- rewrite structured findings into plain language;
- answer questions using only the calculated report;
- summarize approved actions.

An adapter must not:

- calculate financial metrics when deterministic code is available;
- invent missing data;
- execute campaign, pricing or procurement actions without approval;
- receive secrets or personal information in prompts.

The v0.6 implementation gives an adapter only portfolio summary values plus normalized findings and deterministic recommendations. It validates finding and recommendation references, blocks new numeric claims that are absent from cited evidence, blocks automatic-action language, and falls back on an offline deterministic adapter after malformed output or an exception. This is a safety boundary, not proof that arbitrary model output is fully factual.

## Current local persistence boundary

The local history store retains summary KPIs, finding codes, counts, the source filename and a SHA-256 data fingerprint. It excludes uploaded rows and order/customer-level details. Its default 90-day and 20-record limits are enforced on every append. The JSON file has no authentication, encryption or tamper evidence and is not presented as a production database.
