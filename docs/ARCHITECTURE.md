# Legal Lite — System Architecture

- **Status:** Implemented, single-instance MVP. See [evaluation](EVALUATION.md) and [deployment checks](DEPLOYMENT.md).
- **Initial document type:** Indian rental agreements
- **Languages:** English and Hindi
- **Inference:** Local-first hybrid; cloud only with explicit consent

## Contents

1. [Goals and non-goals](#1-goals-and-non-goals)
2. [High-level architecture](#2-high-level-architecture)
3. [Technology choices](#3-technology-choices)
4. [Core services](#4-core-services)
5. [Hybrid model routing and privacy](#5-hybrid-model-routing-and-privacy)
6. [Clause and risk model](#6-clause-and-risk-model)
7. [Retrieval-augmented generation (RAG)](#7-retrieval-augmented-generation-rag)
8. [Data model](#8-data-model)
9. [Security and privacy controls](#9-security-and-privacy-controls)
10. [Deployment](#10-deployment)
11. [Evaluation and acceptance criteria](#11-evaluation-and-acceptance-criteria)
12. [Known limitations](#12-known-limitations)

## 1. Goals and non-goals

### Goals
- Explain legal-document wording in accessible language.
- Preserve the exact source text and page/section provenance.
- Identify potential ambiguity and commercial/legal concerns with evidence.
- Answer questions using the uploaded document and curated legal sources.
- Protect sensitive documents through private storage and local-first inference.
- Produce a traceable PDF report.

### Non-goals for the MVP
- Giving legal advice or predicting case outcomes.
- Certifying legality, validity, enforceability, or compliance.
- Replacing a lawyer, registrar, tax professional, or government portal.
- Supporting every Indian language or every document type.
- Fine-tuning a foundation model in the current MVP.
- Comparing versions, determining state-specific applicability, or guaranteeing analysis of arbitrary layouts and scans.

## 2. High-level architecture

```mermaid
flowchart TB
  USER[User] --> WEB[Next.js + TypeScript]
  WEB -->|Same-origin proxy / HTTPS in production| API[FastAPI]
  API --> AUTH[Authentication and authorization]
  API --> DOC[Document service]
  DOC --> STORE[(Private filesystem volume)]
  DOC --> PARSE[Parser and OCR pipeline]
  PARSE --> PAGES[(Document pages)]
  PAGES --> CLAUSE[Clause segmentation]
  CLAUSE --> ANALYSIS[Analysis orchestrator]
  ANALYSIS --> ROUTER[Model router]
  ROUTER --> LOCAL[Ollama local model]
  ROUTER -. allowlisted terms after explicit consent .-> CLOUD[Configured cloud provider]
  ANALYSIS --> RISK[Deterministic + AI observations]
  ANALYSIS --> RETRIEVE[RAG retrieval]
  RETRIEVE --> VECTORS[(PostgreSQL + pgvector)]
  ANALYSIS --> DB[(PostgreSQL)]
  API --> CHAT[Document-grounded chat]
  CHAT --> RETRIEVE
  CHAT --> LOCAL
  API --> REPORT[ReportLab PDF generator]
  REPORT --> STORE
```

## 3. Technology choices

| Concern | Baseline | Notes |
|---|---|---|
| Web UI | Next.js, TypeScript | Public project site and responsive document workspace |
| UI styling | Tailwind CSS, CSS, native dialog | Responsive layouts, semantic controls and keyboard focus |
| API | FastAPI, Pydantic | Typed request/response validation |
| Database | SQLAlchemy, Alembic, PostgreSQL | Metadata, users, analysis, chat; SQLite for development |
| Vector search | pgvector | Legal-source chunks and embeddings |
| PDF extraction | PyMuPDF | Page-level text and metadata |
| DOCX extraction | python-docx | Paragraphs and tables, with logical pages at explicit breaks |
| OCR | Tesseract (English/Hindi); opt-in PaddleOCR adapter | Fallback for scanned/low-text PDF pages |
| Local inference | Ollama with configurable Qwen instruct model | Structured generation; conservative offline fallback |
| Embeddings | BGE-M3 via Ollama | Optional 1,024-dimension vectors; English/Hindi keyword fallback |
| PDF report | ReportLab with HarfBuzz and Noto Sans | Private, expiring bilingual report |
| Runtime | Docker Compose with Caddy; Vercel Services | Private API, PostgreSQL and private file storage |

Parser, model, embedding, storage, and report providers use small interfaces so implementations can be replaced without changing API contracts.

## 4. Core services

### 4.1 Frontend
- Static public showcase at `/`, without API calls. `/workspace` is the document app; its light/dark preference is scoped to that route and separate from the session.
- Authentication and document list.
- Drag-and-drop upload with validation feedback and processing status.
- Document viewer with page navigation.
- Clause cards showing original text, explanation, category and page.
- English/Hindi language switch.
- Attention panel with evidence excerpt and suggested question.
- Document-specific chat with navigable citations.
- Report generation and authorized download.
- Signed-out sample at `/workspace?document=sample`, rendered from a bundled synthetic fixture. It works without the API or Ollama; its prepared chat is limited to three questions. Legacy `/?document=…` links redirect to the workspace.

Shared colors, typography, and controls live in `frontend/app/globals.css`; the landing page uses `frontend/app/landing.css`, and the review surfaces use `frontend/app/workspace/workspace.css`. The workspace theme is stored in a browser preference cookie scoped to `/workspace`, separate from the login session, and does not affect the landing page or PDF exports. Space Grotesk, Space Mono, Instrument Serif, and Noto Sans Devanagari are bundled locally through Fontsource; the application makes no remote font or artwork requests.

### 4.2 API and application layer
- Authenticate users and enforce resource ownership.
- Validate uploads and create processing jobs.
- Orchestrate parsing, analysis, chat and report workflows.
- Return stable, versioned response schemas.
- Avoid placing document contents in logs.

Upload extraction, analysis and report generation are in-process FastAPI background tasks. Their status lives in the database so the UI can poll and reload. A per-instance semaphore limits costly work. PostgreSQL row locks coordinate job submissions and document deletion. Compose uses one API worker and marks unfinished jobs `JOB_INTERRUPTED` on restart. Vercel can run multiple instances and marks jobs interrupted only after the invocation window has elapsed. Users can retry interrupted work.

### 4.3 Document pipeline
1. Validate extension, MIME type, file signature, size and PDF page count; bound DOCX expansion before parsing.
2. Store original bytes privately under a generated identifier. They are not served back as a downloadable original. PDF previews are authorized PNGs rendered with annotations disabled.
3. Extract PDF text page by page; extract DOCX paragraphs/tables.
4. Detect pages with insufficient native text.
5. Apply OCR only where needed; retain native and OCR data separately and expose OCR provenance and confidence.
6. Persist page text, extraction method, quality and page number.
7. Segment clauses while preserving exact extraction spans, Unicode offsets, and 1-based page references. Document layout and OCR can affect the stored text, so the extracted text is shown alongside rather than in place of the original agreement.

### 4.4 Analysis orchestrator
- Classify clauses into a controlled taxonomy.
- Generate structured English and Hindi explanations.
- Run deterministic checks for known ambiguity patterns.
- Ask the model for additional evidence-linked observations.
- Validate every clause ID and quoted excerpt against stored source text.
- Save model/provider, prompt version when used, options (including cloud consent), creation/completion time and fallback status.

## 5. Hybrid model routing and privacy

Local inference is the default. A cloud provider may be used only after a user explicitly opts in for that processing action.

```mermaid
flowchart TD
  Q[Analysis request] --> C{Explicit cloud consent?}
  C -->|No| L[Local model]
  C -->|Yes| P{User selects cloud route?}
  P -->|No| L
  P -->|Yes| R[Minimize and redact eligible content]
  R --> X[Cloud model]
  L --> V[Validate structured output]
  X --> V
```

- Local analysis uses scoped clause text, Pydantic/JSON schema, exact evidence checks and numeric checks. Unusable structured output is retried once. Disabled, exhausted or failing local models leave the original text, deterministic checks and explicitly unavailable explanations (except for known, authored sample passages).
- The cloud path must be enabled by the operator and selected/confirmed for each analysis. The request has languages, category, and allowlisted English terms from a short clause prefix. The rest is replaced or omitted. No raw files, account/document IDs, chat, or original amounts are intentionally sent; residual term patterns may still reveal context. Redaction is not a general PII detector. Cloud output is marked uncertain and used only for explanations, not observations.
- Chat and standalone translation never call the configured cloud provider. There is no automatic switch between providers. No model can execute tools or external actions from a prompt; prompt isolation and output checks still cannot guarantee semantic correctness.

## 6. Clause and risk model

Initial clause categories:
`rent`, `deposit`, `maintenance`, `termination`, `notice`, `penalty`, `renewal`, `liability`, `dispute_resolution`, `other`.

Attention categories:
- `legal_concern`
- `contractual_ambiguity`
- `commercial_concern`

Attention levels: `high`, `medium`, `low`.

Potential initial checks:
- Deposit refund deadline absent or unclear.
- Penalty amount or calculation unspecified.
- Termination notice period unclear.
- Liability wording unusually broad or undefined.
- Automatic renewal conditions unclear.
- Maintenance responsibilities not allocated.

Each observation must contain:
- observation ID and category/level;
- clause ID and page reference;
- exact supporting excerpt verified against source text;
- concise reason, uncertainty and suggested question;
- optional legal-source reference, only when retrieved and contextually relevant.

These are review prompts, not legal verdicts. A missing clause is an ambiguity to investigate, not automatically an illegal term.

## 7. Retrieval-augmented generation (RAG)

### Source policy
Only five provisions of the central Transfer of Property Act, 1882 are included. The overviews and PDF page ranges were checked against an [archived India Code snapshot](SOURCES.md). No state tenancy laws, stamp-duty schedules, court rulings, effective-date determinations, GST material, or general web search are included. Results are contextual background, not a determination of which law applies.

### Metadata per source/chunk
- source ID, title and canonical URL;
- publisher/authority;
- jurisdiction and document type;
- act/rule/section/provision identifier;
- act number, archive capture date, archived link and PDF pages;
- curated overview, English/Hindi keywords and embedding model tag when stored.

### Retrieval flow
1. Build a query from the user's question and relevant clause context.
2. Apply jurisdiction/document-type filters.
3. Match curated English/Hindi keywords. Chat can also query pgvector for the configured local embedding model, if it has been populated; the resulting similarity score is combined with keyword hits. Analysis observations currently use keyword retrieval. SQLite and unavailable embeddings fall back to keywords.
4. Return source chunks with stable IDs and provision metadata.
5. Pass only selected clauses and sources to the local model, with a previous same-session question for limited follow-ups.
6. Validate that returned citations refer to retrieved IDs with a verbatim quote. Model and deterministic citations refer to a page or a curated legal overview, not to an arbitrary URL or a legal conclusion.
7. If evidence is insufficient, say so rather than inventing an answer.

The MVP uses retrieval, constrained prompts, structured validation, and a small reviewed evaluation set instead of fine-tuning.

## 8. Data model

| Table | Important fields |
|---|---|
| users, auth_sessions | email, Argon2id password hash; hashed opaque session token with expiry |
| documents | id, owner_id, filename, kind, MIME, status, created_at, page count; file path is derived from id |
| document_pages | document_id, page_number, text, extraction method, quality, native/OCR text and confidence |
| analyses | id, document_id, status, model/provider, options, summary, timestamps |
| clauses | id, analysis_id, order, page range, category, original_text, offsets, explanations by language (JSON) |
| observations | id, clause_id, evidence and metadata (JSON) |
| legal_sources | id, title, url, publisher, jurisdiction, version_metadata |
| legal_chunks | id, source_id, content, keywords, embedding, embedding_model |
| chat_sessions | id, owner_id, document_id, created_at |
| chat_messages | id, session_id, role, content, citations, created_at |
| reports | id, analysis_id, status, created_at, expires_at; file path is derived from ids |
| pending_blob_deletions | object path or document prefix, next retry time |

Private records use UUIDs and cascading foreign keys; provision IDs are stable strings. Document deletion removes derived database records and stages file removal. Startup reconciles interrupted filesystem removals; Blob cleanup is retried from PostgreSQL during later API activity. There is no automatic document retention cutoff; sessions and report files expire.

## 9. Security and privacy controls

- Private filesystem volume or private Blob store; original files and report paths have no public URLs.
- Enforce owner checks for document, analysis, chat and report resources.
- Use HttpOnly, SameSite=Lax, host-only session cookies; require Secure cookies and HTTPS origins in production. Check browser origins on state changes, and use same-origin calls by default.
- Validate file signatures; do not trust filename or browser MIME alone.
- Set upload/page limits and processing timeouts.
- Sanitize filenames and use generated storage names.
- Protect secrets with environment variables; commit only `.env.example`.
- Avoid raw prompt/document logging.
- Provide document deletion with file and derived-data cleanup.
- Use synthetic documents in tests, screenshots and demos.
- Rate-limit expensive model and OCR operations and set no-store on API responses.
- Escape document text in UI; treat uploaded content as untrusted input.

## 10. Deployment

Local development works with direct SQLite/API processes or Docker Compose with PostgreSQL. The optional HTTPS overlay exposes only Caddy. Vercel Services uses a private binding from Next.js to FastAPI and persists files in private Blob storage. Preview and Production use separate PostgreSQL databases and private Blob stores, so preview uploads cannot read or modify production files. Ollama may run as a private Compose service or on a dedicated private host.

Required environment groups:
- database connection;
- private storage path/provider;
- session expiry and cookie settings;
- local model endpoint and model identifier;
- optional cloud provider key (only if enabled);
- CORS and allowed origins.

Database migrations run before the container API starts and at Vercel API startup. Basic health checks and request IDs are implemented. See the [deployment guide](DEPLOYMENT.md) for configuration and backups.

## 11. Evaluation and acceptance criteria

Measure on reviewed synthetic examples:
- page extraction and OCR quality;
- clause segmentation accuracy;
- explanation meaning preservation;
- Hindi terminology quality;
- risk observation precision;
- citation validity;
- retrieval relevance;
- safe insufficient-evidence behavior.

MVP acceptance:
- upload a synthetic rental agreement;
- display extracted clauses with page numbers;
- explain clauses in English and Hindi;
- show at least one verified evidence-linked observation;
- answer a document question with valid references;
- generate a downloadable report;
- demonstrate local-first inference and explicit cloud consent.

## 12. Known limitations

Scanned handwriting, poor scans, unusual formatting, ambiguous drafting and legal changes may reduce reliability. Always show uncertainty and source text. The system must not claim legal validity, legal compliance, or professional advice.

Reports, original bytes, and database records are not encrypted by the application at rest; use operator-managed disk/backup encryption and restricted host access. There is no verified production roll-out or independent legal/Hindi review. See the [evaluation checklist](EVALUATION.md) before any real document pilot.
