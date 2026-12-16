# Shared request limits and circuit state

Gemini chat uses Redis circuit state by default. Five successive failures open the circuit for 30 seconds. After cooldown, Redis grants one half-open probe. A successful probe closes the circuit. A failed probe opens it again. A crashed probe's lease expires after the provider timeout plus 60 seconds. Old calls and expired probes cannot change a newer generation of circuit state. Redis server time determines cooldown and leases. This uses the existing chat circuit boundary, which excludes token preflight and RAG.

If the circuit store becomes unavailable, each process uses its own locked in-memory breaker. This fallback cannot coordinate a probe across processes. Use `CIRCUIT_BREAKER_BACKEND=memory` to select local operation deliberately. Calls to Redis have a bounded socket timeout, controlled by `REDIS_SOCKET_TIMEOUT_SECONDS`.

The rate limiter fails closed with 503 on Redis failure. Auth throttling also requires Redis. Monthly plan quota and monetary reservations remain in PostgreSQL and fail closed. No request can use the breaker fallback to bypass those limits.

The default 60-second request windows use Redis TTL rather than app clocks. The default limits for Free, Pro and Team are 30, 120 and 300 per tenant and 15, 60 and 150 per gateway key. Set `RATE_LIMIT_WINDOW_SECONDS` and optionally supply all three plans in the `PLAN_RATE_LIMITS` JSON map. Cookie and JWT requests draw from the tenant limit. Gateway API keys draw from both the tenant and key limits in a single Lua call. The gateway key ID is internal and comes from the stored key hash lookup. Counters have tenant-scoped keys in the same Redis Cluster slot. Upgrade all gateway instances together so every gateway-key request is subject to the key limit. Existing tenant counters retain their normal TTL. Database migration is unnecessary.

Accounting commits remain in the request path. Usage rollups remain SQL reads, and the existing worker handles alerts and sweeps. Only Gemini is enabled. The provider adapter centralizes provider calls, usage fields and errors, and pricing remains in exact decimals. No fallback provider is configured.
