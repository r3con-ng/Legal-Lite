# Run and deploy Legal Lite

Legal Lite runs locally with SQLite, on a single Docker Compose host with PostgreSQL and a private volume, or on Vercel Services with PostgreSQL and private Vercel Blob storage.

## Local Compose

Install Docker Engine and a current Compose plugin. From the repository root:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:3000/api/v1/capabilities
```

Open `http://localhost:3000` for the project landing page, then choose **Try a sample**. **Open workspace** goes to `/workspace` for private uploads. `WEB_PORT` changes the loopback port and its default allowed origins. If you set `FRONTEND_ORIGIN` explicitly, include the actual origin and port. PostgreSQL (with pgvector) is private. API startup applies Alembic migrations and seeds the legal corpus. The backend container includes Tesseract English/Hindi data, static Noto fonts, and the default report dependencies.

For direct development or a standalone Next.js server, `BACKEND_URL` is a server-side runtime variable. It defaults to `http://127.0.0.1:8000` locally. If the API runs elsewhere, set it when starting Next.js. Set `FRONTEND_ORIGIN` on the API when the browser uses a different origin.

## Optional: local models and embeddings

```bash
docker compose --profile models up -d
docker compose --profile models exec ollama ollama pull qwen2.5:7b-instruct
docker compose --profile models exec ollama ollama pull bge-m3
docker compose exec backend python -m backend.app.cli embed-sources
docker compose exec backend python -m backend.app.cli retrieve 'कितने दिन का नोटिस?'
```

Use hardware suitable for your configured model and time budget. Override `OLLAMA_MODEL` to match the installed instruct model; the embedding model must return 1,024 dimensions for the current schema. The optional Ollama service has no published port and disables Ollama cloud features. For a separately managed server, set `COMPOSE_OLLAMA_URL` to a reachable **private** endpoint and disable its cloud routes as well. Never point this setting at a public inference service. Without the Ollama profile, set `OLLAMA_ENABLED=false` if the local workspace should skip model requests. Keyword retrieval is available without pgvector embeddings; after updating the corpus, rerun `embed-sources` to update vectors.

For non-container PostgreSQL, set `DATABASE_URL=postgresql+psycopg://…` and run `python -m alembic upgrade head` before starting the API. Ensure the migration role can enable the `vector` extension, or enable it with the database administrator before migrating. Direct SQLite development bootstraps its schema on startup.

## Publish on one HTTPS host

1. Point a domain you control to the host and make TCP ports 80 and 443 reachable. Limit other ports and restrict host/container administration.
2. Set `SITE_DOMAIN` (host only, no scheme), and provide a strong `POSTGRES_PASSWORD`. Use a URL-safe random value or set a quoted `COMPOSE_DATABASE_URL` with correctly URL-encoded credentials matching the database. Do not use the example password. Keep the environment file owner-readable (`chmod 600 .env`) and out of version control. The database's first initialization sets its stored password; changing Compose env values alone does not rotate it.
3. Start the HTTPS overlay. Include `--profile models` in the up command only if using the bundled Ollama service; otherwise keep Ollama disabled or configure a private external endpoint.

   ```bash
   docker compose -f compose.yaml -f infra/compose.https.yaml config --quiet
   docker compose -f compose.yaml -f infra/compose.https.yaml up --build -d
   docker compose -f compose.yaml -f infra/compose.https.yaml ps
   ```

4. The overlay removes the local frontend port and exposes only Caddy. It serves the web UI and routes `/api/v1/` directly to the backend on the same origin. It sets the HTTPS origin and secure cookies. Keep API ports private: the overlay trusts forwarded IP headers from the private proxy network, and the API must not be reachable directly from the public internet. Use persistent Caddy volumes for TLS data.
5. From outside the host, verify the HTTP-to-HTTPS redirect, certificate, `/api/v1/capabilities`, session-cookie flags, and the entire synthetic [demo flow](DEMO.md). Check that an unauthenticated request and a second account cannot read private resources. Verify host port bindings, private Ollama reachability, and that no document text appears in logs. `/health` and `/ready` are inside the API container, not public Caddy routes. Readiness checks PostgreSQL, not model quality.

## Deploy on Vercel

1. Import the repository into a Vercel project with **Services** and **Fluid Compute** enabled. Use the repository root so Vercel reads `vercel.json` and builds both services. Vercel supplies the private `BACKEND_URL` binding; only the Next.js service has a public route.
2. Set `DATABASE_URL` to a persistent PostgreSQL connection string for a database that supports pgvector, using SSL for a managed connection. The role must be able to apply Alembic migrations and seed the corpus. If it cannot install extensions, have the database administrator enable `vector` first. The API migrates and seeds the database on startup.
3. Connect a **private** Vercel Blob store. Provide `BLOB_READ_WRITE_TOKEN`, or use `BLOB_STORE_ID` with Vercel OIDC enabled and authorized for that store. Preview must use its own PostgreSQL database and private Blob store connected only to Preview; do not reuse production resources. Create them with `--environment preview` (for example, `vercel integration add neon --environment preview` and `vercel storage connect <preview-store> --environment preview`). Run `vercel storage status` and confirm the Preview and Production rows list different resources and environments.
4. Enable access to Vercel system environment variables. Preview and Production use secure cookies and allow their Vercel-provided origins. For custom domains or aliases not included automatically, set `FRONTEND_ORIGIN` to a comma-separated list of full HTTPS origins, such as `https://agreements.example.com`.
5. Deploy and check `/api/v1/capabilities` and the [synthetic workspace flow](DEMO.md) on the selected domain. The hosted upload limit is 4 MiB (or less if configured). Vercel uses the deterministic fallback by default and its Python runtime does not bundle Tesseract. Use PDF with selectable text or DOCX there; use Compose when you need English/Hindi OCR or private Ollama. If you override the hosted extraction or model budget, keep it within 270 seconds.

## Optional OpenAI route

Keep disabled unless you have evaluated the provider terms and obtained the necessary user permission. Configure `CLOUD_INFERENCE_ENABLED=true` and set `CLOUD_PROVIDER_API_KEY` through your environment or secret manager, with a supported `CLOUD_MODEL` (default `gpt-4.1-mini`). Capabilities will then show the explicit per-analysis opt-in. Redaction is allowlist-based, not a guarantee of anonymity; OpenAI only sees the surviving terms and metadata for the selected explanation request. Chat, translation and model failures do not invoke it. Never use a live key in screenshots/tests or include it in image builds. Before enabling it for users, verify non-consent, consent, failure, and provider retention on the target setup.

## Operations and retention

- **Persistence:** back up the database and its matching private storage as a consistent pair. In Compose these are `db-data` and `private-data`. Protect backups with encryption and access controls, choose a backup expiry window, and test restoration. Do not use `docker compose down -v` unless deliberately disposing of all named volumes and data.
- **Deletion:** deleting a document removes access and cascades to its pages, analyses, chats and reports. Filesystem cleanup is reconciled at startup. Private Blob cleanup is recorded in PostgreSQL and retried during later API activity if the provider is temporarily unavailable. Copies already downloaded, external-provider data, snapshots and backups are outside this operation. Reports and sessions expire after 24 hours by default; physical cleanup runs periodically in Compose and on API activity on Vercel.
- **Recovery:** run one API worker on a Compose host. A restart marks unfinished jobs as failed. On Vercel, a cold start preserves jobs running in other instances; later API activity marks work stranded past the invocation window as interrupted so users can retry. Work runs in the API invocation, and rate and capacity limits are per instance. Track issues with request IDs, component health and status codes.
- **Before real use:** review privacy/retention and dependency licenses (including PDF tooling), isolate untrusted file parsers for higher-risk traffic, add operational monitoring and account lifecycle policies, and complete the independent legal, Hindi and deployment checks in [evaluation](EVALUATION.md).
