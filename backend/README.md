# Backend

FastAPI application for private PDF/DOCX extraction, clause review, legal-source retrieval, document chat, and PDF reports. Start it from the project root using the [local setup](../README.md#run-the-private-workspace-locally), or use [Compose](../docs/DEPLOYMENT.md).

See the [API contract](../API_SPECIFICATION.md) for routes and [architecture](../ARCHITECTURE.md) for jobs and storage. Keep uploads and reports outside public paths. Run one API worker unless you replace the in-process job coordination. [Tests and model evaluation](../docs/EVALUATION.md) use only synthetic agreements.
