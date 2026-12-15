# Guardrail dashboard

The React console tracks budget health, usage, and retrieval-augmented generation for the FastAPI gateway. The [design system](DESIGN.md) defines the dark and light themes.

## Run locally

Use Node.js 24, then run the following from the repository root.

```powershell
cd dashboard
npm ci
npm run dev
```

Open the Vite URL, typically http://localhost:5173. On the sign-in page, choose **Explore Demo Mode** to run without a backend. Demo Mode persists in this browser, shows a banner, and simulates RAG outcomes and tenant creation. Turn it off in **Settings** to return to your live session or sign in.

```powershell
npm run typecheck
npm run build
```

Deploy `dist/` with a fallback to `index.html` for application routes. The production build accepts a gateway-issued bearer JWT. Vite development builds also expose development login and the Tenants page. The backend must independently run in development mode for those endpoints to exist.

## Connect to FastAPI

Copy `.env.example` to `.env.local` inside `dashboard/`. Set `VITE_API_BASE_URL` to the gateway origin, or change the address on the sign-in or Settings page. The default is `http://localhost:8000`.

The current FastAPI app does not configure CORS. For local development, set both values below and restart Vite, then use `/gateway` as the address at sign-in. A previously saved API address takes precedence over the environment default.

```dotenv
VITE_API_BASE_URL=/gateway
VITE_API_PROXY_TARGET=http://localhost:8000
```

For a deployed console, use a same-origin reverse proxy with an equivalent path rewrite. For a separate API origin, configure CORS on the gateway or reverse proxy for the console’s origin, GET and POST including OPTIONS preflight, and the Authorization and Content-Type headers. The Vite proxy runs only on the development server.

Development login accepts existing numeric tenant and user IDs. The live bearer token is stored in this tab’s session storage and cleared on logout, a 401, or when switching API addresses. Bearer sign-in with a pasted token checks gateway reachability. The first protected query verifies the token because this gateway has no read-only authenticated session endpoint.

## API contract

[OpenAPI export](openapi.json) was generated from `app.openapi()` with development settings and placeholder configuration. The route handlers and their dependencies provide additional details.

| Capability | Actual behavior |
| --- | --- |
| Development token | `POST /token` accepts `tenant_id` and `user_id` as query parameters. The handler returns `access_token` and `token_type`. This route is unauthenticated in development. |
| Tenant creation | `POST /tenants/` accepts `name` and `monthly_budget` as query parameters. The unauthenticated development handler returns the ID, name and budget. The plain dictionary response encodes the budget as a JSON number. The console keeps the submitted decimal string for its confirmation. |
| RAG | `POST /api/v1/rag/query` uses bearer auth and a JSON body with `query` and `top_k` (1–20). The handler emits `embed`, `retrieve`, and `generate` timings, with no total. The waterfall adds the measured stages. The schema permits null citation source/page, embedding token count and request ID. The console falls back to citation `ref` when needed. RAG `total_cost` is a decimal string. |
| RAG errors | Bearer authentication can return 401. Guardrails can return 400, 429 and 503. The route also returns 404 for a missing tenant, 429 for provider rate limits, 502 for provider failures, and 504 for generation timeouts. |
| Usage records | Backend model fields are `input_tokens` and `output_tokens`. Its service uses `reserved`, `completed`, and `failed`. The sample UI uses lifecycle terms `reserved`, `settled`, and `released`, plus simulated blocks. A future reporting adapter should map completed/failed to settled/released and expose blocked outcomes separately when available. The ORM record has a creation timestamp only. |

## Reporting endpoints needed

Overview, Usage ledger, and workspace budgets are labeled **Sample data** in both modes. The sample repository provides 48 days with weekday variation, one spike, reservations, releases, and simulated blocks. Live tenant creation confirms the new ID separately from the sample list.

The current API exposes no reporting routes. A live implementation of the typed reporting repository needs these operations.

- An authenticated tenant budget read for the billing period, with cap, settled spend, outstanding reservations, and period boundaries.
- A tenant-scoped usage list with sorting, filters, pagination, and decimal monetary strings. Request lookup or a detail operation should expose the operation-level lifecycle timestamps, token counts and outcomes.
- A tenant-authorized development listing with monthly budget and current-period spend for each visible tenant.
- An aggregate or origin field to count RAG queries once, even when the same request has both an embedding and a generation record.

Sample billing periods follow the browser’s calendar month and use USD. Spent is the sum of settled actual costs in that month. Available is the monthly cap minus spent and current outstanding reservations. The forecast extrapolates month-to-date spend per calendar day, accounts for funds held in reservations, and only shows a run-out date if it falls within the billing period. The chart converts exact decimal daily totals to numbers solely for plotting, and its tooltips display the original decimal values.
