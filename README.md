# Legal Lite

**Understand legal documents without needing legal language expertise.**

**[Open the live demo](https://legal-lite-ng.vercel.app)**

Legal Lite is a privacy-aware document assistant for Indian rental agreements. It presents clauses in plain English and Hindi, highlights passages that may need attention, and answers questions with references to the uploaded document and a small, curated legal-source collection.

> Legal Lite provides document understanding and general legal information, not legal advice. Attention flags are review prompts; they are not findings about legality, enforceability, or validity. Consult a qualified lawyer before making legal decisions.

## Features

- PDF and DOCX upload with file validation and private storage
- Page-aware text extraction, with OCR for supported scanned pages
- Clause classification and English/Hindi explanations
- Evidence-linked attention flags for ambiguity and other review concerns
- Document-grounded questions with page and legal-source references
- Private PDF reports
- Local inference by default, with an optional cloud route requiring explicit consent
- An offline sample that works without an account, API, or model

The current scope is Indian rental agreements. The included legal corpus covers a limited set of provisions from the Transfer of Property Act, 1882. It does not determine which laws apply to a particular tenancy or replace professional legal review. See [legal sources and scope](docs/SOURCES.md) and [evaluation limits](docs/EVALUATION.md).

## Try the sample

The public landing page and prepared sample run without the API or a model. Use Node.js 22 or later:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) and choose **Try a sample**. The sample contains fictional data and prepared answers; nothing is uploaded.

## Run the private workspace

For local API-backed uploads, use Python 3.12 and Node.js 22 or later. Tesseract with English and Hindi language data enables OCR for scanned documents. From the project root:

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

Open [http://localhost:3000/workspace](http://localhost:3000/workspace), register a private account, and upload [`sample_docs/rental-agreement.pdf`](sample_docs/rental-agreement.pdf). The API uses SQLite by default and creates its database and private files under `storage/`. Development API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Local model explanations require a private Ollama instance and an installed instruct model. The default is `qwen2.5:7b-instruct`; configure `OLLAMA_MODEL` to match the model available locally. Without a usable model, the app retains the source text and deterministic review flags and marks unsupported explanations as unavailable or uncertain.

## Run with Docker Compose

With Docker Engine and Docker Compose installed, run from the project root:

```bash
docker compose up --build -d
```

The web app is available at [http://localhost:3000](http://localhost:3000). Compose runs PostgreSQL with pgvector and keeps the database, API, and optional Ollama service off host ports. The Ollama service is available through the `models` profile. See the deployment guide for [single-host HTTPS](docs/DEPLOYMENT.md#publish-on-one-https-host) or [Vercel](docs/DEPLOYMENT.md#deploy-on-vercel) setup.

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

## Project documentation

- [System architecture](ARCHITECTURE.md)
- [API specification](API_SPECIFICATION.md)
- [Development roadmap](DEVELOPMENT_TASKS.md)
- [Deployment and operations](docs/DEPLOYMENT.md)
- [Demo walkthrough and presentation](docs/DEMO.md)
- [Testing and evaluation](docs/EVALUATION.md)
- [Legal-source register](docs/SOURCES.md)

## Privacy and responsible use

Uploaded documents, extracted text, chats, and reports are private to their account. Local inference is the default. Cloud explanations are disabled unless enabled by the operator and explicitly selected for an analysis; the cloud route sends only allowlisted terms, which can still reveal context. Chat and standalone translation do not use the cloud route.

Use synthetic documents for demos and tests. Do not include real agreements, personal information, credentials, or model weights in the repository. See the [architecture](ARCHITECTURE.md) and [deployment guide](docs/DEPLOYMENT.md) for details.

## Contributing

Contributions should include focused changes, relevant tests, and documentation updates when behavior or API contracts change. The [development roadmap](DEVELOPMENT_TASKS.md) describes current scope and areas for further evaluation.

## License

This repository does not currently include a license. No reuse or redistribution rights are granted by the repository unless a license is added.
