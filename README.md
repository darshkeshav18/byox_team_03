# MoneyWise (Python / FastAPI Rewrite)

A full-stack rewrite of **MoneyWise** — a personal wealth tracker and **50/30/20 budget engine** (*Needs / Wants / Savings*) — migrating the original Node/Express + Vanilla JS application to **Python (FastAPI + SQLAlchemy + Pydantic)**, **React (Vite)**, **Docker**, and a slimmed **Kotlin Android capture companion**.

> **Current Status:** Phases 1–3 complete (Backend skeleton, relational SQLAlchemy schema, Argon2 + JWT auth, `/api/user/data`, `/api/transaction/add`, 50/30/20 math services, shared JSON math fixtures, and Budgets/Goals/Subscriptions/Meta routers).

---

## Project Structure

```text
byox_team_03/
├── backend/
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py              # POST /api/auth/register, /api/auth/login (Argon2 + JWT)
│   │   ├── budgets.py           # GET /api/meta/constants, /api/budgets/summary, PUT /splits, POST /splits/normalize
│   │   ├── goals.py             # Savings Goals CRUD + /contribute
│   │   ├── subscriptions.py     # Subscriptions CRUD + merged recurring summary + /mark-used
│   │   ├── transactions.py      # POST /api/transaction/add (5s dedupe)
│   │   └── user_data.py         # GET & POST /api/user/data (relational split/reassemble)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── budget_503020.py     # Unified effective_income, splits, audit score, goals, 12% CAGR investments
│   │   ├── constants.py         # Canonical INVESTMENT_ASSET_TYPES, CATEGORIES_MAPPING, thresholds
│   │   └── subscriptions.py     # Merged recurring detection, forgotten (>30d), renewal ETA
│   ├── tests/
│   │   ├── test_phase1_skeleton.py
│   │   ├── test_phase2_auth_sync.py
│   │   └── test_phase3_budgets_goals_subs.py
│   ├── __init__.py
│   ├── database.py              # Settings, SQLAlchemy engine (SQLite / Postgres), get_db
│   ├── main.py                  # FastAPI app, lifespan init_db, CORS, /health
│   ├── models.py                # Normalized SQLAlchemy ORM tables
│   ├── requirements.txt
│   ├── schemas.py               # Pydantic v2 schemas
│   └── security.py              # Argon2 password hashing, JWT creation/verification
├── shared/
│   └── fixtures/
│       └── budget_math_fixtures.json  # Shared fixtures for Python (pytest) & React Guest Mode (Vitest)
├── docs/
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

### 4. Run Tests (`pytest`)
Runs all backend unit, API, and shared fixture tests:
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
| `GET` | `/api/budgets/summary` | `Bearer <jwt>` | Unified dashboard, investments, analytics, monthly audit, and alert metrics |
| `PUT` | `/api/budgets/splits` | `Bearer <jwt>` | Update monthly income and 50/30/20 splits |
| `POST` | `/api/budgets/splits/normalize` | None | Auto-balance 50/30/20 sliders to 100% |
| `GET/POST/PUT/DELETE` | `/api/goals` | `Bearer <jwt>` | Savings goals CRUD, 100% split cap check, and `/contribute` |
| `GET/POST/PUT/DELETE` | `/api/subscriptions` | `Bearer <jwt>` | Merged recurring subscriptions CRUD and `/mark-used` |

---

## Coming in Upcoming Phases

- **Phase 4–5 (Ingest, Reports & Admin):** `bank_parsers.py` + `/api/ingest` (`capture_id` + `savings_warning`), ReportLab PDF & `python-pptx` exports (with 60s `dl_token`), and admin-protected `/api/admin/analytics`.
- **Phase 6 (Frontend):** Vite + React UI matching the original dark/light screens, `Chart.js` analytics, offline Guest Mode (`Vitest` against `shared/fixtures/`), and Android `AndroidBridge` integration.
- **Phase 7 (Android Companion):** Slim Kotlin capture agent with `QuickPeek.kt` + `ApiClient.kt` + WorkManager sync and GitHub Actions APK builds.
- **Phase 8 (Deployment):** Backend & frontend `Dockerfile`s and `docker-compose.yml` with PostgreSQL.
