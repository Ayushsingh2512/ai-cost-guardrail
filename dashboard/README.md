# Hosted console
Use the repository Compose stack for the one-origin API and secure cookies. The app is served under /app/. The explicit /app/demo/ sandbox has its own router and blocks outgoing API calls. Live sessions use server cookies. There are no frontend credentials or required build variables.

Run npm ci, npm run typecheck, npx vitest run src and npm run build from this folder. Vite development requires a same-origin proxy to the API. Dashboard money uses decimal.js. The API controls monthly totals and plan usage. The ledger currently loads all organisation pages for local filtering and sorting.

## Public demo

Run `npm ci` and `npm run build:demo` from this folder. Publish the contents of `dist-demo/` to a static host. For GitHub Pages, publish those files to the root of the `gh-pages` branch with an empty `.nojekyll` file and select that branch in the repository's Pages settings. The build uses relative asset paths and hash routes so links work on a project subpath and survive a reload.

Visitors can explore the sample workspace, usage ledger and simulated RAG outcomes without credentials. All scenarios run in the browser and use sample data.
