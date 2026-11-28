# Frontend

Run `npm ci` and `npm run dev`, then open `http://localhost:3000`. The public landing page introduces the project without contacting the API. **Open workspace** goes to `/workspace` for private uploads, clause and page review, evidence-linked flags, chat, and report download. **Try a sample** opens `/workspace?document=sample`, which uses bundled fictional data without needing the API. For private uploads, [start the API](../README.md#run-the-private-workspace-locally) and set `BACKEND_URL` before starting or building Next.js if the API is not on `http://127.0.0.1:8000`.

Same-origin calls are typed in [`lib/api.ts`](lib/api.ts). Only fictional samples belong in [`public/demo/`](public/demo/); private assets are served by authenticated API routes. Run `npm run lint`, `npm run check`, and `npm run build`. See the [browser tests](../docs/EVALUATION.md) and [demo recording instructions](../docs/DEMO.md).

## Appearance

- Shared colors, typography, and controls: [`app/globals.css`](app/globals.css). The landing page uses [`app/landing.css`](app/landing.css); its illustration is drawn in HTML and CSS.
- Review surfaces and dark colors: [`app/workspace/workspace.css`](app/workspace/workspace.css). The theme switch uses a browser preference cookie scoped to `/workspace`, separate from the login session. It does not affect the landing page or PDF exports.
- Space Grotesk, Space Mono, Instrument Serif, and Noto Sans Devanagari use open font licenses and are bundled locally via Fontsource. There are no remote font or artwork requests.
