# Implementation checklist

Legend:
* ✅ **Tested**: implemented and covered by automated tests or verified by running the app.
* 🟡 **Implemented, not verified here**: the code exists, but this environment could not exercise it (no credentials or no Docker daemon).
* 🟠 **Partial**: works, with the limitation stated.
* ⬜ **Pending**: not implemented.

Verification environment: Windows 10, Python 3.11, Node 20, SQLite, local storage, in-process jobs. Docker Desktop was not running, Tesseract was not installed, and no watsonx.ai credentials were available.

## Simplification (latest change)

| Change | Status | Notes |
|---|---|---|
| Sidebar reduced from 21 entries to 10, in three groups; related pages grouped behind tabs | ✅ | Playwright. Old URLs redirect to the new pages |
| Workspace reduced from 12 tabs to 6 | ✅ | Playwright |
| Plain-English page titles and descriptions | ✅ | |
| Docker reduced from 9 services to 3; 9 unused or replaceable Python packages removed | ✅ | pytest. `docker compose config` validates |
| Real secrets moved out of `.env.example` into the git-ignored `.env` | ✅ | |
| Database password may contain special characters such as `@` | ✅ | The URL is built with escaping |

## Platform

| Feature | Status | Notes |
|---|---|---|
| Monorepo structure, FastAPI, React/TS/Vite/Tailwind | ✅ | `tsc` and `vite build` pass |
| PostgreSQL schema (47 tables) and Alembic migration | 🟠 | Migration applied and seeded on SQLite. Circular FKs are added after table creation for PostgreSQL. Not yet run against PostgreSQL here |
| Docker Compose: three containers (Postgres, API, web app) | 🟡 | `docker compose config` validates. Images not built here (no daemon). Simplified from 9 services: Redis, Celery worker and beat, MinIO and Milvus were removed |
| Environment configuration and `.env.example` | ✅ | |
| OpenAPI documentation | ✅ | `/api/v1/docs`, exported to `docs/openapi.json` (113 operations) |
| Consistent error envelope, validation and pagination | ✅ | |

## Authentication and authorisation

| Feature | Status | Notes |
|---|---|---|
| Login, logout, JWT access and refresh with rotation, session list, sign out everywhere | ✅ | pytest |
| Password reset (token, expiry) and change password | ✅ | Email requires SMTP. In development the link is returned when SMTP is absent |
| 7 roles, 25 permissions, role permission editor | ✅ | |
| Backend permission enforcement and document-level and department access | ✅ | pytest: 403 on access to other departments, filtered lists and RAG |
| Frontend route and action gating | ✅ | Playwright |
| Rate limiting | ✅ | In-memory, which suits the single-API-process deployment |

## Documents

| Feature | Status | Notes |
|---|---|---|
| Drag-and-drop multi-upload, new agreement or revision, metadata form | ✅ | Playwright |
| Validation (type, magic bytes, size, macros) and ZIP-bomb and path-traversal protection | ✅ | pytest |
| Immutable original storage with SHA-256 | ✅ | File volume, signed download links |
| Background processing with stage progress, failure and retry | ✅ | Runs inside the API. Jobs interrupted by a restart are marked failed and can be retried (pytest) |
| DOCX structure, tables and headings | ✅ | |
| PDF text extraction with page references | ✅ | |
| Scanned PDF OCR (Tesseract) | 🟡 | OCR code path not run (Tesseract absent). The explicit failure-and-retry path is verified. The Docker image installs Tesseract |
| Word comments: ID, author, initials, date, text, referenced text, paragraph, clause | ✅ | pytest |
| Comments spanning multiple runs and paragraphs, in tables, point comments, orphaned (deleted anchor) | ✅ | pytest |
| Reply threads, Word resolved flag, durable IDs, UTC dates | ✅ | pytest |
| Missing metadata marked as unknown, and parts absent (no commentsExtended) | ✅ | pytest |
| Strict OOXML namespace | ✅ | pytest |
| Track Changes: ins, del, delText, moveFrom/To, rPrChange, pPrChange | ✅ | pytest |
| Original and revised text representations | ✅ | |
| Accepted revisions no longer present are not invented | ✅ | pytest |
| Safe XML (no DTD or entities) | ✅ | pytest |
| PDF page numbers | ✅ | DOCX uses paragraph and clause references by design (no rendered page mapping) |

## Review workspace (UI)

| Feature | Status | Notes |
|---|---|---|
| Three-panel workspace: 6 tabs, each with up to two views (12 views in total) | ✅ | Playwright |
| Outline and clause navigation, version selector, in-document search, page navigation | ✅ | |
| Structured DOCX viewer with insertion and deletion styling, comment anchors, risk annotations, zoom, full screen | ✅ | |
| PDF.js rendering of the original PDF | ✅ | |
| Risk and comment anchors on the PDF canvas | 🟠 | Anchors are shown in the "Extracted text & anchors" PDF view, not drawn over the canvas |
| Click a risk, clause or comment to jump to the source text | ✅ | |
| Add comment on a paragraph, reply, verify metadata, accept, dismiss, modify or escalate risks, add manual risk | ✅ | |

## AI and analysis

| Feature | Status | Notes |
|---|---|---|
| watsonx.ai client (IAM, chat, streaming, embeddings, retries, timeouts) | 🟡 | No credentials available. Every service falls back to the labelled demo mode |
| Structured JSON with Pydantic, grounding check, prompt-injection guards, AI run log | ✅ | Demo-mode runs are logged. The watsonx path is not exercised |
| Configurable prompt templates | ✅ | Placeholders validated |
| Classification and metadata extraction (value, source, clause, confidence, not_found) | ✅ | Demo mode is deterministic and extractive |
| Concise and detailed summaries, regenerate, copy, export | ✅ | Demo-mode quality is extractive |
| Configurable risk rules (4 condition types), weights, thresholds, transparent 0–100 score | ✅ | |
| Missing-clause checklists (present, missing, incomplete, deviated, requires verification) | ✅ | |
| Template management and deviation analysis | ✅ | |
| Version comparison: alignment, moved and renumbered clauses, diff, semantic signals, risk deltas, report | ✅ | pytest and Playwright |
| Semantic similarity | 🟠 | Real semantic embeddings need watsonx. Demo mode uses lexical feature-hash vectors |
| Comment resolution: Addressed, Partial, Unresolved, Reopened, Conflict, Requires Verification | ✅ | All four spec scenarios verified (pytest and Playwright) |
| Human override with mandatory reason, history across versions, separate Word status | ✅ | |
| Conflicting feedback: owner, discussion, agreed requirement, no automatic winner | ✅ | |
| Knowledge base: upload, clause-aware chunks, permission metadata, index status, re-index, search, preview | ✅ | Embeddings stored in the database |
| AI assistant: SSE streaming, history, document scope, suggestions, citations, safe structured queries (no LLM SQL) | ✅ | Demo answers are extractive |

## Workflow and operations

| Feature | Status | Notes |
|---|---|---|
| Default lifecycle with Rejected, Archived and Processing Failed | ✅ | |
| Approval rules block on open High risks and unresolved mandatory comments; management threshold; human-only approval | ✅ | pytest |
| Assign, reassign, deadlines, my reviews, escalation of overdue tasks | ✅ | Hourly scheduler inside the API (pytest) |
| Configurable workflows with sequential and parallel stages | 🟠 | Stages are configurable and shown, and parallel assignments are supported. Assignments are created by people; automatic task creation per stage is not implemented |
| Contract calendar (month and list), reminders 90/60/30/15/7, unverified dates flagged | ✅ | |
| In-app notifications (all listed event types), read and unread, preferences | ✅ | |
| Email notifications via SMTP | 🟡 | No SMTP server available |
| Reports: consolidated plus 10 others, PDF and Excel | ✅ | pytest (PDF and XLSX bytes) |
| Dashboard KPIs and charts computed from data, with filters | ✅ | |
| Users, roles, departments administration | ✅ | |
| Audit logs (no document content) and AI execution log | ✅ | |

## Testing

| Suite | Result |
|---|---|
| Backend pytest (OOXML, engines, end-to-end API, background jobs) | ✅ 42 passed |
| Frontend Playwright E2E (9 workflows, including the simplified navigation) | ✅ 9 passed against the seeded local stack |
| Frontend component unit tests | ⬜ Not written |
| Tests against PostgreSQL | ⬜ Pending (requires the Docker stack) |

## Next steps to close the remaining gaps

1. Run `docker compose up --build`. Then run the pytest suite against PostgreSQL by setting `DATABASE_URL`, and run Playwright against `http://localhost:8080`.
2. Add watsonx.ai credentials and review the output quality for extraction, summaries and resolution refinement.
3. Implement automatic stage progression from workflow definitions.
