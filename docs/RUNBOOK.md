# Operator runbook

Use UTC timestamps and request IDs. Never collect raw keys, prompts, session cookies or OAuth codes in tickets.

## Provider failures
For 502/504 spikes, compare tenant and model scope, verify network and provider health and check the circuit breaker. Pause automated retries. Inspect reserved rows by request ID and operation. Reconcile against provider usage before any manual correction. Preserve uncertain reservations, record approved adjustments, then verify a controlled request.

## Stripe delivery failures
Check endpoint health, signing secret and clock, event mode, price mapping and customer ownership. Inspect the event ID in stripe_events and delivery history in Stripe. Replay a failed event through Stripe after fixing the cause. Compare subscription state with controls and reconcile discrepancies before reinstating paid access. Duplicate deliveries should not create a second plan transition.

## Unexpected budget exhaustion
Check UTC month, completed costs, outstanding reservations and plan requests independently. Compare recent key activity with the owner. HTTP 402 means plan capacity, 400 can mean insufficient budget, and 429 means rate limiting. Suspend the affected key if abuse is suspected. Only raise limits with owner approval. Verify the next reservation and alert history.

## Exposed key
Revoke the gateway key immediately. If provider credentials were exposed revoke them at Gemini and replace the encrypted value. Revoke impacted sessions, review audit and usage records, preserve minimal incident evidence and contact the owner via a verified channel. Check backup and log exposure, perform required notifications with counsel and confirm the old credential fails before closing the incident.
