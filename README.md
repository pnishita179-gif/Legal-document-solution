# Legal Document Intelligence Solution: contract review for Corona Remedies

Legal Document Intelligence Solution helps the legal team review contracts faster. Upload a Word or PDF contract and the system:

1. **reads it**, including Word comments and tracked changes;
2. **flags risks** such as unlimited liability, long payment terms or missing clauses, and gives a risk score from 0 to 100;
3. **compares versions** and explains what changed (for example, "payment changes from 30 to 60 days");
4. **checks reviewer comments**: did the other side actually make the changes we asked for?
5. **routes the contract for approval**. A person always makes the final decision.

> **The AI advises; people decide.** Risks, summaries and comment checks are suggestions for the legal team, not legal conclusions.

---

## 1. Start it (Docker)

```bash
cp .env.example .env      # then fill in passwords; add watsonx.ai keys if you have them
docker compose up --build
```

Open **http://localhost:8080** and sign in with one of the demo accounts below. The API documentation is at http://localhost:8000/api/v1/docs.

There are only three containers:

| Container | What it does |
|---|---|
| `postgres` | The database: contracts, reviews, users and the search index |
| `api` | The backend. It also processes uploaded documents and sends hourly reminders in the background |
| `frontend` | The web app |

Uploaded files are kept in a Docker volume (`files`). On first start, the API sets up the database and loads the demo data.

## 2. Start it without Docker (for development)

Without Postgres, the backend uses a local SQLite file automatically.

```powershell
# Terminal 1: backend
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.seed
.venv\Scripts\python -m uvicorn app.main:app --port 8000

# Terminal 2: frontend
cd frontend
npm install
npm run dev        # http://localhost:5173
```

Scanned PDFs need Tesseract OCR (already included in the Docker image). Without it, a scanned PDF shows a clear "OCR not available" error and can be retried later.

## 3. Demo accounts (fictional)

The password for every demo account is `Lexora@Demo2026`. The login page has a one-click button for each role.

| Role | Email | Typical use |
|---|---|---|
| Super Admin | admin@lexora.demo | Users, roles and system settings |
| Legal Admin | legal.admin@lexora.demo | Assigns reviews, manages templates and risk rules |
| Legal Reviewer | arjun.mehta@lexora.demo | Reviews contracts and risks, checks comments |
| Finance Reviewer | priya.sharma@lexora.demo | Payment and financial terms |
| Procurement Reviewer | rahul.verma@lexora.demo | Vendor obligations |
| Management Approver | sanjay.iyer@lexora.demo | Final approval |
| Department User | meera.joshi@lexora.demo | Uploads contracts and tracks progress |

All demo contracts, people and policies are made up and marked **Demo** in the app. The sample files are in [`sample_documents/`](sample_documents/).

## 4. Finding your way around

The sidebar has ten entries in three groups. Each person sees only the entries their role allows.

| Group | Entry | What it is for |
|---|---|---|
| Daily work | **Home** | Where every contract stands. Click a number to see the contracts behind it. |
| | **Agreements** | All contracts. Click one to open it. |
| | **Upload** | Add a new contract, or a new version of an existing one. |
| | **My tasks** | My reviews · Waiting for approval · Notifications |
| | **AI Assistant** | Ask questions about your contracts. Answers link to their sources. |
| Review & insight | **Review tools** | Risks · Compare versions · Comment check · Processing status |
| | **Calendar** | Expiry, renewal and notice deadlines |
| | **Reports** | PDF or Excel reports |
| Setup | **Library** | Standard templates · Approved clauses · Policies & guidance · Required clauses |
| | **Settings** | Users & roles · Risk rules · Approval workflow · Audit log · System (admins only) |

**Opening a contract** shows the document on the left, six tabs in the middle, and an at-a-glance panel on the right.

| Tab | Views |
|---|---|
| Document | Read the document (tracked changes and comments highlighted) · List of clauses |
| Summary | AI summary · Key details & missing clauses |
| Risks | Risks found · Differences from our template |
| Comments | Were comments addressed? · All comments |
| Changes | Tracked changes · All versions |
| History | Approvals · Activity log |

The buttons at the top move the contract along: **Start review → Request approval → Approve**, or **Request changes**.

## 5. A 10-minute demo

Sign in as **Arjun Mehta (Legal Reviewer)** unless a step says otherwise.

1. **Risks.** Open *Packaging Materials Supply Agreement* → **Risks** tab. The system finds unlimited liability, a one-sided indemnity, an excessive penalty, 60-day payment terms (the template says 30) and a missing confidentiality clause. Accept, change, escalate or dismiss each one.
2. **What changed.** **Review tools → Compare versions** → *Logistics & Warehousing*, v1 vs v2. Payment goes from 60 to 30 days, a termination clause is added, and the indemnity becomes mutual.
3. **Did they do what we asked?** **Review tools → Comment check**, checked against v2: payment *Addressed*, termination *Addressed*, liability cap *Partially addressed*, delivery *Unresolved*.
4. **Changed back, and disagreement.** Switch to v3. The payment comment is *Reopened* because it went back to 60 days. Finance wants 30 days and Procurement wants 60: the system flags the conflict but never picks a winner.
5. **Approval needs a person.** Click **Request approval** on the Logistics contract, then sign in as **Sanjay Iyer** and try **Approve**. It is blocked until the open high risks and comments are dealt with.
6. **Ask.** **AI Assistant** → "Which reviewer comments are pending?" or "Show agreements containing unlimited liability."
7. **Upload.** Sign in as **Meera Joshi** → **Upload** → `sample_documents/01_packaging_supply_agreement_scenario1.docx`. The upload is processed in about a minute.

## 6. AI: watsonx.ai or demo mode

| Mode | When | What you see |
|---|---|---|
| **watsonx.ai** | `WATSONX_API_KEY` and `WATSONX_PROJECT_ID` are set in `.env` | Full AI summaries, extraction and assistant answers |
| **Demo mode** | No keys | Simpler built-in logic, marked with an **AI demo mode** badge |
| **AI fallback** | Keys are set but a call fails | Built-in logic, marked **AI fallback**. The error is logged under Settings → Audit log |

These parts never depend on the AI and always work: reading Word/PDF files, comments and tracked changes, comparing versions, risk rules, missing-clause checks, and measurable comment checks (numbers, periods, clause present or not). The AI never sees passwords. Contract text is treated as untrusted, so instructions hidden inside a document are ignored.

## 7. Settings (`.env`)

Copy `.env.example` to `.env`. **Never put real passwords or keys in `.env.example`**: it is shared with everyone who gets the code. `.env` stays on your machine and is ignored by git.

| Setting | Purpose |
|---|---|
| `JWT_SECRET` | A long random string used to sign logins |
| `POSTGRES_PASSWORD` | Database password (any characters are fine) |
| `WATSONX_API_KEY`, `WATSONX_PROJECT_ID` | IBM watsonx.ai access (optional) |
| `SMTP_*` | Email notifications (optional). Demo users have made-up addresses and are never emailed |
| `SEED_DEMO_DATA` | Load the demo contracts and users on first start |

## 8. Tests

```powershell
cd backend;  .venv\Scripts\python -m pytest -q     # 42 tests
cd frontend; npx playwright install chromium
             npm run test:e2e                      # 9 browser tests; needs the app running with demo data
```

For the browser tests, start the API with `LOGIN_RATE_LIMIT_PER_MINUTE=200`. They sign in many times, and the normal limit is 10 per minute.

## 9. Where the code is

```
backend/app/
  api/v1/               the web API (one file per area)
  document_processing/  reading Word (comments, tracked changes) and PDF files
  comparison/           comparing versions and checking reviewer comments
  ai/                   watsonx.ai connection, prompts, demo-mode logic
  services/             the processing pipeline, risk rules, reports, assistant, file storage, search, background jobs
  workflows/            review and approval steps
  models/ schemas/ security/ core/
frontend/src/
  pages/                one file per screen
  routes/sections.ts    the sidebar groups and their tabs
  components/ layouts/ services/
sample_documents/       fictional demo contracts
docs/ARCHITECTURE.md    how it works, in more detail
IMPLEMENTATION_CHECKLIST.md   what is done and tested
```
