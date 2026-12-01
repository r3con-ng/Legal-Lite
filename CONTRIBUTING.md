# Contributing to Legal Lite

Thank you for improving Legal Lite. The project welcomes focused bug fixes, documentation improvements, tests, and well-scoped features that fit the current rental-agreement use case.

## Before you start

- Use fictional documents and synthetic data in code, tests, screenshots, and issue reports.
- Never commit real agreements, personal information, credentials, API keys, model weights, or private storage.
- Open an issue first for changes that affect the API contract, data model, privacy controls, or deployment topology.
- Report security issues privately as described in [SECURITY.md](SECURITY.md), not in a public issue.

## Development setup

Follow the [private workspace quick start](README.md#private-workspace) for a local Python and Next.js environment, or use [Docker Compose](README.md#docker-compose) for a PostgreSQL-backed stack. The [deployment guide](docs/DEPLOYMENT.md) covers HTTPS and hosted operation.

## Checks

Run the checks that match your change. From the project root:

```bash
python -m pip install -r backend/requirements-dev.txt
python -m ruff check backend tests sample_docs
python -m pytest -q
python -m sample_docs.evaluate
```

For the frontend:

```bash
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run check
npm --prefix frontend run build
```

Browser tests require the API and frontend to be running:

```bash
npm --prefix frontend run test:e2e
```

Optional PostgreSQL, OCR, embedding, and live-model checks are documented in the [evaluation guide](docs/EVALUATION.md). Use disposable databases and synthetic accounts for integration tests.

## Engineering guidelines

- Keep the API behavior documented in [`docs/API.md`](docs/API.md) when routes, fields, status codes, or authorization rules change.
- Add or update tests for behavior changes, especially upload validation, ownership checks, citation validation, and deletion.
- Use Alembic migrations for PostgreSQL schema changes and keep SQLite development startup working.
- Preserve the distinction between extracted text and the original document, and surface uncertainty rather than guessing.
- Do not log document contents, prompts, session tokens, or credentials.
- Keep changes focused. Separate refactors from behavior changes when practical.

## Pull requests

A good pull request:

1. Explains the user-visible problem and the chosen approach.
2. Lists the checks that were run.
3. Calls out privacy, security, migration, or deployment implications.
4. Includes documentation updates when setup, configuration, or behavior changes.
5. Uses only synthetic examples in screenshots and test output.

Maintainers may ask for a smaller scope or additional evidence before merging changes that affect legal content, model output, or production deployment.

## Roadmap

The project is an implemented, single-instance MVP. There is no delivery schedule. The highest-value areas for further work are:

- **Legal and language review:** independent Indian tenancy-law and fluent Hindi review, broader holdout evaluation, and verified source coverage.
- **Models and retrieval:** benchmark local instruction models and multilingual embeddings, and record model and corpus versions with evaluation results.
- **Document processing:** more OCR qualities, layouts, rotations, tables, and Hindi scans, with extraction provenance and uncertainty kept visible.
- **Operations:** clean-host recovery, HTTPS and backup drills, monitoring, account lifecycle, and abuse controls before multi-user deployment.

See the [evaluation guide](docs/EVALUATION.md) for current results and limitations.
