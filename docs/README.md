# Documentation

Legal Lite's documentation is organized by task. Start with the [project README](../README.md) for setup, then choose the guide that matches your work.

| Guide | Use it for |
|---|---|
| [Architecture](ARCHITECTURE.md) | System design, data flow, privacy boundaries, data model, and limitations |
| [API specification](API.md) | Routes, request and response shapes, errors, authorization, and acceptance tests |
| [Deployment and operations](DEPLOYMENT.md) | Local Compose, HTTPS, Vercel, configuration, backups, and retention |
| [Testing and evaluation](EVALUATION.md) | Test commands, synthetic results, optional PostgreSQL/OCR/model checks, and pilot criteria |
| [Legal sources](SOURCES.md) | Included provisions, verification status, and corpus maintenance |
| [Demo guide](DEMO.md) | A short walkthrough, sample document details, screenshots, and asset regeneration |

## Recommended reading order

- **New contributors:** [README](../README.md) → [Architecture](ARCHITECTURE.md) → [Testing and evaluation](EVALUATION.md) → [Contributing](../CONTRIBUTING.md)
- **API clients:** [API specification](API.md) → [Architecture](ARCHITECTURE.md#9-security-and-privacy-controls)
- **Operators:** [Deployment and operations](DEPLOYMENT.md) → [Security policy](../SECURITY.md) → [Evaluation limits](EVALUATION.md#before-a-real-document-pilot)
- **Demo presenters:** [Demo guide](DEMO.md) → [Legal sources](SOURCES.md)

## Documentation standards

- Use synthetic examples only. Never include real agreements, personal information, credentials, or private storage URLs.
- Update the API guide when routes, fields, status codes, or authorization rules change.
- Keep measured results tied to the commands, fixtures, and model or corpus versions that produced them.
- Distinguish document understanding from legal advice, and keep uncertainty visible.
