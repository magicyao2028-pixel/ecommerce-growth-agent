# Security and Governance

## Public portfolio controls

- sample data is synthetic;
- no API keys are required;
- no data is sent from the browser prototype;
- `.env` files are excluded from Git;
- the product never executes external commercial actions.
- optional history persists only summary fields and a data fingerprint, never uploaded source rows;
- local history defaults to 90 days and 20 records, with pruning on append.
- explanation adapters receive no uploaded source rows or SKU metric table;
- explanation output must cite known findings and recommendations, reuse only cited numbers, and preserve human approval;
- malformed, unsafe or failed adapter output triggers the deterministic offline fallback.
- the optional service rejects unknown request/row fields and non-string object keys before analysis;
- service requests are capped at 500 rows and 262,144 canonical JSON bytes, and accepted responses expose a non-writing limit receipt.

## Current service-ingress boundary

The v1.1 boundary validates parsed application data before business analysis. It also validates `include_explanation` before any row reaches the agent. The receipt records only field names, row count, canonical byte count and policy/check metadata; it does not persist the payload.

The 262,144-byte limit applies to normalized JSON after parsing. It is not a reverse-proxy body limit, connection limit, rate limiter, authentication control, tenant boundary or denial-of-service guarantee. A deployed service still needs independent controls at the server and gateway layers.

## Production threat areas

### Data privacy

- classify uploaded data before processing;
- remove personal identifiers that are not necessary;
- encrypt data in transit and at rest;
- define retention and deletion periods;
- isolate tenants and business units.

### Authentication and authorization

- use enterprise identity where available;
- apply least privilege;
- separate viewer, analyst, approver and administrator roles;
- audit uploads, report access and approvals.

### Model and agent safety

- treat uploaded text as untrusted content;
- prevent prompt injection from expanding tool permissions;
- allowlist tools and arguments;
- set timeouts, rate limits and cost limits;
- require approval for price, campaign, inventory and customer-facing actions;
- preserve model, prompt and tool traces for review.

### Reliability

- validate file size and type;
- make repeated operations idempotent;
- use bounded retries;
- provide a fallback when a model or external service is unavailable;
- monitor latency, errors, tool failures and cost.

## Security release gate

Before production, require a documented architecture review, data classification, access-control test, secret scan, dependency scan, backup-and-restore test and incident response owner.

The current local JSON history is not encrypted, authenticated or tamper-evident. Operators must store it in an access-controlled location and delete it when the analysis purpose ends.

The explanation validator is a bounded application control, not a general hallucination detector. Production use still needs provider evaluation, prompt-injection tests, logging, red-team cases and accountable human review.
