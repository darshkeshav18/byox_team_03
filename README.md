# MoneyWise (Python / FastAPI Rewrite)

A full-stack rewrite of **MoneyWise** — a personal wealth tracker and **50/30/20 budget engine** (*Needs / Wants / Savings*) — migrating the original Node/Express + Vanilla JS application to **Python (FastAPI + SQLAlchemy + Pydantic)**, **React (Vite)**, **Docker**, and a slimmed **Kotlin Android capture companion**.

> **Current Status:** Phases 1–5 complete (Backend skeleton, relational SQLAlchemy schema + `capture_aliases`, Argon2 + JWT auth, `/api/user/data`, `/api/transaction/add`, 50/30/20 math services, Budgets/Goals/Subscriptions/Meta routers, `bank_parsers.py` + `/api/ingest`, ReportLab PDF & `python-pptx` reports with 60s `dl_token`, and DB-verified admin RBAC + analytics).

---

## Project Structure

```text
byox_team_03/
├── backend/
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── admin.py             # GET /api/admin/analytics (require_admin, non-admin aggregates)
│   │   ├── auth.py              # POST /api/auth/register, /api/auth/login (Argon2 + JWT)
│   │   ├── budgets.py           # GET /api/meta/constants, /api/budgets/summary, PUT /splits, POST /splits/normalize
│   │   ├── goals.py             # Savings Goals CRUD + /contribute
│   │   ├── ingest.py            # POST /api/ingest (bank_parsers + capture_id/5s dedupe + savings_warning)
│   │   ├── reports.py           # POST /api/report/token, GET /api/report/pdf, GET /api/report/pptx
│   │   ├── subscriptions.py     # Subscriptions CRUD + merged recurring summary + /mark-used
│   │   ├── transactions.py      # POST /api/transaction/add (5s dedupe)
│   │   └── user_data.py         # GET & POST /api/user/data (relational split/reassemble)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── bank_parsers.py      # Ported 5-bank parser (SBI, HDFC, Canara, Union Bank, SuperMoney) + QuickPeek mirror
│   │   ├── budget_503020.py     # Unified effective_income, splits, audit score, goals, 12% CAGR investments
│   │   ├── constants.py         # Canonical INVESTMENT_ASSET_TYPES, CATEGORIES_MAPPING, thresholds
│   │   ├── reports_pdf.py       # Multi-page dark ReportLab PDF passbook generator
│   │   ├── reports_pptx.py      # 3-slide 16:9 python-pptx audit generator
│   │   └── subscriptions.py     # Merged recurring detection, forgotten (>30d), renewal ETA
│   ├── tests/
│   │   ├── test_phase1_skeleton.py
│   │   ├── test_phase2_auth_sync.py
│   │   ├── test_phase3_budgets_goals_subs.py
│   │   ├── test_phase4_ingest_and_parsers.py
│   │   └── test_phase5_reports_and_admin.py
│   ├── __init__.py
│   ├── cli.py                   # promote-admin / demote-admin CLI & startup ADMIN_USERNAMES sync
│   ├── database.py              # Settings, SQLAlchemy engine (SQLite / Postgres), get_db
│   ├── main.py                  # FastAPI app, lifespan init_db + admin sync, CORS, /health
│   ├── models.py                # Normalized SQLAlchemy ORM tables + capture_aliases
│   ├── requirements.txt
│   ├── schemas.py               # Pydantic v2 schemas
│   └── security.py              # Argon2 hashing, single-purpose JWTs (access / report_download), require_admin
├── shared/
│   └── fixtures/
│       ├── bank_parser_fixtures.json  # Anonymized shared fixtures for bank_parsers.py & QuickPeek.kt
│       └── budget_math_fixtures.json  # Shared fixtures for Python (pytest) & React Guest Mode (Vitest)
├── docs/
│   ├── samples/                 # Synthetic sample PDF/PPTX outputs (no real user data)
│   ├── screenshots/             # Reference screenshots from the original app
│   ├── FEATURES.md              # Complete feature inventory, formulas & fixed quirks
│   └── MIGRATION_MAP.md         # Source-to-target file mapping & phase plan
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python** `3.12+` and `pip`
- **Git**

---

## Local Setup & Running the Backend (SQLite)

### 1. Configure Environment Variables
Copy `.env.example` to `.env` in the repository root and update secrets for your environment:

```bash
cp .env.example .env
```

Default `.env.example` runs locally with SQLite (`DATABASE_URL=sqlite:///./moneywise.db`) and `JWT_EXPIRE_MINUTES=10080` (7 days).

### 2. Create Virtual Environment & Install Dependencies
```bash
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install Python dependencies:
```bash
pip install -r backend/requirements.txt
```

### 3. Start the FastAPI Server
```bash
uvicorn backend.main:app --reload --port 8000
```

- **API Base URL:** `http://localhost:8000`
- **Interactive API Docs (Swagger):** `http://localhost:8000/docs`
- **Health Check:**
  ```bash
  curl http://localhost:8000/health
  # {"status":"ok","environment":"development","database":"connected"}
  ```

### 4. Creating & Managing Admin Users

Register your user account normally (`POST /api/auth/register`), then promote it via the CLI:

- **Local:**
  ```bash
  python -m backend.cli promote-admin <username>
  # To revoke admin access immediately:
  python -m backend.cli demote-admin <username>
  ```
- **Docker (Phase 8):**
  ```bash
  docker compose exec backend python -m backend.cli promote-admin <username>
  ```

> **Security Note (`ADMIN_USERNAMES` & Public Deployments):** Startup sync only promotes **already-existing** users listed in `ADMIN_USERNAMES` and never auto-promotes during `/api/auth/register` or `/api/auth/login`. On any public deployment, leave `ADMIN_USERNAMES` empty (or promote only after the account is registered) to avoid username-squatting risks, and always manage admins via `python -m backend.cli promote-admin <username>`.

### 5. Run Tests (`pytest`)
Runs all backend unit, API, parser, dedupe, report, admin RBAC, and shared fixture tests:
```bash
pytest -v
```

---

## Available Backend Endpoints (Current)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | None | App & database connectivity check |
| `GET` | `/api/meta/constants` | None | Canonical `assetTypes`, `categoriesMapping`, and `warningThresholds` |
| `POST` | `/api/auth/register` | None | Register user (Argon2 hash) and issue JWT |
| `POST` | `/api/auth/login` | None | Verify credentials and issue JWT |
| `GET` | `/api/user/data` | `Bearer <jwt>` | Reassemble profile, expenses, investments, subscriptions, goals & preferences |
| `POST` | `/api/user/data` | `Bearer <jwt>` | Split & persist user state across normalized SQLAlchemy tables |
| `POST` | `/api/transaction/add` | `Bearer <jwt>` | Add or 5s-dedupe update a single transaction |
| `POST` | `/api/ingest` | `Bearer <jwt>` | Parse raw SMS/notification, apply `capture_id` + 5s dedupe, return `savings_warning` |
| `GET` | `/api/budgets/summary` | `Bearer <jwt>` | Unified dashboard, investments, analytics, monthly audit, and alert metrics |
| `PUT` | `/api/budgets/splits` | `Bearer <jwt>` | Update monthly income and 50/30/20 splits |
| `POST` | `/api/budgets/splits/normalize` | None | Auto-balance 50/30/20 sliders to 100% |
| `GET/POST/PUT/DELETE` | `/api/goals` | `Bearer <jwt>` | Savings goals CRUD, 100% split cap check, and `/contribute` |
| `GET/POST/PUT/DELETE` | `/api/subscriptions` | `Bearer <jwt>` | Merged recurring subscriptions CRUD and `/mark-used` |
| `POST` | `/api/report/token` | `Bearer <jwt>` | Issue 60s single-purpose `dl_token` for report downloads |
| `GET` | `/api/report/pdf` | `Bearer <jwt>` or `?dl_token=` | Download multi-page dark Personal Audit PDF |
| `GET` | `/api/report/pptx` | `Bearer <jwt>` or `?dl_token=` | Download 3-slide Monthly Wealth Audit PPTX |
| `GET` | `/api/admin/analytics` | `Bearer <jwt>` (DB `is_admin`) | Platform-wide `totalUsers` + non-admin-only aggregates |

---

## Coming in Upcoming Phases

- **Phase 6 (Frontend):** Vite + React UI matching the original dark/light screens, `Chart.js` analytics, offline Guest Mode (`Vitest` against `shared/fixtures/`), and Android `AndroidBridge` integration.
- **Phase 7 (Android Companion):** Slim Kotlin capture agent with `QuickPeek.kt` (tested against `shared/fixtures/bank_parser_fixtures.json`) + `ApiClient.kt` + WorkManager sync and GitHub Actions APK builds.
- **Phase 8 (Deployment):** Backend & frontend `Dockerfile`s and `docker-compose.yml` with PostgreSQL.
