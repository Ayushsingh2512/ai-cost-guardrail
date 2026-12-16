# Gateway telemetry

Set `METRICS_TOKEN` to a generated bearer credential to enable the Prometheus scrape at `/api/metrics`. An unset value yields 404. Scrape each API process through a private network. Keep the credential in the collector's secret store and use TLS. Never use tenant IDs, request IDs, user input or URL parameters as metric labels.

| Metric | Suggested use |
| --- | --- |
| `gateway_requests_total`, `gateway_request_seconds` | Response rate and latency by route and status. |
| `gateway_provider_seconds`, `gateway_provider_errors_total` | Page on a sustained provider error-rate increase with enough traffic. |
| `gateway_budget_rejections_total`, `gateway_rate_rejections_total` | Investigate unusual growth in budget or request-rate rejection. |
| `gateway_reservations`, `gateway_reconciliations` | Check whether reserved rows grow while request volume is stable, and investigate increased estimated recovery. These gauges are derived from shared ledger rows. Use one scrape per database for them. |
| `gateway_rag_stage_seconds` | Compare embedding, retrieval and generation latency. |

Set `OTLP_TRACES_ENDPOINT` to the full HTTP collector endpoint ending in `/v1/traces` to enable spans. Endpoint and authentication values can be configured with the OTLP HTTP exporter's environment settings. Verify the collector privately before enabling export. Tracing omits exception content, prompts and credentials. Request logs correlate with `X-Request-ID` and include tenant ID where authenticated, route template, status, duration in milliseconds and cost as a decimal string when available. Provider and gateway logs can still omit cost when a request fails partway through.
