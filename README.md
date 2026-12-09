# Legal Lite

Legal Lite is a privacy-first document assistant for Indian rental agreements. It explains clauses in plain English and Hindi, highlights passages that may need attention, and answers questions with references to the uploaded document and a small, curated legal corpus.

**[Live demo](https://legal-lite-ng.vercel.app)** · **[Documentation](docs/README.md)**

> Legal Lite provides document understanding and general legal information, not legal advice. Attention flags are review prompts, not findings about legality, enforceability, or validity. Consult a qualified lawyer before making legal decisions.

![Legal Lite live dashboard](docs/demo/live-dashboard.png)

## Overview

The project pairs a Next.js workspace with a FastAPI service, private document storage, deterministic review checks, and optional local inference through Ollama. The public sample runs entirely in the browser, while the private workspace supports PDF and DOCX uploads, clause review, document-grounded chat, and PDF exports. Local development enables the Ollama path by default, but it requires a reachable private Ollama instance and an installed model. Hosted preview and production environments disable local inference by default; the hosted sample can run without a model.

The current scope is Indian rental agreements. The legal corpus covers a limited set of provisions from the Transfer of Property Act, 1882. It does not determine which laws apply to a particular tenancy or replace professional legal review.

## Features

- PDF and DOCX upload with validation and private storage
- Page-aware extraction, including OCR for supported scanned pages
- Clause classification with English and Hindi explanations
- Evidence-linked attention flags for ambiguity and review concerns
- Document-grounded questions with page and legal-source citations
- Private, expiring PDF reports
- Local Ollama inference in development; hosted deployments disable it by default. Deterministic rules and prepared fallbacks remain available when a model is disabled or unavailable
- An offline sample that works without an account, API, or model

## Quick start

### Browser-only sample

The landing page and prepared sample need only Node.js 22 or later:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) and choose **Try a sample**. The sample uses fictional data and prepared answers; nothing is uploaded.

### Private workspace

For API-backed uploads, use Python 3.12 and Node.js 22 or later. Tesseract with English and Hindi language data enables OCR for scanned documents. From the project root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
test -f .env || cp .env.example .env
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal, start the frontend:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000/workspace](http://localhost:3000/workspace), register an account, and upload [`sample_docs/rental-agreement.pdf`](sample_docs/rental-agreement.pdf). The API uses SQLite by default and creates its database and private files under `storage/`. Development API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Local model explanations require a private Ollama instance and an installed instruction model. The default is `qwen2.5:7b-instruct`; set `OLLAMA_MODEL` to match the model available locally. Without a usable model, the app keeps the source text and deterministic review flags and marks unsupported explanations as unavailable or uncertain.

### Docker Compose

With Docker Engine and the Compose plugin installed, run from the project root:

```bash
docker compose up --build -d
```

The web app is available at [http://localhost:3000](http://localhost:3000). Compose runs PostgreSQL with pgvector and keeps the database, API, and optional Ollama service off host ports. The Ollama service is available through the `models` profile:

```bash
docker compose --profile models up -d
```

See the [deployment guide](docs/DEPLOYMENT.md) for HTTPS, Vercel, backups, and operational guidance.

## Configuration

Copy [`.env.example`](.env.example) for local settings. The main groups are:

| Setting | Purpose |
|---|---|
| `DATABASE_URL`, `UPLOAD_DIR` | Persistence for metadata and private files |
| `MAX_UPLOAD_MB`, `MAX_DOCUMENT_PAGES` | Upload and extraction limits |
| `FRONTEND_ORIGIN`, `SECURE_COOKIES` | Browser origin checks and session cookie flags |
| `OLLAMA_*`, `MODEL_*` | Local inference and embedding configuration |
| `CLOUD_INFERENCE_ENABLED`, `CLOUD_PROVIDER_API_KEY` | Optional, consent-gated cloud explanations |

Do not commit real credentials. Production deployments require PostgreSQL with pgvector, secure cookies, explicit HTTPS origins, and private storage. Full configuration details are in the [deployment guide](docs/DEPLOYMENT.md).

## Technology

| Component | Technology |
|---|---|
| Web application | Next.js, TypeScript, React |
| API | Python, FastAPI, Pydantic |
| Persistence | SQLAlchemy, Alembic, PostgreSQL/pgvector; SQLite for local development |
| PDF and DOCX processing | PyMuPDF, python-docx, optional Tesseract OCR |
| Local inference | Ollama with a configurable instruction model |
| Reports | ReportLab with Noto fonts and HarfBuzz support |
| Deployment | Docker Compose with optional Caddy HTTPS, or Vercel Services |

## Repository layout

| Path | Contents |
|---|---|
| [`backend/`](backend/) | FastAPI application, migrations, background jobs, and storage adapters |
| [`frontend/`](frontend/) | Next.js landing page and private document workspace |
| [`docs/`](docs/) | Architecture, API, deployment, evaluation, source, and demo guides |
| [`infra/`](infra/) | Compose HTTPS overlay, Caddy configuration, and API startup script |
| [`sample_docs/`](sample_docs/) | Fictional rental agreement and synthetic evaluation scripts |
| [`tests/`](tests/) | Python integration, extraction, intelligence, and workflow tests |
| [`compose.yaml`](compose.yaml) | Local PostgreSQL, API, frontend, and optional Ollama services |
| [`vercel.json`](vercel.json) | Vercel Services configuration |

## Documentation

- [Documentation index](docs/README.md)
- [System architecture](docs/ARCHITECTURE.md)
- [API specification](docs/API.md)
- [Deployment and operations](docs/DEPLOYMENT.md)
- [AI providers and zero-cost modes](docs/AI_PROVIDERS.md)
- [Testing and evaluation](docs/EVALUATION.md)
- [Legal-source register](docs/SOURCES.md)
- [Demo walkthrough](docs/DEMO.md)

## Privacy and responsible use

Uploaded documents, extracted text, chats, and reports are private to their account. Local development enables the Ollama path by default, but it requires a reachable private instance and installed model. Hosted preview and production environments disable local inference by default and can run without a model. Cloud explanations are disabled unless the operator enables them and the user explicitly selects that route for an analysis; the cloud request sends only allowlisted terms, which can still reveal context. Chat and standalone translation do not use the cloud route.

Use synthetic documents for demos, tests, and screenshots. Do not include real agreements, personal information, credentials, or model weights in the repository. See the [architecture guide](docs/ARCHITECTURE.md) and [deployment guide](docs/DEPLOYMENT.md) for details, and report vulnerabilities according to [SECURITY.md](SECURITY.md).

## Contributing

Contributions should include focused changes, relevant tests, and documentation updates when behavior or API contracts change. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and current roadmap.

## License

This repository does not currently include a license. No reuse or redistribution rights are granted by the repository unless a license is added.

## AI-assisted development

AI tools are part of the development workflow for research, planning, implementation assistance, debugging, integration, and documentation. The project owner directs the work, evaluates suggestions, selects changes, and remains responsible for reviewing and validating the implementation. AI output is not treated as authoritative or automatically correct.

See [AI_WORKFLOW.md](AI_WORKFLOW.md) for the development disclosure and validation boundary. Feature behavior, test coverage, and known limitations remain governed by the documentation above; this disclosure does not imply that every feature is independently verified.
