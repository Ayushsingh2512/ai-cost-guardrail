# Launch blockers

- Confirm Free, Pro and Team prices, allowances, service scope and cancellation/refund policy. Replace provisional app/plans.json values. Configure Stripe recurring prices, Customer Portal, test and live webhook endpoints, tax settings and live credentials separately.
- DRAFT: requires legal review before launch. Review /terms/, /privacy/, /acceptable/ and /dpa/ with counsel. Specify publisher, jurisdiction, contact, subprocessors, transfer terms, retention, erasure and breach handling. Review the security description against deployed controls. No non-essential cookies or analytics are planned.
- Set real domain, DNS, TLS, status URL, support address, GitHub OAuth application and callback. Verify the transactional sender domain and mail provider. Test delivery and password recovery.
- Provision managed secrets and backups, perform restoration drills, commission an independent penetration test and tenant isolation review. Verify Stripe test Checkout, Portal, webhook ordering and paid cancellation before enabling purchases.
- Resolve remaining limitations in PHASES.md. Do a timed first-request usability run with a new provider key. Confirm the repository licensing and public URLs.
