# Legal Lite Architecture — System Overview
1. Legal Lite helps users understand Indian rental agreements.
2. The responsive frontend uses Next.js, React, and TypeScript.
3. Same-origin requests connect the frontend to the FastAPI backend.
4. Pydantic validates requests; SQLAlchemy persists application records.
5. PostgreSQL is used in deployment, with SQLite for local development.
6. Alembic manages schema changes; user sessions protect private resources.
## Document Processing
7. Uploads are checked for type, signature, size, and page limits.
8. Original files are stored privately under generated identifiers.
9. PyMuPDF extracts PDF text; python-docx handles DOCX documents.
10. Tesseract OCR can recover text from scanned PDF pages.
11. Page text, extraction quality, and provenance are saved.
12. Clause segmentation preserves source text and page locations.
## Analysis and Delivery
13. Deterministic checks and model output produce clause analysis.
14. Ollama provides local inference; cloud use requires consent.
15. Curated legal sources support retrieval through PostgreSQL/pgvector.
16. Document chat grounds answers in passages and citations.
17. ReportLab creates private PDF reports from saved analysis.
