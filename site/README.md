# AI Cost Guardrail site

Run from `site/` with Node 24 and npm.

```sh
npm ci
npm run dev
```

Copy `.env.example` to `.env.local` before starting Vite. Set `VITE_REPO_URL` to the repository URL to activate the GitHub links (default `#`). Set `VITE_DEMO_URL` to show the optional dashboard link. These public values are compiled into the build.

Run `npm run typecheck` and `npm run build`, then serve `dist/` from a static web server. Use `npm run preview` for a local production preview. All assets are bundled locally. The Inspector simulates the request path without sending gateway calls.

## Scene

The HTML chapters in `src/main.tsx` supply scroll anchors and controls. Lenis handles smooth scrolling. A shared progress ref drives the camera and slab spacing in `src/Scene.tsx`. The Inspector shows a single pass for generation and two for RAG embedding and generation. An over-budget request stops with HTTP 400, matching the FastAPI handler.

The scene loads separately. Five rounded plates share a procedurally printed top surface. A shader adds fine grain and the studio reflection environment renders once. One instanced mesh carries all packets. DPR is capped at two, with no post-processing. Fiber owns mounted geometry and materials, and the scene disposes its generated canvas textures. The render loop pauses offscreen and in hidden tabs. Reduced motion uses on-demand frames and discrete camera poses. A CSS stack takes over when WebGL is unavailable or lost.

See [DESIGN.md](DESIGN.md) for the scene and typography specification.

## Hosted pages

The production build runs pages.mjs after Vite. Run npm run build and npm run preview to inspect all routes. Static pages read ../app/plans.json and ../dashboard/openapi.json. Set VITE_SITE_URL, VITE_SUPPORT_EMAIL and VITE_STATUS_URL before building. The hosted demo is /app/demo/. Public theme follows system preferences.
