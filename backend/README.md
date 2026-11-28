# Backend

The FastAPI service handles private PDF and DOCX extraction, clause review, legal-source retrieval, document chat, and PDF reports. The [project setup guide](../README.md#run-the-private-workspace) covers local development; [Docker Compose](../docs/DEPLOYMENT.md#local-compose) is also supported.

The [API specification](../API_SPECIFICATION.md) documents routes and schemas. The [architecture guide](../ARCHITECTURE.md) describes background jobs and storage. Uploads and reports are stored outside public paths. The current in-process job coordination supports one API worker. [Tests and model evaluation](../docs/EVALUATION.md) use synthetic agreements.
