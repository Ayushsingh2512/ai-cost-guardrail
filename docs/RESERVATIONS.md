# Usage reservations

Each billable operation starts as `reserved`. Its estimated cost is included in the tenant's spend counter, so available budget decreases by that amount. The API commits a separate dispatch marker immediately before sending the provider request.

| Transition | Accounting |
| --- | --- |
| `reserved → completed`, usage available | Replace the reservation with exact provider cost. The difference adjusts available budget. |
| `reserved → failed`, handled provider failure | Release the reservation according to the existing gateway failure policy. |
| `reserved → failed`, expired before dispatch | Refund the reservation. Record `expired_undispatched`. |
| `reserved → completed`, incomplete chat usage | Charge the reserved amount, set token counts to zero and record `incomplete_provider_usage`. Return 502. |
| `reserved → completed`, expired after possible dispatch | Charge the reserved amount and record `expired_uncertain`. This covers crashes after dispatch, old reservations without a dispatch marker, and RAG reservations retained on incomplete metadata. Zero token counts mean actual usage is unavailable for these rows. |

Completed and failed records are terminal. Settlement and the sweeper take the same tenant lock and re-read the reservation. The sweeper skips locked tenants, commits one operation at a time and never calls the provider. A call interrupted after the dispatch marker but before transmission can be charged the reservation estimate. Handled settlement errors that successfully execute the existing compensating release remain governed by that release. If the compensation fails, the sweeper estimates the cost.

`RESERVATION_TIMEOUT_SECONDS` defaults to 900 and must exceed `PROVIDER_TIMEOUT_SECONDS` (120 by default for hosted Gemini) by at least 60 seconds. The sweeper uses the database UTC clock. Keep database sessions on UTC. Set a larger age where transport retries, provider latency or settlement can approach this limit. A late gateway result cannot modify a terminal row.

The alert worker also sweeps once every 30 seconds by default, with at most `RESERVATION_SWEEP_BATCH_SIZE` operations per pass (default 100). Set `RESERVATION_SWEEP_ENABLED=false` to disable scheduled recovery. Run one batch directly with `python -m app.reservation_sweep` using the API's database configuration. It prints aggregate outcomes only.

Apply Alembic revision `e5cb3cb04088` before running the new API and worker. Stop old writers and workers before enabling recovery. Existing unresolved reservations have unknown dispatch status and are reconciled conservatively after the timeout. The new columns and index are additive. The downgrade removes reconciliation markers, so retain an export of those markers before downgrading. API response fields are unchanged. Chat now returns 502 when required token metadata is missing.
