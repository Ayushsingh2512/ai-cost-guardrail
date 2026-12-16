# RAG caching decision

Semantic answer reuse is deferred. A similar query can reverse a condition, change a date, or target a different entity while remaining close in embedding space. We do not have labeled near-duplicate cases or a measured threshold that establishes acceptable correctness. The live retrieval configuration is still pending.

If the team evaluates caching later, use a hard tenant boundary and scope keys by tenant, document revision, model, prompt version, retrieval configuration, policy version and normalized question. Reject similarity-only hits until an equivalence check has been independently measured. Keep the feature disabled globally and per tenant by default. A document mutation must increment the revision in the same transaction, making all prior keys unusable immediately. Use a short configurable TTL as a secondary limit and evict expired keys.

Never cache blocked responses, PII-flagged or secret-flagged content, requests with incomplete accounting, results without reusable permissions, or outputs that cannot be proven compatible with the active evidence and policy. A hit would still go through auth and plan limits and create a zero-provider-cost metering record with an explicit hit marker.

Before enabling any implementation, test isolation with identical queries in different tenants, transaction-safe invalidation, and near-duplicates that change the required answer. Compare quality and hit rate in a shadow experiment first.
