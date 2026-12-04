# Legal Lite — API Specification

- **Base path:** `/api/v1`
- **Format:** JSON over HTTPS; multipart upload for files
- **Status:** Implemented MVP. See [the Pydantic schemas](../backend/app/schemas.py), [the frontend types](../frontend/lib/api.ts), or `/docs` and `/openapi.json` on a development API instance. Production disables interactive API docs.

## Contents

1. [Conventions](#1-conventions)
2. [Authentication](#2-authentication)
3. [Documents](#3-documents)
4. [Analysis](#4-analysis)
5. [Risk observations](#5-risk-observations)
6. [Legal sources](#6-legal-sources)
7. [Document-grounded chat](#7-document-grounded-chat)
8. [Translation](#8-translation)
9. [Compare documents (post-MVP)](#9-compare-documents-post-mvp)
10. [Reports](#10-reports)
11. [Stable errors and authorization](#11-stable-errors-and-authorization)
12. [Acceptance tests](#12-acceptance-tests)

## 1. Conventions

- UUIDs identify users, documents, analyses, clauses, sessions and reports.
- Legal source IDs are stable strings, such as `in-tpa-1882-s106`.
- Timestamps use ISO 8601 UTC.
- Page numbers are 1-based.
- All document-owned resources require authentication and owner authorization.
- Large/slow operations return a resource ID and status for polling.
- Do not return storage keys or internal file paths.
- Responses include `X-Request-ID` and `Cache-Control: no-store`. Binary responses and `204` responses do not have JSON envelopes. Short response examples below show only `data`.

### Standard success envelope

```json
{
  "data": {},
  "meta": {
    "request_id": "uuid",
    "api_version": "v1"
  }
}
```

### Standard error envelope

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Check the required fields and try again.",
    "details": []
  },
  "meta": {
    "request_id": "uuid"
  }
}
```

HTTP status conventions: `200` success, `201` account created, `202` accepted, `204` success without a body, `400` malformed request, `401` authentication required or invalid, `403` forbidden, `404` not found, `409` temporary conflict or existing account, `413` too large, `415` unsupported media, `422` validation failure, `429` rate or job capacity exceeded, `500` unexpected error, `503` provider unavailable. `429` includes `Retry-After`.

## 2. Authentication

Use the `legal_lite_session` cookie issued on registration/login. It is host-only, HttpOnly, SameSite=Lax, and Secure in production. Passwords are hashed with Argon2id; only session token hashes are stored. There is no bearer-token flow. Mutating browser requests must originate from an explicitly configured site; CLI clients can send cookies without an `Origin` header.

| Method | Endpoint | Success |
|---|---|---|
| POST | `/auth/register` | `201` with `user_id`, `email`, `created_at`, and session cookie |
| POST | `/auth/login` | `200` with the same fields and a fresh session cookie |
| POST | `/auth/logout` | `204`; clears the cookie and revokes that session, if present |
| GET | `/auth/me` | `200` with current user, or `401 AUTH_REQUIRED` |
| GET | `/capabilities` | Public runtime upload limits and cloud availability |

Register/login JSON: `{"email":"renter@example.com","password":"synthetic-example-password"}`. Password length is 12–128 characters, email length at most 254. These routes are rate-limited. The capabilities response contains `max_upload_mb`, `max_document_pages`, `cloud_available`, and nullable `cloud_display_name`. `/health` and `/ready` are non-versioned API service probes, with plain JSON rather than envelopes. `/ready` checks database connectivity, not OCR or models.

## 3. Documents

### Upload
`POST /documents/upload`

Content type: `multipart/form-data`

Fields:
- `file`: PDF or DOCX.
- `language_hint`: optional `en` or `hi`.

Response: `202 Accepted`

```json
{
  "data": {
    "document_id": "uuid",
    "status": "uploaded",
    "filename": "rental-agreement.pdf"
  }
}
```

The default file cap is 20 MiB and the default page cap is 100. Format signature, MIME, and extension must agree (generic browser MIME types are also accepted); encrypted/malformed PDFs are rejected. DOCX pagination is logical and determined when it is extracted. Neither the original file nor a storage key is exposed publicly.

### List documents
`GET /documents?limit=20&cursor=...`

Returns `{"items": [...], "next_cursor": null}` (or the next cursor UUID), newest first. `limit` is 1–50, default 20; only the signed-in owner's documents and cursors are accepted.

### Get document
`GET /documents/{document_id}`

Returns `document_id`, `filename`, `status`, `kind`, `mime_type`, `size_bytes`, `page_count`, `language_hint`, `created_at`, `latest_analysis_id`, and `error_code`. Poll while status is `uploaded` or `processing`; a successful extraction becomes `ready`, a failure becomes `failed`. Some fields start as `null`. See `error_code` for terminal failures, such as `NO_READABLE_TEXT`, `PAGE_LIMIT_EXCEEDED`, `EXTRACTION_TIMEOUT`, `EXTRACTED_TEXT_LIMIT`, `EXTRACTION_FAILED`, or `JOB_INTERRUPTED`.

### Get extracted pages
`GET /documents/{document_id}/pages`

Optional query: `page=1`. The response data is always an array. The extraction methods are `native_pdf`, `ocr`, `docx`, and `no_text`; quality is `good`, `low`, or `empty`. OCR-derived text should be checked even if marked `good`. The stored confidence is an engine-specific score, not a correctness probability.

Page item:
```json
{
  "page_number": 1,
  "text": "Extracted page text...",
  "extraction_method": "native_pdf",
  "quality": "good",
  "ocr_confidence": null
}
```

`GET /documents/{document_id}/pages/{page}/preview` returns a private PNG of a PDF page or `404` if unavailable for that document/page. DOCX has a text-only viewer.

### Delete
`DELETE /documents/{document_id}`

Returns `204` after revoking access and deleting the document and its derived database records. File cleanup is attempted immediately; interrupted filesystem cleanup is reconciled on restart, and failed Blob cleanup is retried during subsequent API activity. See [Deployment](DEPLOYMENT.md) for storage and backup behavior.

## 4. Analysis

### Start analysis
`POST /documents/{document_id}/analyze`

Request:
```json
{
  "languages": ["en", "hi"],
  "include_risk_observations": true,
  "inference": {
    "provider": "local",
    "cloud_consent": false
  }
}
```

An empty JSON object uses these defaults. Languages must be unique, with one or both values. The document must be `ready`. The cloud route requires literal `cloud_consent: true` and a configured provider; there is no automatic cloud fallback. Cloud processing receives only allowlisted terms; explanations from that route are marked uncertain. An equivalent in-flight request may return its existing analysis ID; a request with different options while one is queued or processing returns `409 ANALYSIS_NOT_READY`.

Response: `202 Accepted`
```json
{
  "data": {
    "analysis_id": "uuid",
    "status": "queued"
  }
}
```

### Get analysis
`GET /analyses/{analysis_id}`

Possible statuses: `queued`, `processing`, `completed`, `failed`.

Poll until `completed` or `failed`. The metadata contains `document_id`, `created_at`, `completed_at`, `options`, `model_provider` (`local`, `cloud`, `fallback`, or `null`), `model_name`, `used_fallback`, `summary` (language-keyed or `null`), `clause_ids`, `observations`, `legal_source_ids`, and `error_code`. Examples of terminal errors include `MODEL_UNAVAILABLE` (cloud transport failure), `ANALYSIS_FAILED`, and `JOB_INTERRUPTED`. A local model failure typically returns completed results with flagged fallback explanations, not a failed job.

### Get clauses
`GET /analyses/{analysis_id}/clauses`

Returns an ordered list for a completed analysis. `offset_start` and `offset_end` are zero-based Unicode code-point indices into page texts joined by `\n\n`; the end is exclusive. `original_text` is the exact stored extracted slice, not a byte-for-byte reproduction of PDF encoding or a guarantee of OCR accuracy. Example:
```json
{
  "clause_id": "uuid",
  "position": 3,
  "title": "Security deposit",
  "category": "deposit",
  "page_start": 2,
  "page_end": 2,
  "offset_start": 321,
  "offset_end": 347,
  "original_text": "The tenant pays a deposit.",
  "explanations": {
    "en": {
      "plain_language": "The tenant has to pay a deposit.",
      "key_points": [],
      "uncertain": false
    },
    "hi": {
      "plain_language": "किरायेदार को जमा राशि देनी है।",
      "key_points": [],
      "uncertain": false
    }
  }
}
```

Categories: `rent`, `deposit`, `maintenance`, `termination`, `notice`, `penalty`, `renewal`, `liability`, `dispute_resolution`, `other`.

## 5. Risk observations

`GET /analyses/{analysis_id}/observations`

Returns a list for a completed analysis; these observations are also present in the analysis metadata. Example:
```json
{
  "observation_id": "uuid",
  "clause_id": "uuid",
  "page_number": 2,
  "category": "contractual_ambiguity",
  "level": "medium",
  "title": "Deposit refund timing is unclear",
  "reason": "The clause does not specify a refund deadline.",
  "supporting_excerpt": "The tenant pays a deposit.",
  "suggested_question": "Can the agreement specify a refund deadline?",
  "legal_source_ids": [],
  "confidence": "moderate",
  "origin": "rule"
}
```

Categories: `legal_concern`, `contractual_ambiguity`, `commercial_concern`. Levels: `high`, `medium`, `low`. Confidence: `high`, `moderate`, `low` (not a probability). Origin: `rule` or `model`. Every observation cites an existing clause and exact excerpt from the stored extraction. These are review prompts, not legal conclusions.

## 6. Legal sources

`GET /legal-sources/{source_id}`

Public endpoint. Returns `source_id`, `title`, `publisher`, `url`, `jurisdiction`, `document_type`, `provision`, `version_metadata`, and `overview`. The current metadata includes the act number, PDF pages, and a verified archive URL and capture date (not an effective date). The curated text is background, not a statutory quotation. See the [source register](SOURCES.md).

## 7. Document-grounded chat

`POST /documents/{document_id}/chat`

Request:
```json
{
  "session_id": null,
  "analysis_id": null,
  "message": "When is my deposit returned?",
  "language": "en"
}
```

Messages are trimmed and must be 2–2,000 characters. With no session ID, a new conversation uses the supplied completed analysis or the latest completed one for the document. An existing session is bound to its original analysis. Chat always uses local inference or a conservative extractive fallback, never the cloud.

Example response:
```json
{
  "data": {
    "session_id": "uuid",
    "message_id": "uuid",
    "analysis_id": "uuid",
    "answer": "The clause does not give a refund deadline.",
    "insufficient_evidence": true,
    "citations": [
      {
        "type": "document_clause",
        "clause_id": "uuid",
        "page_number": 1,
        "source_id": null,
        "excerpt": "..."
      }
    ]
  }
}
```

Citations of type `legal_source` have a string `source_id` and null `clause_id`/`page_number`. Their excerpt is from the curated overview. Citations are validated against the current document and retrieved source records, not inferred applicability of the law.

- `GET /documents/{document_id}/chat?analysis_id=...` lists up to 40 sessions, newest last activity first. Items contain `session_id`, `analysis_id`, `created_at`, and `updated_at`.
- `GET /documents/{document_id}/chat/{session_id}` returns the session and up to its latest 200 messages in chronological order. Items have `message_id`, `role`, `content`, `created_at`, `insufficient_evidence`, and `citations`.

## 8. Translation

`POST /translate`

Request:
```json
{
  "text": "The original clause text",
  "source_language": "en",
  "target_language": "hi",
  "context": "rental_agreement"
}
```

Requires authentication and a working local model. `text` is capped at 8,000 characters, and languages must be distinct. Returns `translated_text` and `uncertain` (currently always `true` because translation needs review), or `503 MODEL_UNAVAILABLE`. This endpoint does not persist translation text.

## 9. Compare documents (post-MVP)

Document comparison is intentionally not implemented in the MVP.

## 10. Reports

### Generate report
`POST /analyses/{analysis_id}/reports`

Returns `202 Accepted` with `report_id`, `status`, `expires_at`, and `error_code`. Only completed analyses can be exported. A valid existing report for the analysis may be reused.

### Poll report

`GET /reports/{report_id}` returns the same fields. Poll until `completed` or `failed`. `REPORT_FAILED` can indicate missing report fonts. Expired IDs return `404`.

### Download report
`GET /reports/{report_id}/download`

Returns `application/pdf` with attachment disposition. Authenticated owner access is required; there is no public or signed download URL. Reports expire after 24 hours by default.

Report sections: document metadata, plain-language summary, clauses and explanations, attention observations, supporting excerpts, page references, legal-source references, generated date and disclaimer.

## 11. Stable errors and authorization

- Every document endpoint verifies document ownership.
- Every analysis endpoint verifies ownership through its document.
- Every chat session is scoped to its owner and document.
- Every report download checks ownership and expiry.
- Never trust a user-supplied owner ID.
- `NOT_FOUND` is used for a missing, expired, or another owner's resource; `AUTH_REQUIRED` is used for signed-out access to private endpoints.

Check `error.code`, not localized or display text. Synchronous error codes are registered in [`web.py`](../backend/app/web.py); job `error_code` values are mapped to user messages in [`frontend/lib/api.ts`](../frontend/lib/api.ts). Examples:

| Condition | Codes |
|---|---|
| Registration/authentication | `AUTH_REQUIRED`, `INVALID_CREDENTIALS`, `ACCOUNT_EXISTS`, `ORIGIN_NOT_ALLOWED` |
| Request limits | `FILE_TOO_LARGE`, `REQUEST_TOO_LARGE`, `INVALID_REQUEST` |
| Upload rejection | `FILE_TOO_LARGE`, `UNSUPPORTED_FILE`, `EMPTY_FILE`, `ENCRYPTED_PDF`, `INVALID_PDF`, `INVALID_DOCX`, `DOCX_EXPANSION_LIMIT`, `PAGE_LIMIT_EXCEEDED` |
| Poll or retry | `DOCUMENT_NOT_READY`, `ANALYSIS_NOT_READY`, `REPORT_NOT_READY`, `RATE_LIMITED` |
| Inference | `CLOUD_CONSENT_REQUIRED`, `CLOUD_UNAVAILABLE`, `MODEL_UNAVAILABLE` |
| Job `error_code` | `NO_READABLE_TEXT`, `EXTRACTION_FAILED`, `ANALYSIS_FAILED`, `REPORT_FAILED`, `MODEL_UNAVAILABLE`, `JOB_INTERRUPTED`, `INVALID_PDF`, `INVALID_DOCX`, `PAGE_LIMIT_EXCEEDED`, `EXTRACTED_TEXT_LIMIT`, `EXTRACTION_TIMEOUT` |
| Preview and unexpected errors | `PREVIEW_UNAVAILABLE`, `INTERNAL_ERROR` |

## 12. Acceptance tests

1. Valid PDF upload returns a document ID and an `uploaded` status; the document can then be polled.
2. Unsupported and oversized uploads are rejected.
3. Extracted page numbers are 1-based and stable.
4. Clause original text exactly matches the stored extraction span.
5. Invalid model category/level values are rejected.
6. Observation excerpt must exist in its referenced clause.
7. Cloud provider is never called without explicit consent.
8. Local provider failure never silently invokes cloud.
9. Chat citations must refer to the selected document or retrieved legal source.
10. Cross-user access to documents, analyses, chats and reports is rejected.
11. Deleted documents and derived resources cannot be retrieved.
12. Report downloads require authorization.

See [evaluation and test commands](EVALUATION.md).
