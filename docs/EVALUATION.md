# Testing and evaluation

Legal Lite uses synthetic agreements, deterministic checks, and reviewed fixtures. Do not use private uploads, real names, or case files in tests, logs, screenshots, or recorded demos.

## Contents

1. [Reproduce the checks](#reproduce-the-checks)
2. [Test layout](#test-layout)
3. [Optional environments](#optional-environments)
4. [Measured results](#measured-results)
5. [Real local models](#real-local-models)
6. [Before a real-document pilot](#before-a-real-document-pilot)

## Reproduce the checks

From the project root, with the Python environment from the [private workspace quick start](../README.md#private-workspace):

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
npm --prefix frontend exec -- playwright install chromium
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3000 npm --prefix frontend run test:e2e
```

## Test layout

| File | Coverage |
|---|---|
| [`tests/test_extraction.py`](../tests/test_extraction.py) | PDF and DOCX extraction, page boundaries, OCR, encrypted or malformed files, and quality signals |
| [`tests/test_intelligence.py`](../tests/test_intelligence.py) | Clause classification, explanations, retrieval, citation validation, and fallback behavior |
| [`tests/test_workflow.py`](../tests/test_workflow.py) | Authentication, ownership, upload, analysis, chat, reports, deletion, and Blob cleanup |
| [`tests/test_cloud_fallback.py`](../tests/test_cloud_fallback.py) | Explicit cloud consent, missing provider configuration, and rules fallback after provider failure |
| [`tests/test_postgres.py`](../tests/test_postgres.py) | Migrations, pgvector retrieval, multi-instance startup and recovery, and late report writes |
| [`frontend/e2e/workspace.spec.ts`](../frontend/e2e/workspace.spec.ts) | Landing, offline sample, private workflow, session recovery, mobile layout, and theme persistence |

All committed document fixtures are fictional. The sample agreement and its expected clauses are described in the [demo guide](DEMO.md#sample-document).

## Optional environments

- **PostgreSQL:** set `TEST_POSTGRES_URL=postgresql+psycopg://…` to a **disposable** database with pgvector available. The test applies migrations, seeds test embeddings, and creates a fictional account. Never point it at an application database.
- **OCR:** install Tesseract `eng` and `hin` language data, DejaVu Sans, static Noto Sans Devanagari, and a Pillow build with RAQM. Check languages with `tesseract --list-langs`; set `TESSDATA_PREFIX` only for a nonstandard data directory.
- **Browser:** install Playwright Chromium and set `PLAYWRIGHT_BASE_URL` if the frontend is not on `http://127.0.0.1:3000`. Disable Ollama for the repeatable fallback test.
- **Live model:** run a private Ollama instance with a downloaded model and set `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. Run `python -m sample_docs.evaluate --ollama`. To repeat the six-case comparison, add `--model-case deposit-clear --model-case penalty-clear --model-case notice-open --model-case liability-clear --model-case renewal-clear --model-case repairs-clear` and set `OLLAMA_TIMEOUT_SECONDS=30`.
- **Embeddings:** pull `bge-m3` and set `EVAL_POSTGRES_URL` to a disposable, migrated pgvector database. Run `python -m sample_docs.evaluate --vectors` to compare keyword, vector-only, and hybrid ranking. The script rolls back its database changes. See [local models and embeddings](DEPLOYMENT.md#optional-local-models-and-embeddings) to persist workspace embeddings.

## Measured results

Last verified: **1 December 2026**. These are synthetic regression results, not an independently sampled accuracy benchmark.

| Check | Result | What was measured |
|---|---|---|
| Numbered clauses in the sample | 10/10 | Expected category, page, and exact extraction span. The introduction is a separate section. |
| Authored English/Hindi explanations | 10/10 pairs retained numeric literals | As written or equivalent Devanagari digits. This does not assess whether numbers stay attached to the correct conditions. |
| Deterministic review flags | 12 true positives, 6 true negatives, 0 false positives or negatives | Six rules on an unclear case, a clear case, and a misleading-but-still-unclear case. Fixtures were used to develop the rules. |
| Keyword legal retrieval | 10/10 expected at rank 1; 2/2 unrelated or out-of-scope queries returned no result | Five provisions, each with an English and a Hindi query, against the same narrow corpus used to design search. |
| Fallback Q&A | 10/10 | Six prepared English/Hindi cases plus unsupported questions and a question with statutory background. Checks qualification, expected clause, source ID, exact quote, and page. |

The [fixtures](../tests/fixtures/evaluation.json), [authored sample](../backend/app/data/demo-agreement.json), and [evaluation script](../sample_docs/evaluate.py) are included. These are 50 synthetic regression cases. Retrieval rank is not applicability, and a verbatim quote is not proof of entailment. The six rule patterns can miss unusual wording or flag a passage clarified elsewhere in a contract.

### Automated integration checks

- **Python:** 93 tests collected, 88 passed, 5 skipped (Tesseract and disposable-PostgreSQL extras) on Python 3.12, verified 4 December 2026 with `python -m pytest -q`. Coverage includes ownership and signed-out access, cookie and origin checks, file validation, deletion, extracted offsets, source retrieval, citation validation, inference and fallback routing, private reports, and expiry. Real Tesseract tests exercised synthetic English and Hindi scans; rotated native, multicolumn, empty, corrupt, password-protected, and low-confidence cases were also exercised. Low-confidence marking uses a deterministic mocked score and is not a handwriting or poor-scan accuracy assessment.
- **PostgreSQL:** migrations, production cookie flags, synthetic vector similarity, filtering, multi-instance startup, interrupted-job recovery, and the private review workflow passed on PostgreSQL 17 with pgvector. Vector integration tests use known synthetic vectors and therefore cannot measure semantic relevance.
- **Frontend:** the production build, ESLint, and TypeScript checks passed. Six Playwright tests passed on Chromium with Ollama disabled: landing and workspace navigation, the offline sample with API requests blocked, the private upload-to-delete workflow, live-session recovery and expiry, mobile layout and invalid files, and theme persistence.
- **Accessibility:** an automated axe scan reported no WCAG A/AA violations on the landing page, upload screen, dark Hindi review, dark chat, and dark sign-in dialog. The landing, upload, and sample routes had no horizontal overflow at 320, 390, and 768 px. These checks do not replace testing with assistive technology.
- **Reports and cloud:** the sample PDF was checked visually with its embedded Hindi font; copying Hindi text from the PDF is not reliable in all readers. Cloud tests use an HTTP mock to check per-analysis consent, data minimization, failure behavior, and that chat does not call the provider; the OpenAI-compatible request adapter for Gemini and Groq is exercised, not a live provider. No live cloud request was made.

## Real local models

Local CPU Ollama 0.40.18 ran `qwen2.5:0.5b` (Q4_K_M, model ID `a8b0c5157701`) on an AMD Ryzen 5 5500GT. Six selected clauses were tested with the `rental-v1` and `rental-v2` prompts, with model observations off. Neither run produced a bilingual result that passed format, exact quote, language, and number checks (0/6 each).

The observed medians were 28.6 and 12.6 seconds per clause, including retries; runs had different load and warm-up conditions, so this is not a controlled speed comparison. Rejected outputs left the original text and uncertainty visible instead of presenting them as explanations. Do not use this model size for bilingual review. The 1.5B download stalled, and the default 7B model was not benchmarked here.

The Ollama `bge-m3` model download did not finish in this environment. Real BGE-M3 retrieval quality is not established by the pgvector integration test.

## Before a real-document pilot

Have an Indian tenancy lawyer and a fluent Hindi reviewer independently inspect the sample and a holdout set of representative texts, including examples where an answer is not supported. Record the model digest, prompt and corpus versions, language, OCR quality, and ratings. Exclude private text from logs.

| Review | Pass condition |
|---|---|
| Meaning | Parties, required versus optional actions, negation, triggers, and exceptions match the original. Amounts, currencies, units, and deadlines remain attached to the right actions. |
| English and Hindi | Each language is clear, preserves the meaning independently, and leaves unstated details unstated. An explanation that changes “after 7 days” to “within 7 days” fails even though the number matches. |
| Evidence and scope | Quotes and source pages resolve, and the quoted text supports the claim. Statutory background stays separate from what the agreement says, and review flags do not present legal verdicts. |

Report correct answers, justified abstentions, and incorrect answers separately, split by language, extraction type, and layout. Independent sign-off, holdout evaluation, live cloud validation if enabled, and deployment to a user-provided host are still required.
