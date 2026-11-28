# Testing and evaluation

Use the fictional agreement or text you wrote for testing. Do not use private uploads, real names, or case files in test data or logs.

## Reproduce

From the project root, with the Python environment and system dependencies in the [README](../README.md#run-the-private-workspace-locally):

```bash
python -m pip install -r backend/requirements-dev.txt
python -m ruff check backend tests sample_docs
python -m pytest -q
python -m sample_docs.evaluate
```

- Add `TEST_POSTGRES_URL=postgresql+psycopg://…` for the integration test, using a **disposable** PostgreSQL database with pgvector available. The test applies migrations, seeds test embeddings and creates a fictional account. Do not point it at an application database.
- Install Tesseract `eng` and `hin` language data, DejaVu Sans, static Noto Sans Devanagari, and a Pillow build with RAQM to enable both real OCR tests. Check languages with `tesseract --list-langs`; set `TESSDATA_PREFIX` only for a nonstandard data directory.
- With the private FastAPI app and Next.js running, run `npx playwright install chromium` and `npm run test:e2e` from `frontend/`. Set `PLAYWRIGHT_BASE_URL` if the frontend isn't on `http://127.0.0.1:3000`. The live workspace test uses a fictional email and PDF. Disable Ollama for this repeatable fallback test.
- For live model checks, run a private Ollama with a downloaded model and set `OLLAMA_BASE_URL` and `OLLAMA_MODEL`. Run `python -m sample_docs.evaluate --ollama`. To repeat the six-case comparison, add `--model-case deposit-clear --model-case penalty-clear --model-case notice-open --model-case liability-clear --model-case renewal-clear --model-case repairs-clear`. Set `OLLAMA_TIMEOUT_SECONDS=30` for that comparison. The script emits the prompt version, synthetic outputs for manual review, and timings that include retries. Record the local model ID from `ollama list` as well; model tags can change.
- For real embeddings, pull `bge-m3`; set `EVAL_POSTGRES_URL` to a **disposable, migrated** pgvector database and run `python -m sample_docs.evaluate --vectors`. The script tests keyword, vector-only, and hybrid ranking separately (including whether unrelated queries return nothing). It embeds the public provisions and synthetic queries, and rolls back its database changes. See the [deployment guide](DEPLOYMENT.md#optional-local-models-and-embeddings) to persist embeddings for the workspace.

## Measured on synthetic development cases

| Check | Result | What was measured |
|---|---|---|
| Numbered clauses in the sample | 10/10 | Expected category, page and exact extraction span. The introduction is a separate section. |
| Authored English/Hindi explanations | 10/10 pairs retained numeric literals | As written or equivalent Devanagari digits; this check does not assess whether the numbers still attach to the correct conditions. |
| Deterministic review flags | 12 true positives, 6 true negatives, 0 false positives or negatives | Six rules on an unclear case, a clear case and a misleading-but-still-unclear case each. All flags on the sample refer to exact excerpts and the expected page. The fixtures were used to develop the rules. |
| Keyword legal retrieval | 10/10 expected at rank 1; 2/2 unrelated or out-of-scope queries returned no result | Five provisions, each with an English and a Hindi query. Fixtures cover the same narrow corpus used to design search. |
| Fallback Q&A | 10/10 | Six prepared English/Hindi cases plus unsupported questions and a question with statutory background. Checks qualification, expected clause, source ID, exact quote and page. |

The [fixtures](../tests/fixtures/evaluation.json), [authored sample](../backend/app/data/demo-agreement.json), and [evaluation script](../sample_docs/evaluate.py) are included. These are 50 synthetic regression cases, not an independently sampled accuracy benchmark. Retrieval rank is not applicability. A verbatim quote is not proof of entailment. The six rule patterns can miss unusual wording or flag a passage clarified elsewhere in a contract.

### Automated integration checks

- Python 3.12: 63 tests passed, including ownership and signed-out access, cookie/origin checks, file validation, deletion, extracted offsets, source retrieval, citation validation, inference/fallback routing, and private reports and expiry. Real Tesseract 5.5.4 tests exercised synthetic English and Hindi scans; rotated native, multicolumn, empty, corrupt, password-protected, and low-confidence cases were exercised too. Low-confidence marking uses a deterministic mocked score. This is not a handwriting or poor-scan accuracy assessment.
- PostgreSQL 17.9 / pgvector 0.8.2: migrations, production cookie flags, synthetic vector similarity, filtering, and the private review workflow passed. The vector integration test uses known **synthetic vectors**, so it cannot measure semantic relevance.
- Next.js production build, ESLint and TypeScript checks passed. Five Playwright tests passed on Chromium: landing and workspace navigation, the offline sample with API requests blocked, the private upload-to-delete workflow, mobile layout and file validation, and legacy links and theme persistence. The browser run had Ollama disabled.
- An automated axe scan reported no WCAG A/AA violations on the landing page, upload screen, dark Hindi review, dark chat, and dark sign-in dialog. The landing, upload, and sample routes had no horizontal overflow at 320, 390, and 768 px. These checks do not replace testing with assistive technology.
- The sample PDF was checked visually with its embedded Hindi font; copying Hindi text from the PDF is not reliable in all readers. Use the workspace text when that matters.
- OpenAI tests use an HTTP mock to check per-analysis consent, data minimization, failure behavior and that chat doesn't call that adapter. No live OpenAI request was made. Docker Compose configuration validation passed for both layouts; host checks are in [deployment](DEPLOYMENT.md).

### Real local models

Local CPU Ollama 0.40.18 ran `qwen2.5:0.5b` (Q4_K_M, model ID `a8b0c5157701`) on an AMD Ryzen 5 5500GT. Six selected clauses were tested with the `rental-v1` and `rental-v2` prompts, with model observations off. Neither run produced a bilingual result that passed format, exact quote, language and number checks (0/6 each). The observed medians were 28.6 and 12.6 seconds per clause, including retries; runs had different load and warm-up conditions, so this is not a controlled speed comparison. Rejected outputs left the original text and uncertainty visible; they were not shown as explanations. Do not use this model size for bilingual review. The 1.5B download stalled, and the default 7B model was not benchmarked here.

The Ollama `bge-m3` model download did not finish in this environment. Real BGE-M3 retrieval quality is not established by the pgvector integration test.

## Before a real-document pilot

Have an Indian tenancy lawyer and a fluent Hindi reviewer independently inspect the sample and a holdout set of representative texts, including examples where an answer is not supported. Record the model digest, prompt and corpus versions, language, OCR quality, and ratings; exclude private text from logs.

| Review | Pass condition |
|---|---|
| Meaning | Parties, required vs. optional actions, negation, triggers and exceptions match the original; amounts, currencies, units and deadlines remain attached to the right actions. |
| English and Hindi | Each is clear in its own language, preserves the meaning independently, and leaves unstated details unstated. An explanation that changes "after 7 days" to "within 7 days" fails even though the number matches. |
| Evidence and scope | Quotes and source pages resolve; the quoted text supports the claim. Statutory background is kept separate from what the agreement says, and review flags do not present legal verdicts. |

Report correct answers, justified abstentions and incorrect answers separately, split by English/Hindi, text/OCR and layout. Independent sign-off, holdout evaluation, live cloud validation if enabled, and deployment to a user-provided host are still pending.
