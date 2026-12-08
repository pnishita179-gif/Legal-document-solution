# Legal Document Intelligence Solution — Architecture

## System overview

```mermaid
flowchart LR
  UI[React web app<br/>nginx :8080] -->|/api/v1 JWT| API[FastAPI API<br/>+ background jobs<br/>+ hourly scheduler]
  API --> PG[(PostgreSQL<br/>data + search index)]
  API --> FS[(File volume<br/>originals, never modified)]
  API -->|chat / embeddings| WX[IBM watsonx.ai]
```

Three containers: `postgres`, `api` and `frontend`.

* **API** validates input, enforces role and document-level access, and keeps business logic in `services/`, `comparison/` and `workflows/`. Route handlers stay thin.
* **Background jobs** (`services/jobs.py`) run on a thread inside the API process, so an upload returns immediately while the document is processed. If a restart cuts a job off, it is marked failed on startup and can be retried. A small scheduler runs contract reminders and overdue-review escalation every hour. Both are deduplicated, so repeats are harmless.
* **Search** (`services/vector_store.py`) stores each chunk's embedding on its database row. It filters chunks by the user's permissions first, then ranks them by cosine similarity. This handles thousands of documents without a separate vector database.
* **Files** (`services/storage.py`) are written once to disk (a Docker volume) and downloaded through short-lived signed links.
* **Local development** uses the same code, with SQLite instead of PostgreSQL.

Run the API as a single process (one uvicorn worker), because the background jobs and the scheduler live in that process. Scaling beyond one API instance would mean moving `jobs.py` onto a queue. Its functions are already isolated, so that change is contained.

## Processing pipeline (`services/processing.py`)

1. Validate the extension, magic bytes and size. For DOCX, check the ZIP: entry count, uncompressed size, compression ratio, path traversal and macros.
2. Store the original once on the file volume, record its SHA-256, and create the `document_files`, `agreement_versions` and `document_processing_jobs` rows.
3. Extract:
   * DOCX goes through direct OOXML parsing. PDF goes through PyMuPDF, with Tesseract OCR for image-only pages.
   * Stage changes are recorded on the job: `queued → extracting → ocr_processing → analyzing → completed | failed`.
4. Segment the text into clauses and sections. Clause references are stable (DOCX paragraph IDs `p-N`; PDF page numbers).
5. Store Word comments, threads and tracked changes. Comments that Word carried into a later file are linked rather than duplicated.
6. Classify the agreement and extract metadata. Each field stores its value, source text, clause reference, confidence and verification status. Missing fields are stored as `not_found`.
7. Chunk the text by clause, embed the chunks and index them with permission metadata (agreement, department, approval status, access level).
8. Run the configurable risk rules, then the AI risk pass (kept only when grounded). Compute the weighted 0–100 score with a breakdown.
9. Evaluate the checklist (missing-clause detection) and compare against the approved template.
10. Generate concise and detailed summaries.
11. Compare with the previous version and evaluate comment resolution across all versions.
12. Notify the owner and reviewer, and advance the workflow.

Failures are captured on the job, and **Retry** re-queues the same immutable file.

## OOXML parsing (`document_processing/ooxml.py`)

* Relationships are resolved from `_rels/.rels` and `word/_rels/document.xml.rels`, so non-standard part names still work.
* Parts processed: `document.xml`, `comments.xml`, `commentsExtended.xml` (reply threads via `paraIdParent`, resolved flag via `done`), `commentsIds.xml` (durable IDs) and `commentsExtensible.xml` (UTC dates).
* The body is walked in order through paragraphs, tables, content controls, hyperlinks, smart tags and `mc:AlternateContent`. Comment ranges are tracked across runs and paragraphs (`commentRangeStart/End`, `commentReference`).
* Revisions handled: `w:ins`, `w:del/w:delText`, `w:moveFrom/To`, `w:rPrChange` and `w:pPrChange`. Each text segment carries inserted and deleted flags, which produce **original** (all changes rejected) and **revised** (all accepted) text.
* Both transitional and strict namespaces are supported. Missing author, initials, date or resolved status is reported as `unknown_fields`, never guessed.
* XML is parsed with entities, DTDs and network access disabled, and any `DOCTYPE` or `ENTITY` is rejected.

## Comment resolution engine (`comparison/resolution.py`, `services/resolutions.py`)

The engine evaluates every root comment against every later processed version.

1. **Intent extraction** classifies the comment as `change_value` (from X to Y), `set_value`, `add_clause`, `introduce_term` (for example a liability cap), `remove`, `clarify` or `other`. It also records the topic and units.
2. **Clause mapping**: the origin clause comes from the comment anchor. It is aligned to the target version by heading, then semantic similarity, then category. `add_clause` searches the whole document.
3. **Deterministic evaluation** is decisive for measurable requests: periods and values, clause presence, and cap language. Modified-but-unverifiable cases become `Requires Verification`.
4. **History**: an `Addressed` result followed by a regression becomes `Reopened`.
5. **Conflicts**: open requests on the same topic with different requested values from different reviewers become a `FeedbackConflict`. The engine never picks a winner. People assign an owner, discuss, and record the agreed requirement.
6. **Statuses**: the AI status, the human status (override with a mandatory reason) and the Word-native status are stored separately. `resolution_history` records every change.
7. **LLM refinement** applies only to non-decisive cases, and only when the evidence quotes appear verbatim in the revised clause.

## Version comparison (`comparison/engine.py`)

1. Clause alignment uses exact headings first, then a blend of embedding cosine (55%), lexical ratio (30%) and category match (15%).
2. Moves are detected from changes in relative order. Renumbering is detected from reference changes.
3. Modified clauses get a word-level `difflib` diff.
4. Legal-meaning signals compare payment days, notice periods, money, percentages, caps, unlimited liability, indemnity direction, automatic renewal and jurisdiction. AI impact explanations are optional.
5. Risk deltas (new, resolved and changed) come from the findings stored for each version.

## Data model

There are 47 tables. Every table in the specification exists, plus `role_permissions`, `user_sessions`, `password_reset_tokens`, `checklist_results` and `feedback_conflicts`.

* Keys are UUIDs, and timestamps are timezone-aware.
* Uniqueness constraints include `(agreement_id, version_number)`, `(comment_id, evaluated_version_id)`, `(version_id, field_name)` and `(base_version_id, target_version_id)`.
* Original files and extracted content are never edited. Re-analysis regenerates the derived records, while human decisions are kept in the resolution and approval history.

## Security

* **Authentication**: JWT access tokens (30 minutes) and rotating refresh tokens backed by revocable `user_sessions`. A token-version bump revokes every session after a password or role change.
* **Passwords**: bcrypt hashing. The login endpoint is rate-limited.
* **Access control**: permissions are checked on every endpoint. Document-level filtering (all-agreements permission, department, owner or assignment) applies to lists, details, search, dashboard, calendar, reports and RAG.
* **Downloads**: short-lived links signed with HMAC. Every download and preview is audited.
* **Audit**: uploads, downloads, AI runs (metadata only), reviewer actions, overrides, approvals, permission and setting changes. Request logs contain method, path and timing only, and secret-like values are redacted.
* **Transport**: security headers are set, and HSTS is enabled outside development. TLS termination is expected at the ingress. Use an encrypted disk for the file volume in production.

## API

There are 113 operations under `/api/v1`, all with OpenAPI documentation at `/api/v1/docs`, and an exported copy is in [`openapi.json`](openapi.json). Errors use a single envelope: `{"error": {"code", "message", "details"}}`.
