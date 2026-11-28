# Frontend

Next.js workspace for authenticated uploads, clause and page review, evidence-linked flags, chat, and report download. Run `npm ci` and `npm run dev`, then open `http://localhost:3000`. **Try a sample** uses bundled fictional data without the API. For private uploads, [start the API](../README.md#run-the-private-workspace-locally) and set `BACKEND_URL` before starting or building Next.js if the API is not on `http://127.0.0.1:8000`.

Same-origin calls are typed in [`lib/api.ts`](lib/api.ts). Only fictional samples belong in [`public/demo/`](public/demo/); private assets are served by authenticated API routes. Run `npm run lint`, `npm run check`, and `npm run build`. See the [browser tests](../docs/EVALUATION.md) and [demo recording instructions](../docs/DEMO.md).
