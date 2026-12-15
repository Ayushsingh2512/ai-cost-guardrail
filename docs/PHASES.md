# Delivery log

## Phase 0 · Plan
Captured both existing frontends. Reviewed gateway routes, accounting, model dependencies, migration chain, service configuration and browser entry points. Verified the initial migration head and local Docker engine availability. Implementation and integration checks follow.

## Phase 1 · Hosted API
Added Alembic revision b7128810c002, accounts, membership checks, credential custody, tenant reads, plan enforcement, alerts, Checkout and webhook handling. Migrated a fresh pgvector database. With development routes explicitly enabled, 384 pytest checks passed including a production 404 check and signed fixture replay. Initial failures for test environment and validation order were resolved. External GitHub, Stripe and SMTP flows, concurrency hardening and full route coverage remain release gates.

## Phase 2 · Console
Moved account and organisation workflows to /app, added onboarding and isolated the explicitly labelled sandbox. Generated the hosted OpenAPI snapshot. Typecheck, production build and three decimal/forecast tests passed. Browser verification follows in Phase 5. Ledger pagination currently fetches all pages for local sorting, which needs load testing at higher volumes.

## Phase 3 · Public site
Kept the scroll scene, deferred WebGL until after paint and added entry points into signup, login and demo. Generated public pages, draft legal notices, sitemap and social PNGs. Production build and scenario test passed. Owner-supplied URLs, legal review, browser and Lighthouse checks remain.

## Phase 4 · Operations
Added container builds, private services, proxy routing, CI checks, deployment and incident procedures. Compose configuration validated. The full image build and service acceptance run are tracked in Phase 5. Cloud deployment, DNS, secrets, external services and a backup restoration exercise remain operator work.
