# Run and deploy Legal Lite

This MVP is configured for one API process and a persistent database and private filesystem. Both Compose configurations and the Caddyfile passed validation. A native loopback test with Caddy's internal CA verified the HTTP redirect, HTTPS routing, secure cookies, an authenticated synthetic upload, and cross-account denial. It did not exercise containers or public certificate issuance. Docker daemon access was unavailable here; publishing still needs an approved host, domain, and deployment access.

## Local Compose

Install Docker Engine and a current Compose plugin. From the repository root:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:3000/api/v1/capabilities
```

Open `http://localhost:3000` for the project landing page, then choose **Try a sample**. **Open workspace** goes to `/workspace` for private uploads. The standard port binds to loopback only. If you change `WEB_PORT`, also change `FRONTEND_ORIGIN` to match, including the port. PostgreSQL (with pgvector) is private. API startup applies Alembic migrations and seeds the legal corpus. The backend container includes Tesseract English/Hindi data, static Noto fonts, and the default report dependencies. Verify the workflow with the fictional sample before using private documents.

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

### Optional OpenAI route

Keep disabled unless you have evaluated the provider terms and obtained the necessary user permission. Configure `CLOUD_INFERENCE_ENABLED=true` and set `CLOUD_PROVIDER_API_KEY` through your environment or secret manager, with a supported `CLOUD_MODEL` (default `gpt-4.1-mini`). Capabilities will then show the explicit per-analysis opt-in. Redaction is allowlist-based, not a guarantee of anonymity; OpenAI only sees the surviving terms and metadata for the selected explanation request. Chat, translation and model failures do not invoke it. Never use a live key in screenshots/tests or include it in image builds. Before enabling it for users, verify non-consent, consent, failure, and provider retention on the target setup.

## Operations and retention

- **Persistence:** back up PostgreSQL (`db-data`) and the matching private files (`private-data`) as a consistent pair with API writes paused. Protect backups with encryption and access controls, choose and document a backup expiry window, and test restoration. Treat files, database, originals, chat, and exported PDFs as sensitive. The application does not encrypt data at rest or offer secure erasure. Do not use `docker compose down -v` unless deliberately disposing of all named volumes and data.
- **Deletion:** documents and saved chats remain until their owner deletes the document. Deletion immediately removes access and removes the active original and derived files and database rows; a restart reconciles interrupted filesystem cleanup. Copies already downloaded by a user, external-provider data, storage snapshots and backups are outside this deletion operation. Reports and sessions expire after 24 hours by default; cleanup runs at startup and periodically (about every 15 minutes).
- **Recovery:** work is in-process; restart marks queued or processing work as failed so users can retry. Do not add API replicas or workers without replacing the in-memory limits and coordination. Track failures with request IDs, component health and status codes; keep request bodies, query logs and provider debug logs off.
- **Before real use:** review privacy/retention and dependency licenses (including PDF tooling), isolate untrusted file parsers for higher-risk traffic, add operational monitoring and account lifecycle policies, and complete the independent legal, Hindi and deployment checks in [evaluation](EVALUATION.md).
