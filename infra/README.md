# Infrastructure

[`compose.https.yaml`](compose.https.yaml) overlays the root Compose configuration; [`Caddyfile`](Caddyfile) routes the browser and API on the same HTTPS origin. [`start-api.sh`](start-api.sh) applies migrations and starts the single API worker. See [deployment and operations](../docs/DEPLOYMENT.md) for local and remote commands. Do not expose Ollama or PostgreSQL to the internet.
