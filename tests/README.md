# Test suite

The test suite covers document extraction, clause analysis, API workflows, authorization, privacy controls, and PostgreSQL integration. All committed document fixtures are fictional.

Install the development dependencies from the repository root with `python -m pip install -r backend/requirements-dev.txt`, then run the Python suite with `python -m pytest`. The [evaluation guide](../docs/EVALUATION.md) describes optional PostgreSQL, OCR, browser, and local-model checks.

New tests should use synthetic agreements and avoid logging document text, credentials, or personal data.
