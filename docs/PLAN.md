# Hosted gateway plan

## Baseline
FastAPI dispatches chat and RAG through JWT dependencies and Redis. SQLAlchemy locks tenants for reservations and writes operation rows. RAG uses tenant-filtered pgvector and separate embedding and generation settlements. Alembic head a593c7273588 lacks global identities. The React console uses a reporting fixture and a manually supplied JWT. The independent Three.js site links to GitHub. Compose starts only API and data services.

## Gaps and sequence
1. Backend needs verified accounts, sessions, role checks, BYOK, organisation keys, monthly rollover, reporting, alerts, billing, abuse protection, export, deletion and audit. Extend PostgreSQL with accounts, memberships linking existing tenant users, sessions, one-time challenges, hashed keys, wrapped provider credentials, subscriptions, events, thresholds and audit records. Avoid auto-claiming legacy tenants by email.
2. Replace console sample reads with same-origin session APIs and keep demo isolated. Add onboarding and organisation controls.
3. Extend the scroll site with public pages, integration docs, discoverability and draft policies.
4. Ship static builds and API behind one proxy. Add migration gate, monitoring, deployment and incident procedures.
5. Exercise isolated services, builds, signed fixtures, browser flows and accessibility before launch.

## Target routes
Under /api/auth expose signup, verify, login, logout, refresh, forgot, reset, github and github/callback. Under /api expose me, orgs, active organisation, members, keys and rotate/revoke, provider, usage, summary, budget, plans, billing, checkout, portal, webhook, export and deletion. Keep /api/v1/chat and /api/v1/rag/query. Expose /healthz and /readyz. Mount dashboard at /app and static site at /. Stripe and GitHub callbacks terminate at FastAPI. Keep data services on the private network.
