# Local k6 Load Test Report

**Result: failed the 200 RPS / p95 < 300 ms acceptance target.**

Run date: 2026-12-07. k6 2.4.0, 200 iterations/second scheduled, 10-second duration, 8 Uvicorn workers, local SQLite database, process-local cache fallback, and Redis disabled. The request timeout was 500 ms. The API and k6 ran on the same Windows host; Docker/PostgreSQL/Redis were unavailable, so this is a local diagnostic run rather than a Compose deployment benchmark.

| Measurement | Result |
|---|---:|
| HTTP requests attempted/completed by k6 | 1,956 (186.3/s) |
| Successful HTTP responses | 255 (13.0%) |
| Request failures/timeouts | 1,701 (87.0%) |
| p95 among successful plan responses | 483.57 ms |
| Dropped scheduled iterations | 44 |
| Thresholds | Failed |

This run does not establish production capacity. Repeat against the Compose stack with Redis enabled and a separate load-generator host, then tune worker count and database/cache resources from that result.
