# Content safety

`CONTENT_SECRET_MODE` controls pattern handling for chat, RAG questions, retrieved passage text and generated answers. The default is `redact`. Use `off` to leave content untouched, `log_only` to log matched pattern names, or `block` to reject detected credentials. Blocked input or retrieved context returns 400. A blocked response returns 502 after metering the upstream call. Redacted prompts are counted and submitted in their redacted form. Chat echoes the processed prompt.

The gateway does not persist chat or RAG prompt or response text in usage records. The chunking helper scrubs recognised credentials before splitting document text, independent of the content mode. Previously ingested text and text inserted outside this path can still contain credentials. Review and re-ingest existing corpora before relying on storage redaction.

Application logging scrubs configured credential values and known patterns regardless of mode, and omits exception detail. Sentry accepts only the gateway's generic failure events with generated request IDs. Log or Sentry exporters outside the application need their own safeguards. The local test and development console mail sink deliberately prints disposable verification links and must be kept private. Production does not use it.

Secret matching is pattern-based. Unknown formats, transformed or split credentials, provider-specific variants and arbitrary sensitive text may evade detection. Some examples or valid text can match accidentally. Use credential rotation and restricted log access alongside detection.

## RAG evidence

The RAG system instruction treats evidence as untrusted data. The prompt encloses each passage in a numbered delimiter and neutralizes angle and square brackets from retrieved text. `RAG_PASSAGE_MAX_CHARS` caps each passage before it is sent. The generator does not execute tools selected by evidence. `RAG_INJECTION_MODE` accepts `off`, `log_only` (default) and `block`. Query and context detections record category names in the tenant audit trail and in RAG `injection_flags`. A policy block returns `blocked` with any already incurred embedding cost. Structural defenses and pattern matching reduce risk. Prompt injection can still succeed.

## Personal data

`PII_MODE` defaults to `off` and accepts `flag`, `redact` and `block`. Override it for individual tenants with `PII_TENANT_MODES`, a JSON map such as `{"12":"redact"}`. These settings are operator-controlled. `PII_LOCALE=US` adds US phone and identifier formats; `international` retains generic email, IP, international phone and Luhn-validated card detection. Gateway handling covers chat and RAG queries, retrieved text before generation, and model output. Chat reports categories in `X-PII-Flags` and RAG in `pii_flags`. Blocked inputs return 400 and blocked provider output returns 502 after metering.

The PII detector is pattern-based. It can flag examples, internal network addresses and identifiers that only resemble personal data. It can miss local formats, handwriting, names, addresses and encoded values. Gateway text modes do not rewrite stored source documents. Verify data handling for ingestion and operations separately. These controls do not establish compliance.

The RAG response adds two category arrays and the prompt version is now `rag-grounded-v2`. Clients that validate a closed JSON schema should refresh their generated types. No database migration is needed for content modes.
