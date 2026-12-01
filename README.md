# MoneyWise (Python / FastAPI Rewrite)

A full-stack rewrite of **MoneyWise** — a personal wealth tracker and **50/30/20 budget engine** (*Needs / Wants / Savings*) — migrating the original Node/Express + Vanilla JS application to **Python (FastAPI + SQLAlchemy + Pydantic)**, **React (Vite)**, **Docker**, and a slimmed **Kotlin Android capture companion**.

> **Current Status:** Phases 1–2 complete (Backend skeleton, normalized SQLAlchemy schema, Argon2 + JWT authentication, `/api/user/data` relational sync, and `/api/transaction/add`).

---

## Project Structure

```text
byox_team_03/
├── backend/
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py              # POST /api/auth/register, /api/auth/login (Argon2 + JWT)
│   │   ├── transactions.py      # POST /api/transaction/add (5s dedupe)
│   │   └── user_data.py         # GET & POST /api/user/data (relational split/reassemble)
│   ├── tests/
│   │   ├── test_phase1_skeleton.py
│   │   └── test_phase2_auth_sync.py
│   ├── __init__.py
│   ├── database.py              # Settings, SQLAlchemy engine (SQLite / Postgres), get_db
│   ├── main.py                  # FastAPI app, lifespan init_db, CORS, /health
│   ├── models.py                # Normalized SQLAlchemy ORM tables
│   ├── requirements.txt
│   ├── schemas.py               # Pydantic v2 schemas
│   └── security.py              # Argon2 password hashing, JWT creation/verification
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
```bash
pytest -v
```

---

## Available Backend Endpoints (Current)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | None | App & database connectivity check |
| `POST` | `/api/auth/register` | None | Register user (Argon2 hash) and issue JWT |
| `POST` | `/api/auth/login` | None | Verify credentials and issue JWT |
| `GET` | `/api/user/data` | `Bearer <jwt>` | Reassemble user profile, expenses, investments, subscriptions, goals & preferences |
| `POST` | `/api/user/data` | `Bearer <jwt>` | Split & persist user state across normalized SQLAlchemy tables |
| `POST` | `/api/transaction/add` | `Bearer <jwt>` | Add or 5s-dedupe update a single transaction |

---

## Coming in Upcoming Phases

- **Phase 3–5 (Backend Services & Reports):** 50/30/20 engine, `bank_parsers.py` + `/api/ingest` (`capture_id` + `savings_warning`), ReportLab PDF & `python-pptx` exports, and admin analytics.
- **Phase 6 (Frontend):** Vite + React UI matching the original dark/light screens, `Chart.js` analytics, offline Guest Mode (`Vitest`), and Android `AndroidBridge` integration.
- **Phase 7 (Android Companion):** Slim Kotlin capture agent with `QuickPeek.kt` + `ApiClient.kt` + WorkManager sync and GitHub Actions APK builds.
- **Phase 8 (Deployment):** Backend & frontend `Dockerfile`s and `docker-compose.yml` with PostgreSQL.
