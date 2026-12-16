# Product decisions

- One verified identity may have multiple organisation memberships. Keep legacy user rows for usage foreign keys. Provision a personal organisation on verification to shorten onboarding. Never grant a legacy membership based on matching email alone.
- Use opaque short-lived session credentials with hashed server-side state for immediate revocation. Require exact Origin and a custom header for browser writes. Keep bearer clients independent. Use GitHub verified primary emails and one-time state with PKCE.
- Monthly subscriptions fund gateway operations. Customers pay Gemini directly via their own encrypted key. Quota counts admitted requests in UTC calendar months, once per RAG query. Reject exhausted quotas with 402. Budget rejection uses 400. Prices remain unset pending owner approval.
- Restrict to Free immediately on payment failure or cancellation. No grace period. Restore paid access only after verified active subscription state. Stripe owns payment details.
- Keep billing, member administration and destructive actions owner-controlled. Administrators can operate budgets and keys. Delete an organisation only after subscription cancellation and reservation resolution.
- Ship without analytics. Only essential authentication cookies are needed. Public pages and console share an origin to simplify browser security.
- Require the latest signup link in the browser that submitted the password. A 30-minute Secure, HttpOnly cookie binds the browser to the challenge so a recipient cannot unwittingly activate a password set by someone else. Restart signup if the browser is unavailable.
- Start with provisional monthly quotas of 100, 10,000 and 100,000 requests for Free, Pro and Team. Keep annual billing hidden until prices exist. Provision a USD 100 monthly spend ceiling for new organisations, independent of subscription fees.
- Owners add existing verified users directly. Invitations by email and automatic legacy-account linking are outside the current workflow.
