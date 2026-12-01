# MoneyWise (Python / FastAPI Rewrite)

A full-stack rewrite of **MoneyWise** — a personal wealth tracker and **50/30/20 budget engine** (*Needs / Wants / Savings*) — migrating the original Node/Express + Vanilla JS application to **Python (FastAPI + SQLAlchemy + Pydantic)**, **React (Vite)**, **Docker**, and a slimmed **Kotlin Android capture companion**.

> **Current Status:** Phases 1–6 (**Backend + Complete React/Vite Frontend**) complete: offline bundled `@fontsource/inter` & `@fontsource/outfit`, all 8 workspace tabs, `chart.js` analytics, PDF/PPTX `dl_token` & print reports, 9-step tour, offline Guest Mode, and RBAC `/admin` Console. **Phase 7 (Kotlin Android slimming)** & **Phase 8 (Docker/compose)** remain.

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
├── frontend/
│   ├── src/
│   │   ├── bridge/
│   │   │   └── androidBridge.js # Feature-detected AndroidBridge & forceReloadDashboard wrapper
│   │   ├── components/          # Auth, Onboarding (+AA/Statement modals), Settings, TourTooltip, AdminPage, Dashboard, Tabs & Modals
│   │   ├── lib/
│   │   │   ├── __tests__/
│   │   │   │   └── budgetMathAndBridge.test.js # Vitest suite for shared fixtures, Phase 6b-c math, Tour & Admin API
│   │   │   ├── api.js           # JWT API client (relative /api/... routes + 60s report dl_token + admin analytics)
│   │   │   ├── budgetMath.js    # Deterministic 50/30/20, goal, investment, subscription, insights, audit & threshold math
│   │   │   └── constants.js     # Synced canonical assetTypes, categories & thresholds
│   │   ├── styles/
│   │   │   ├── fonts.css        # Local offline @fontsource/inter & @fontsource/outfit Latin weights (swap)
│   │   │   └── style.css        # Dark/light CSS variables, responsive layout, admin & print sheet (zero CDN)
│   │   ├── App.jsx              # Root shell, JWT sync, offline Guest Mode, 9-step tour, pathname switch (/ & /admin)
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json             # Exact pinned versions (no CDN dependencies)
│   ├── package-lock.json
│   └── vite.config.js           # Proxies /api/* and /health to http://localhost:8000
├── shared/
│   └── fixtures/
│       ├── bank_parser_fixtures.json  # Anonymized shared fixtures for bank_parsers.py & QuickPeek.kt
│       └── budget_math_fixtures.json  # Shared fixtures for Python (pytest) & React Guest Mode (Vitest)
├── docs/
│   ├── parity/
│   │   ├── phase6a/             # Phase 6a side-by-side synthetic parity screenshots
│   │   ├── phase6b/             # Phase 6b side-by-side synthetic parity screenshots (all feature tabs)
│   │   └── phase6c/             # Phase 6c side-by-side parity screenshots (tour, settings, admin RBAC)
│   ├── reports/
│   │   ├── phase-6b.md          # Phase 6b completion report
│   │   └── phase-6c.md          # Phase 6c completion report
│   ├── samples/                 # Synthetic sample PDF/PPTX outputs (no real user data)
│   ├── screenshots/             # Reference screenshots from the original app
│   ├── DECISIONS.md             # Assumptions & conservative choices log
│   ├── FEATURES.md              # Complete feature inventory, formulas & fixed quirks
│   └── MIGRATION_MAP.md         # Source-to-target file mapping & phase plan
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python** `3.12+` and `pip`
- **Node.js** `20+` (verified on `v24.x`) and `npm`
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
- **Health Check:** `curl http://localhost:8000/health`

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

### 5. Run Backend Tests (`pytest`)
```bash
pytest -v
```

---

## Running the Frontend (Vite + React)

With the FastAPI backend running on `http://localhost:8000`:

### 1. Install Dependencies
```bash
cd frontend
npm install
```

### 2. Start the Vite Dev Server
```bash
npm run dev
```

- **Frontend URL:** `http://localhost:5173`
- **Vite API Proxy:** `vite.config.js` automatically proxies `/api/*` and `/health` requests to `http://localhost:8000` (or `VITE_API_BASE_URL` if set). Production code uses relative `/api/...` URLs.

### 3. Run Frontend Tests (`Vitest`) & Production Build
```bash
# Run shared fixture math & AndroidBridge tests
npm test

# Build production bundle into frontend/dist/
npm run build
```

---

## Coming in Upcoming Phases

- **Phase 7 (Android Companion):** Slim Kotlin capture agent with `QuickPeek.kt` (tested against `shared/fixtures/bank_parser_fixtures.json`) + `ApiClient.kt` + WorkManager sync and GitHub Actions APK builds.
- **Phase 8 (Deployment):** Backend & frontend `Dockerfile`s (Nginx SPA fallback + `/api` proxy) and `docker-compose.yml` with PostgreSQL.
