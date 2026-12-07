# Ahmedabad Prepaid API

FastAPI service for comparing prepaid plans, managing subscriber accounts and circles, recording recharges/usage, and working network complaints and plan-change history. The API exposes interactive docs at `/docs` and its OpenAPI JSON at `/openapi.json`.

## Run it

For the full stack, copy `.env.example` to `.env`, set long random values for `JWT_SECRET` and `POSTGRES_PASSWORD`, then run `docker compose up --build`. The API listens on `http://localhost:8000`; Postgres persists to a named volume and Redis caches plan searches. The container runs as an unprivileged user and starts four Uvicorn workers by default (`WEB_CONCURRENCY` can override this). Schema creation and seeding run before workers start. `GET /health` is the health check.

For a quick local development run, create a virtual environment, install `requirements.txt`, and run `uvicorn app.main:app --reload`. Defaults use a local SQLite database. Seed demo logins are `admin@example.test` / `AdminPass!123`, `staff@example.test` / `StaffPass!123`, and `user@example.test` / `UserPass!123`. Change all credentials and signing secrets before using this outside development.

## Architecture

```mermaid
flowchart LR
  Web[Web and mobile clients] --> API[FastAPI controllers\nJWT, validation, rate limits]
  API --> SVC[Services\nnormalization, authorization, dedupe]
  SVC --> REPO[Repositories / SQLAlchemy]
  REPO --> PG[(PostgreSQL\nSQLite for local tests)]
  API --> REDIS[(Redis\nplan search cache)]
  API --> OBS[JSON request logs and errors]
```

Controllers handle HTTP and authorization; services perform business rules and data normalization; repositories provide a small persistence abstraction. SQLAlchemy models define circles, plans, subscribers, recharges, complaints, usage records and plan changes. Amounts are stored in integer paise; data usage is normalized into MB (using 1 GB = 1024 MB) and the source unit is retained. Complaints have a source event reference and a content-based dedupe key, so cross-channel duplicates can be found without losing their audit trail. Historical port-out data is reconciled to `ported_out`, and inactive/ported accounts cannot authenticate or recharge.

## API surface

Every data collection supports bounded `limit`/`offset` pagination. Plans support text, circle, active, price and data filters and an optimized comparison operation. Route details and response schemas are in the OpenAPI spec (`openapi.json`) and `/docs`.

| Area | Operations |
|---|---|
| Authentication | `POST /auth/token`, `GET /auth/me` |
| Circles | list, create, read, patch, delete |
| Plans | list/search, create, compare, read, patch, retire |
| Subscribers | list/search, create, read, patch, deactivate |
| Recharges | create, list, read |
| Complaints | list/filter/dedupe, create, read, patch status, delete |
| Usage | record, list |
| Plan history | change plan, list changes |
| Operations | health |

The generated OpenAPI document enumerates 31 HTTP operations (including health). Recharges use an idempotency-like unique transaction reference. Access to subscriber-owned data is scoped to the authenticated user; staff/admin can operate on service records, and admin-only writes protect roles and circle/plan administration. Plan deletion and subscriber deletion are soft deactivation to preserve history.

## Security choices

- JWT bearer tokens expire after 30 minutes; password hashes use Argon2id via `pwdlib`.
- Roles are checked at the endpoint, and object ownership is checked for subscriber resources to mitigate BOLA/IDOR.
- Pydantic validates body/query bounds, phone format, enums, safe identifiers and text lengths. Database uniqueness and foreign keys enforce integrity.
- Authentication and plan search are rate limited; Redis failures degrade cache only, never API availability. For multi-replica production, configure a shared rate-limit backend or gateway policy.
- Errors use JSON envelopes for validation, conflicts, missing resources and unexpected failures; sensitive request bodies and tokens are not logged.
- Security headers are set on responses. Recharge writes validate plan status and circle; user input never selects the subscriber identity.
- Redis caches plan searches for 30 seconds and mutations invalidate the cache. If Redis is unavailable, requests fail over to a bounded per-process memory cache and retry Redis after a short circuit-break interval.

Before production, use a managed secret for `JWT_SECRET`, HTTPS at the ingress, a migration system (e.g. Alembic), database backups, and a distributed rate limiter for multiple API replicas. Seed users are demo data only.

## Tests and performance

Run `python -m pytest` for unit/API tests and coverage; the configured report is printed and HTML is written to `coverage_html/`. The generated `test_report.txt` records the executed result. `loadtest/plans.js` uses k6 constant-arrival-rate at 200 requests/second for two minutes and asserts p95 latency below 300 ms, less than 1% errors, and no dropped iterations. After `docker compose up`, run `k6 run loadtest/plans.js`; set `BASE_URL`, `DURATION`, and `RATE` as needed. The local SQLite benchmark did not satisfy the 200 RPS target; see `loadtest_report.md`. Run this again against the PostgreSQL/Redis Compose deployment before making a production capacity claim.

Artifacts: `openapi.json`, `postman_collection.json`, `Dockerfile`, `docker-compose.yml`, `tests/`, `test_report.txt`, `loadtest_report.md`, and `loadtest/plans.js`.
