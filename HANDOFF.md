# Handoff

## Current state

- Release stage: v1.1.0 post-M10 hardening prototype.
- Maintenance completed: M10/10.
- Core capability: offline KPI analysis, SKU diagnosis, prioritized actions, configurable guardrails, bounded local summary history, a governed explanation boundary, deterministic retry receipts, strict service-ingress limits, request observability and a validated service-response envelope.
- Public data: synthetic only.
- Runtime cost: zero paid API dependency.

## Verification command

```bash
python -m unittest discover -s tests -v
growth-agent data/sample_sales.csv --config config/business_thresholds.json --output report.json
growth-agent data/sample_sales.csv --history output/analysis_history.json --history-retain-days 90 --history-max-records 20
growth-agent-eval
growth-agent-trial
```

## Maintenance completed in M5-M9

- M5: evidence-constrained explanation adapter with deterministic fallback.
- M6: versioned offline service contract and optional FastAPI adapter.
- M7: deterministic request receipt for retry tracing; timestamps are excluded from the fingerprint and no persistence or distributed deduplication is claimed.
- M8: caller-supplied redacted request-observability summary with deterministic latency/error statistics and no monitoring-service call.
- M9: response-envelope validator for schema/status, request-fingerprint shape, no-write declarations and human-approval requirements.
- M10: response-review audit matched synthetic feedback to the response fingerprint, separated accepted from pending/rejected records and preserved the no-write boundary.

## Next maintenance round

M10 remains complete. Post-M10 P2 added one bounded service-ingress hardening change; it is not M11. Any later repository change requires the portfolio control sequence or another separately confirmed contract.

## Post-M10 P2 evidence

- rejects unknown request and row fields plus non-string object keys before analysis;
- validates `include_explanation` before any business-row execution;
- accepts at most 500 rows and 262,144 bytes of canonical UTF-8 compact JSON;
- emits and validates a deterministic `request_limit_receipt` with observed and configured limits;
- exposes FastAPI and package version `1.1.0`, with the same boundary documented in OpenAPI and the offline trial.

## Known limitations

- Browser and Python logic are mirrored manually and can diverge.
- Thresholds remain hypotheses until reviewed against a real, private dataset outside the public repository.
- The seven-case evaluation fixture is engineered regression evidence, not real-world precision evidence.
- Local history is single-user JSON, not a shared database or tamper-evident audit log.
- Duplicate suppression uses source filename plus data and effective-guardrail fingerprints; it is local idempotency, not distributed job coordination.
- The optional API adapter has no authentication, shared persistence, queue, or real user pilot.
- Request receipts are deterministic trace metadata only; they do not coordinate retries across processes or instances.
- The canonical JSON cap is applied after parsing and does not limit raw HTTP bytes, connections or request rate. A production gateway still needs those controls.
