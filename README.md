# Legal Lite

**Understand legal documents without needing legal language expertise.**

Legal Lite is a privacy-aware AI assistant that helps people understand Indian legal documents—starting with rental agreements—through plain-language explanations, Hindi translations, evidence-linked attention flags, and document-grounded Q&A.

> **Important:** Legal Lite provides legal information and document understanding, not legal advice. Its attention flags are prompts for review, not findings of illegality, enforceability, or legal validity. Consult a qualified lawyer for decisions.

## Problem

Contracts and government/legal documents often contain dense language, unfamiliar terms, and obligations that are difficult for everyday users to interpret. Users may overlook unclear conditions, missing details, or commercially unfavorable wording.

## Proposed solution

1. Upload a PDF or DOCX agreement.
2. Extract text while retaining page-level provenance.
3. Segment the document into clauses.
4. Explain clauses in plain English and Hindi.
5. Highlight potential ambiguity or commercial/legal concerns with the exact supporting clause.
6. Ask questions grounded in the uploaded document and curated legal sources.
7. Export a shareable PDF report.

## Initial scope

The hackathon MVP focuses on **Indian rental agreements**. The architecture is designed to extend later to other contracts and selected GST-related documents, but those are not MVP promises.

### MVP features

- PDF/DOCX upload with validation and private storage
- Page-aware text extraction and OCR fallback
- Clause segmentation and classification
- English/Hindi plain-language explanations
- Evidence-linked attention observations
- Document-specific Q&A with source references
- PDF report generation
- Local inference by default; cloud inference only after explicit consent
- A signed-out, offline sample with prepared answers and a bilingual report

## Architecture at a glance

```mermaid
flowchart LR
  U[User] --> FE[Next.js UI]
  FE --> API[FastAPI]
  API --> DP[Document pipeline]
  DP --> DB[(PostgreSQL + pgvector)]
  API --> AI[Model router]
  AI --> LOCAL[Local Ollama model]
  AI --> CLOUD[Optional cloud model]
  API --> RAG[Legal-source retrieval]
  RAG --> DB
  API --> REPORT[PDF report]
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the detailed design and [API_SPECIFICATION.md](API_SPECIFICATION.md) for endpoint contracts.

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind CSS, native dialog controls |
| Backend | Python, FastAPI, Pydantic |
| Database | SQLAlchemy, Alembic, PostgreSQL/pgvector; SQLite for development |
| PDF parsing | PyMuPDF |
| DOCX parsing | python-docx |
| OCR fallback | Tesseract (English and Hindi); optional PaddleOCR adapter |
| Local model runtime | Ollama with a configurable Qwen instruct model |
| Embeddings | BGE-M3 (1,024 dimensions); keyword fallback |
| Reports | ReportLab |
| Development | Docker Compose, GitHub |

## Repository layout

```text
Legal-Lite-/
├── frontend/                 # Next.js application
├── backend/                  # FastAPI application
├── docs/                     # Product and engineering documentation
├── infra/                    # Docker and deployment configuration
├── tests/                    # Integration and evaluation tests
├── sample_docs/              # Synthetic demo documents only
├── ARCHITECTURE.md
├── API_SPECIFICATION.md
├── DEVELOPMENT_TASKS.md
└── README.md
```

## Getting started

### Try the sample without an API or model

```bash
cd frontend
npm ci
npm run dev
```

Open the [project landing page](http://localhost:3000) and choose **Try a sample**. The agreement, clause comparisons, attention flags, three prepared chat questions, page previews, and report are bundled with the frontend. Nothing is uploaded for this path. Use Node.js 22 or later.

### Run the private workspace locally

Use Python 3.12, Node.js 22+, and static Noto Sans / Noto Sans Devanagari fonts. For scanned pages, install Tesseract with `eng` and `hin` language data. In the repository root:

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env     # only if .env does not already exist
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Run the frontend separately as above. The API creates the default SQLite database under `storage/`. Choose **Open workspace** or go to [http://localhost:3000/workspace](http://localhost:3000/workspace). Upload [`sample_docs/rental-agreement.pdf`](sample_docs/rental-agreement.pdf), register a private account, and choose **Analyze agreement**. The sun/moon button remembers your workspace appearance on this browser. API docs for development are at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

For explanations on agreements other than the prepared sample, start a **private** Ollama instance and pull `qwen2.5:7b-instruct` (or set `OLLAMA_MODEL` to another locally installed instruct model). If Ollama is off or returns unusable output, the workspace still shows the original, deterministic flags, and extractive answers with uncertainty; it does not pretend to simplify or translate arbitrary clauses offline.

### Run with PostgreSQL and pgvector

```bash
docker compose up --build -d
```

Open [http://localhost:3000](http://localhost:3000). To enable local models and embeddings, or deploy behind HTTPS, see the [deployment guide](docs/DEPLOYMENT.md). The Compose setup keeps PostgreSQL, the API, and Ollama off host ports. It is not a published demo URL.

### Verify

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pytest
python -m ruff check backend tests sample_docs
```

Run `npm run lint`, `npm run check`, and `npm run build` from `frontend/`. For browser and optional live-provider tests, reproducible fixtures, source verification, and evaluation results, see [docs](docs/README.md).

## Privacy and security principles

- Local model inference is the default.
- No cloud requests occur without consent for the specific analysis. Even then, only allowlisted terms are sent, not originals, amounts, IDs, or chat history. The surrounding terms may still reveal context.
- Never silently fall back from local to cloud inference.
- Keep uploaded documents private and enforce ownership on every document, analysis, chat, and report route.
- Do not log document contents, secrets, or personal data.
- Use synthetic agreements in demos and committed fixtures.
- Validate file type, signature, size, and page count.

## Legal-source policy

The corpus covers only a few central lease provisions. Its entries are overviews, not statutory quotations or determinations of applicable law. See [source verification and scope](docs/SOURCES.md).

## Team roles

- **Frontend lead:** upload flow, analysis workspace, risk panel, chat and report UI.
- **Backend lead:** FastAPI, persistence, authorization, upload and report APIs.
- **AI/ML lead:** model routing, prompts, embeddings, RAG and evaluation.
- **Document intelligence/integration lead:** parsing, OCR, legal-source ingestion, Docker and integration.

## Hackathon demo path

See the [demo walkthrough, screenshots, recording and presentation](docs/DEMO.md).

## Contributing

Keep pull requests focused, document API changes, add tests for new behavior, and never commit secrets or real private agreements. See [DEVELOPMENT_TASKS.md](DEVELOPMENT_TASKS.md).

## License

A license has not yet been selected. Until one is added, do not assume this repository grants permission to reuse or redistribute its contents.
