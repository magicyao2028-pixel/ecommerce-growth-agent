# Maintenance Plan

Each round must add implementation or measurable validation evidence. Cosmetic-only changes do not count.

| Round | Planned capability | Status |
| --- | --- | --- |
| M1 | Configurable and validated business guardrails | Complete |
| M2 | Reproducible evaluation fixture and rule coverage report | Complete |
| M3 | Analysis history with a local persistence boundary | Complete |
| M4 | Trial package, evidence index, external screening and feedback regression | Complete |
| M5 | Evidence-constrained explanation adapter interface | Complete in v0.6.0 |
| M6 | Versioned offline service contract and optional FastAPI adapter | Complete in v0.7.0 |
| M7 | Deterministic retry receipt | Complete in v0.8.0 |
| M8 | Review-only request observability summary | Complete in v0.9.0 |
| M9 | Service-response envelope validation | Complete in v1.0.0 |
| M10 | Response-review audit against the request fingerprint | Complete in v1.0.0 |

## Post-M10 hardening

The original ten-round sequence is closed. The separately confirmed P2 package adds one issue-driven change rather than an M11 round: v1.1.0 enforces strict parsed-payload service ingress and emits a request-limit receipt. Authentication, raw HTTP traffic controls and a real pilot remain future, separately authorized work.
