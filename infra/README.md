# Infrastructure

[`compose.https.yaml`](compose.https.yaml) overlays the root Compose configuration. [`Caddyfile`](Caddyfile) routes the web application and API on the same HTTPS origin, while [`start-api.sh`](start-api.sh) applies database migrations and starts the API worker. The [deployment guide](../docs/DEPLOYMENT.md) documents local and remote operation. PostgreSQL and Ollama are private services and are not published to the internet.
