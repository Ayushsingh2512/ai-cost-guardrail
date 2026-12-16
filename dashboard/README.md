# Hosted console
Use the repository Compose stack for the one-origin API and secure cookies. The app is served under /app/. The explicit /app/demo/ sandbox has its own router and blocks outgoing API calls. Live sessions use server cookies. There are no frontend credentials or required build variables.

Run npm ci, npm run typecheck, npx vitest run src and npm run build from this folder. Vite development requires a same-origin proxy to the API. Dashboard money uses decimal.js. The API controls monthly totals and plan usage. The ledger currently loads all organisation pages for local filtering and sorting.
