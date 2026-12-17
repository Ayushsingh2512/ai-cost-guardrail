# Authentication setup

Provider endpoints, scopes and limits checked 16 December 2026 are recorded in [AUTH-PLAN.md](AUTH-PLAN.md). Use separate clients, credentials and exact callbacks for local, staging and production deployments. No real secrets belong in a frontend build, Git, screenshots or support logs.

## 1. Set the public origin and provision secrets

Copy .env.example to a private .env.hosted for local Compose. Set ORIGIN to http://localhost:8080 locally or the exact HTTPS origin without a trailing slash when deployed. Use localhost for Secure cookies in local testing. Generate independent random HOSTED_JWT_SECRET (JWT_SECRET outside Compose) and OTP_SECRET values of at least 32 random bytes and a URL-safe base64 ENCRYPTION_KEY encoding 32 random bytes. Provide LOCAL_DB_PASSWORD and the existing billing configuration as described in [DEPLOY.md](DEPLOY.md). Production checks require both OAuth clients, delivery credentials, existing Stripe settings and HTTPS. The managed deployment must restrict direct API access to trusted proxies. Configure Uvicorn FORWARDED_ALLOW_IPS to the actual trusted ingress addresses only, and have the ingress replace incoming forwarded IP headers. Verify client IP isolation before allowing traffic. Otherwise clients can share the proxy's throttle.

Local console delivery requires GUARDRAIL_ENV=development, MAIL_BACKEND=console and a private disposable environment. Use STUB_PROVIDER=true for local chat tests only. Start with `docker compose --env-file .env.hosted -p guardrail-local up --build -d`. Use the API container's private console for local codes. Never forward that development stream. Test mode has a silent mail sink by default. Production rejects console mode and stubs. Production should set GUARDRAIL_ENV=production in Compose or ENVIRONMENT=production on direct services.

## 2. Register Google

1. Create a project in Google Cloud and open Google Auth Platform. Set Branding, support and developer contact addresses, authorised domains, homepage and reviewed privacy URLs. Pick External for public users.
2. Select the OpenID, email and profile identity scopes under Data Access. During testing, add intended accounts to Audience → Test users as applicable. See [Google consent configuration](https://developers.google.com/workspace/guides/configure-oauth-consent).
3. Under Clients create a Web application. Register the exact authorised redirect URI `http://localhost:8080/api/auth/google/callback` locally and the corresponding HTTPS URI for each deployed client. Store GOOGLE_ID and GOOGLE_SECRET on the server. GOOGLE_REDIRECT_URI defaults to the origin plus that path. An override must match the same origin and route.
4. Test consent and denial. For public access publish the External app, complete any branding, domain and verification steps Google requires, and repeat the test with an unrelated account. Publishing expands the audience and does not certify the product. See [Google web OAuth](https://developers.google.com/identity/protocols/oauth2/web-server).

## 3. Register GitHub

In GitHub Settings → Developer settings → OAuth Apps, register a separate application per environment. Supply the homepage origin and callback `http://localhost:8080/api/auth/github/callback` or its exact HTTPS equivalent. Generate a client secret, store GITHUB_ID and GITHUB_SECRET on the API and configure GITHUB_REDIRECT_URI if needed. The user must have a verified primary email. Test an account with private email, denial and revocation. See [GitHub OAuth authorization](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps).

The server exchanges one-use state and PKCE codes. It requires a verified email, checks Google ID token signatures and claims, and stores stable provider subjects. Temporary provider access tokens are discarded. A matching email requires signing in through the original method and explicitly linking from Settings with the same verified address. Unlinking the final credential is refused. To add a password to an OAuth-only account use password reset.

## 4. Set up delivery

Choose one backend. Set MAIL_FROM to a verified sender. Provide matching settings to both API and worker. OTP email uses a background task with bounded network timeouts and multipart text and HTML. Delivery is best effort. If delivery fails, the same neutral confirmation is displayed. Check private provider delivery status and resend after cooldown.

- SMTP uses MAIL_BACKEND=smtp, SMTP_HOST, SMTP_PORT (default 587), SMTP_USER and SMTP_PASSWORD. The server requires STARTTLS and validates the certificate. For personal Gmail, enable 2-Step Verification in the Google account, generate an [app password](https://support.google.com/accounts/answer/185833) if available and use the full account address with smtp.gmail.com on port 587. Keep the app password on the server. Google documents limits around 500 messages per day or more than 500 recipients per message for personal Gmail. Spam filtering and low limits make this suitable only for a portfolio or small beta. [Gmail limits](https://support.google.com/mail/answer/22839)
- Resend uses MAIL_BACKEND=resend and RESEND_API_KEY. Add and verify a sender domain, publish the DNS records shown in the provider dashboard and create a sending-only key restricted to that domain. Turn off open and click tracking for authentication mail. The documented free transactional allowance on the review date was 100 daily and 3,000 monthly. Set OTP_DAILY_GLOBAL below the actual allowance, with space for alerts. Daily limits alone cannot enforce a monthly quota. [Pricing](https://resend.com/pricing) and [domain setup](https://resend.com/docs/dashboard/domains/introduction)
- For a custom domain, publish the provider's SPF authorisation in a single policy per hostname, verify DKIM signing and align the From domain with DMARC. Monitor DMARC reports before moving from monitoring to quarantine or reject. Verify delivery and spam placement at multiple mailbox providers.

## 5. Configure abuse controls

Create a managed widget in Cloudflare Turnstile for each environment. Allow only its hostname. Set TURNSTILE_SITE_KEY to the public widget key, TURNSTILE_SECRET to the server secret and TURNSTILE_ENABLED=true. Confirm signup, reset requests, resend and sensitive confirmation require the challenge and reject invalid responses. The server verifies hostname and success with Siteverify. [Cloudflare validation](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/)

OTP_MINUTES defaults to 10. Five incorrect attempts invalidate the code. OTP_COOLDOWN defaults to 60 seconds per email and purpose. OTP_DAILY_EMAIL, OTP_DAILY_IP and OTP_DAILY_GLOBAL default to 10, 80 and 1,000 in Redis windows starting at the first attempt. Login throttling uses the email and source together plus IP and global limits. Redis must be private and available. BLOCKED_EMAIL_DOMAINS is an optional comma-separated list, empty by default. DEPLOYMENT_MODE=portfolio disables registration by default, including new OAuth identities. Enable with SIGNUP_ENABLED=true only when ready. The read-only demo needs no account. Existing billing, rate limits, organisation-specific provider keys and budgets still apply.

## 6. Migrate and check

Back up the database. Stop legacy auth writers and run `alembic upgrade head` once. Revision aea475c01ac5 backfills verified GitHub links, invalidates old email links and timestamps legacy accounts at migration time. Restart API and the alerts worker together. The worker periodically deletes unverified accounts after UNVERIFIED_DAYS (seven by default), removes expired codes after a one-hour resend grace period and preserves the existing billing worker. Changing OTP_SECRET invalidates pending codes. A database downgrade would lose Google identities and pending challenges. Prefer restoring a verified snapshot for rollback.

Verify browser signup, recovery, address change (confirm old address first), provider linking, logout-all and deletion in staging. Account deletion cascades through identities, challenges and sessions. Owners must resolve subscriptions and reservations before deleting organisations. Review the draft privacy notice and align retention with deployed settings. Verify all logs exclude request bodies, cookies, query strings and provider credentials. Test callbacks with the real registered URLs before launch.

The isolated CI override docker-compose.auth-test.yml imports a local mock provider only in the disposable development stack. It has a simulated consent screen and grants synthetic identities. Never load it on a public or shared deployment. Browser tests read local codes internally. CI does not require production credentials.
