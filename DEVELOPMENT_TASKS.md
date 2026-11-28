# Development roadmap

Legal Lite is an implemented, single-instance MVP for understanding Indian rental agreements. The project includes a public landing page and offline sample, an authenticated document workspace, a FastAPI service, private file storage, and Docker Compose deployment files.

This roadmap describes areas where further validation or development would strengthen the project. It is not a delivery schedule or a claim that the listed work is complete.

## Current capabilities

- PDF and DOCX upload, extraction, clause segmentation, and page references
- English and Hindi explanations with deterministic review checks
- Evidence-linked attention flags and document-grounded questions
- Private reports and account-scoped document access
- SQLite for local development and PostgreSQL with pgvector for Compose deployments
- Local-first inference, with an optional consent-gated cloud explanation route
- Automated tests, synthetic evaluation fixtures, and an offline browser sample

See the [system architecture](ARCHITECTURE.md), [API specification](API_SPECIFICATION.md), and [evaluation report](docs/EVALUATION.md) for implementation details and measured results.

## Areas for further validation

### Legal and language review

- Obtain independent review from an Indian tenancy-law professional and a fluent Hindi reviewer.
- Evaluate on representative holdout agreements, including clauses with insufficient evidence to answer confidently.
- Expand legal-source coverage only with verified sources, jurisdiction metadata, and clear applicability limits.

### Models and retrieval

- Benchmark supported local instruction models for English and Hindi meaning preservation, evidence accuracy, and latency.
- Measure multilingual embedding relevance on reviewed queries before enabling vector retrieval for users.
- Keep model and corpus versions in evaluation records so results can be reproduced.

### Document processing

- Evaluate OCR on more scan qualities, page rotations, layouts, and Hindi text.
- Add reviewed examples for tables, unusual numbering, and long or poorly structured documents.
- Continue to surface extraction provenance and uncertainty alongside analysis results.

### Operations

- Validate container startup and recovery on a clean host.
- Exercise HTTPS deployment, backup and restoration, and retention procedures in the target environment.
- Add operational monitoring and review account lifecycle and abuse controls before a multi-user deployment.

## Engineering practices

- Keep API changes documented in [`API_SPECIFICATION.md`](API_SPECIFICATION.md).
- Use synthetic documents and fixtures in tests, examples, and recorded demos.
- Run the relevant Python and frontend checks described in the [evaluation guide](docs/EVALUATION.md).
- Do not commit credentials, private agreements, model weights, or personal data.
