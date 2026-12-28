# Deployment and operations

Legal Lite supports three deployment layouts:

- **Local development:** direct Python and Next.js processes with SQLite and local file storage.
- **Single host:** Docker Compose with PostgreSQL/pgvector, a private volume, and optional Caddy HTTPS.
- **Vercel Services:** a private FastAPI service, PostgreSQL with pgvector, and private Vercel Blob storage.

## Contents

1. [Prerequisites](#prerequisites)
2. [Local Compose](#local-compose)
3. [Configuration](#configuration)
4. [Optional local models and embeddings](#optional-local-models-and-embeddings)
5. [Non-container PostgreSQL](#non-container-postgresql)
6. [Publish on one HTTPS host](#publish-on-one-https-host)
7. [Deploy on Vercel](#deploy-on-vercel)
8. [Optional cloud explanations](#optional-cloud-explanations)
9. [Operations and retention](#operations-and-retention)
10. [Troubleshooting](#troubleshooting)

## Prerequisites

- Docker Engine with a current Compose plugin for the Compose layouts.
- Python 3.12 and Node.js 22 or later for direct development.
- PostgreSQL 17 with the `vector` extension for Compose and hosted deployments. Direct SQLite development bootstraps its schema on startup.
- Tesseract with `eng` and `hin` language data for scanned-document OCR. The Compose backend image includes the required data.
- Static Noto fonts and a Pillow build with RAQM for bilingual PDF reports. The Compose backend image includes the default report fonts.
- A private Ollama endpoint and an installed instruction model for local model explanations, or `OLLAMA_ENABLED=false` to use deterministic fallbacks.

## Local Compose

From the repository root:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:3000/api/v1/capabilities
```

Open `http://localhost:3000` for the landing page, then choose **Try a sample**. **Open workspace** goes to `/workspace` for private uploads.

`WEB_PORT` changes the loopback port and its default allowed origins. If you set `FRONTEND_ORIGIN` explicitly, include the actual origin and port. PostgreSQL with pgvector is private. API startup applies Alembic migrations and seeds the legal corpus.

### Compose services

| Service | Purpose | Exposure |
|---|---|---|
| `db` | PostgreSQL 17 with pgvector | Private Docker network only |
| `backend` | FastAPI, migrations, extraction, analysis, and reports | Private Docker network only |
| `frontend` | Next.js landing page and same-origin API proxy | `127.0.0.1:${WEB_PORT:-3000}` |
| `ollama` | Optional local inference and embeddings (`models` profile) | Private Docker network only |
| `caddy` | HTTPS overlay with automatic certificates | Ports 80 and 443 when the overlay is enabled |

The backend image includes Tesseract English/Hindi data, static Noto fonts, and the default report dependencies. For direct development or a standalone Next.js server, `BACKEND_URL` is a server-side runtime variable and defaults to `http://127.0.0.1:8000`. Set `FRONTEND_ORIGIN` on the API when the browser uses a different origin.

## Configuration

Copy [`.env.example`](../.env.example) to `.env` for local use. Never commit real credentials.

| Variable group | Key settings | Notes |
|---|---|---|
| Runtime | `APP_ENV`, `SECURE_COOKIES`, `FRONTEND_ORIGIN` | Production requires secure cookies and explicit HTTPS origins. |
| Persistence | `DATABASE_URL`, `UPLOAD_DIR` | SQLite and local files by default; PostgreSQL and private Blob storage when hosted. |
| Limits | `MAX_UPLOAD_MB`, `MAX_DOCUMENT_PAGES`, `MAX_EXTRACTED_CHARS` | Hosted uploads are capped at 4 MiB by the Vercel function limit. |
| Sessions and jobs | `SESSION_HOURS`, `REPORT_HOURS`, `JOB_SLOTS` | Sessions and reports expire after 24 hours by default. |
| Extraction | `OCR_PROVIDER`, `TESSERACT_LANGUAGES`, `OCR_TIMEOUT_SECONDS`, `EXTRACTION_BUDGET_SECONDS` | OCR is optional; Compose includes English and Hindi data. |
| Local models | `OLLAMA_ENABLED`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_EMBEDDING_MODEL` | Defaults to a private Ollama endpoint and `qwen2.5:7b-instruct`. |
| Retrieval | `VECTOR_RETRIEVAL_ENABLED` | Keyword retrieval remains available when embeddings are absent. |
| Cloud route | `CLOUD_INFERENCE_ENABLED`, `CLOUD_PROVIDER_API_KEY`, `CLOUD_MODEL` | Disabled by default; requires explicit per-analysis consent. |
| Compose | `POSTGRES_PASSWORD`, `COMPOSE_DATABASE_URL`, `WEB_PORT`, `SITE_DOMAIN`, `COMPOSE_OLLAMA_URL` | Use a strong database password and keep the environment file readable only by its owner. |

## Non-container PostgreSQL

For a non-container PostgreSQL deployment, set `DATABASE_URL=postgresql+psycopg://…` and run `python -m alembic upgrade head` before starting the API. Ensure the migration role can enable the `vector` extension, or enable it with the database administrator before migrating.

## Optional local models and embeddings

```bash
docker compose --profile models up -d
docker compose --profile models exec ollama ollama pull qwen2.5:7b-instruct
docker compose --profile models exec ollama ollama pull bge-m3
docker compose exec backend python -m backend.app.cli embed-sources
docker compose exec backend python -m backend.app.cli retrieve 'कितने दिन का नोटिस?'
```

Use hardware suitable for the configured model and time budget. Override `OLLAMA_MODEL` to match the installed instruction model; the embedding model must return 1,024 dimensions for the current schema. The bundled Ollama service has no published port and disables Ollama cloud features.

For a separately managed server, set `COMPOSE_OLLAMA_URL` to a reachable **private** endpoint and disable its cloud routes as well. Never point this setting at a public inference service. Without the Ollama profile, set `OLLAMA_ENABLED=false` if the workspace should skip model requests. Keyword retrieval works without pgvector embeddings; after updating the corpus, rerun `embed-sources` to update vectors.

## Publish on one HTTPS host

1. Point a domain you control to the host and make TCP ports 80 and 443 reachable. Restrict other ports and limit host and container administration.
2. Set `SITE_DOMAIN` (host only, no scheme) and provide a strong `POSTGRES_PASSWORD`. Use a URL-safe random value or set a quoted `COMPOSE_DATABASE_URL` with correctly URL-encoded credentials matching the database. Do not use the example password. Keep the environment file owner-readable (`chmod 600 .env`) and out of version control. The database's first initialization sets its stored password; changing Compose environment values alone does not rotate it.
3. Start the HTTPS overlay. Include `--profile models` only if using the bundled Ollama service; otherwise keep Ollama disabled or configure a private external endpoint.

   ```bash
   docker compose -f compose.yaml -f infra/compose.https.yaml config --quiet
   docker compose -f compose.yaml -f infra/compose.https.yaml up --build -d
   docker compose -f compose.yaml -f infra/compose.https.yaml ps
   ```

4. The overlay removes the local frontend port and exposes only Caddy. Caddy serves the web UI and routes `/api/v1/` directly to the backend on the same origin, sets the HTTPS origin and secure cookies, and stores TLS data in persistent volumes. Keep API ports private: the overlay trusts forwarded IP headers from the private proxy network, and the API must not be reachable directly from the public internet. Login and registration throttling key on the client address: Caddy strips X-Legal-Lite-Client-IP and Uvicorn uses the client address observed by Caddy. The default localhost-bound Compose frontend ignores incoming forwarding headers and shares one rate-limit bucket. On Vercel Preview and Production only, Next.js accepts a single valid x-vercel-forwarded-for address from the platform ingress, strips forwarded headers, and writes the internal header; the API accepts it only in the hosted Vercel runtime from an internal peer. This depends on the backend remaining private via the service binding (no public rewrite); peer classification alone is not authentication. If platform metadata or an internal peer is unavailable, throttling falls back to the observed peer.

5. From outside the host, verify:

   - the HTTP-to-HTTPS redirect and certificate;
   - `/api/v1/capabilities` and the complete synthetic [demo flow](DEMO.md);
   - session-cookie flags and the unauthenticated `401` response;
   - that a second account cannot read private resources;
   - host port bindings and private Ollama reachability;
   - that no document text appears in logs.

`/health` and `/ready` are inside the API container and are not public Caddy routes. Readiness checks PostgreSQL, not model quality.

## Deploy on Vercel

1. Import the repository into a Vercel project with **Services** and **Fluid Compute** enabled. Use the repository root so Vercel reads `vercel.json` and builds both services. Vercel supplies the private `BACKEND_URL` binding; only the Next.js service has a public route.
2. Set `DATABASE_URL` to a persistent PostgreSQL connection string for a database that supports pgvector, using SSL for a managed connection. The role must be able to apply Alembic migrations and seed the corpus. If it cannot install extensions, have the database administrator enable `vector` first. The API migrates and seeds the database on startup.
3. Connect a **private** Vercel Blob store. Provide `BLOB_READ_WRITE_TOKEN`, or use `BLOB_STORE_ID` with Vercel OIDC enabled and authorized for that store.
4. Enable access to Vercel system environment variables. Preview and Production derive secure cookies and their Vercel-provided origins automatically. For custom domains or aliases not included automatically, set `FRONTEND_ORIGIN` to a comma-separated list of full HTTPS origins, such as `https://agreements.example.com`.
5. Deploy and check `/api/v1/capabilities` and the [synthetic workspace flow](DEMO.md) on the selected domain. The Next.js proxy forwards the edge-observed client address for per-client login throttling; the API ignores that header unless the direct peer is internal.

The hosted upload limit is 4 MiB or less. Vercel uses the deterministic fallback by default and its Python runtime does not bundle Tesseract. Use PDF with selectable text or DOCX there; use Compose when you need English/Hindi OCR or private Ollama. If you override the hosted extraction or model budget, keep it within 270 seconds.

### Preview isolation

Preview must use its own PostgreSQL database and private Blob store connected only to Preview. Never reuse production resources for preview deployments.

```bash
vercel integration add neon --environment preview
vercel storage create legal-lite-preview-files --type blob --access private
vercel storage connect legal-lite-preview-files --environment preview
```

Run `vercel storage status` and confirm that Preview and Production list different resources and environments. A preview deployment should have its own `DATABASE_URL`, `BLOB_READ_WRITE_TOKEN` or `BLOB_STORE_ID`, and Vercel system variables. Preview data is disposable, but it must still be isolated from production.

## Optional cloud explanations

Keep the cloud route disabled unless you have evaluated the provider terms and obtained the necessary user permission. Only `gemini` and `groq` are supported; direct OpenAI API calls are not. Configure `CLOUD_INFERENCE_ENABLED=true`, select `CLOUD_PROVIDER`, and set `CLOUD_PROVIDER_API_KEY` through your environment or secret manager. Leave `CLOUD_MODEL` blank to use the selected provider default, or set a model supported by that provider. Capabilities will then show the explicit per-analysis opt-in. Cloud quotas and pricing can change, so keep the route disabled to avoid cloud charges.

Redaction is allowlist-based, not a guarantee of anonymity; the provider only sees the surviving terms and metadata for the selected explanation request. Chat, translation, and model failures do not invoke the cloud route. Never use a live key in screenshots or tests, and do not include keys in image builds. Before enabling it for users, verify non-consent, consent, failure, and provider retention on the target setup.

## Operations and retention

- **Persistence:** back up the database and its matching private storage as a consistent pair. In Compose these are the `db-data` and `private-data` volumes. Protect backups with encryption and access controls, choose a backup expiry window, and test restoration. Do not use `docker compose down -v` unless deliberately disposing of all named volumes and data.
- **Deletion:** deleting a document removes access and cascades to its pages, analyses, chats, and reports. Filesystem cleanup is reconciled at startup. Private Blob cleanup is recorded in PostgreSQL and retried during later API activity if the provider is temporarily unavailable. Copies already downloaded, external-provider data, snapshots, and backups are outside this operation. Reports and sessions expire after 24 hours by default; physical cleanup runs periodically in Compose and on API activity on Vercel.
- **Recovery:** run one API worker on a Compose host. A restart marks unfinished jobs as failed. On Vercel, a cold start preserves jobs running in other instances; later API activity marks work stranded past the invocation window as interrupted so users can retry. Work runs in the API invocation, and rate and capacity limits are per instance. Track issues with request IDs, component health, and status codes.
- **Before real use:** review privacy, retention, and dependency licenses, including PDF tooling. Isolate untrusted file parsers for higher-risk traffic, add operational monitoring and account lifecycle policies, and complete the independent legal, Hindi, and deployment checks in [evaluation](EVALUATION.md).

## Troubleshooting

| Symptom | Check |
|---|---|
| Upload returns `413 FILE_TOO_LARGE` | Compare the file size with `MAX_UPLOAD_MB`; hosted deployments are limited to 4 MiB. |
| Browser requests return `401 AUTH_REQUIRED` | Confirm cookies are enabled, the site uses HTTPS in production, and `FRONTEND_ORIGIN` includes the browser origin. |
| `ORIGIN_NOT_ALLOWED` on sign-in or upload | Add the exact scheme, host, and port to `FRONTEND_ORIGIN`; wildcards and paths are rejected. |
| OCR is unavailable | Install Tesseract `eng` and `hin` data, or use the Compose backend image. |
| Explanations are marked unavailable or uncertain | Check the Ollama endpoint, model name, and timeout. Deterministic flags still work without a model. |
| Reports fail with `REPORT_FAILED` | Check the report font directory and the ReportLab dependencies. |
| PostgreSQL migration fails on `vector` | Enable pgvector as a database administrator before running Alembic. |
| Preview requests fail after a new deployment | Verify Preview has its own `DATABASE_URL` and Blob store; see [Preview isolation](#preview-isolation). |
