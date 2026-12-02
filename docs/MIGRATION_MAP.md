# Migration Map (`Money_wise` → `byox_team_03`)

## 1. File-by-File Mapping

| Source (`Money_wise`) | Target (`byox_team_03`) | Status / Notes |
|---|---|---|
| `server.js` (Express app & DB adapters) | `backend/main.py`, `backend/database.py`, `backend/models.py`, `backend/schemas.py`, `backend/routers/*` | Replaced with FastAPI + SQLAlchemy (SQLite dev / Postgres prod) + Pydantic v2 |
| `server.js` (`/api/auth/*`) | `backend/routers/auth.py` | Upgraded to `argon2`/`bcrypt` + JWT (`Authorization: Bearer <jwt>`) |
| `server.js` (`/api/user/data`, `/api/transaction/add`) | `backend/routers/user_data.py`, `backend/routers/transactions.py` | Preserves `/api/user/data` JSON contract while storing normalized relational tables |
| `server.js` (`/api/admin/analytics`) | `backend/routers/admin.py` | Secured with admin authorization |
| `server.js` (`/api/report/pdf`, `/api/report/pptx`) | `backend/routers/reports.py`, `backend/services/reports_pdf.py`, `backend/services/reports_pptx.py` | `pdfkit` → `reportlab`, `pptxgenjs` → `python-pptx`; protected by auth |
| `app.js` business math & `server.js` audit math | `backend/services/budget_503020.py`, `backend/services/subscriptions.py`, `frontend/src/lib/*` | Dual-tested against shared JSON fixtures (`pytest` + `Vitest`) |
| `index.html`, `app.js`, `style.css` | `frontend/src/App.jsx`, `frontend/src/pages/*`, `frontend/src/components/*`, `frontend/src/styles/*` | Vite + React SPA preserving layout, modals, charts, dark/light themes, and Guest Mode |
| `admin.html` | `frontend/src/pages/AdminPage.jsx` | React route (`/admin` and `/admin.html`) |
| `app.js` (`window.AndroidBridge` & `forceReloadDashboard`) | `frontend/src/bridge/androidBridge.js` | Identical method signatures with safe browser feature detection |
| `android/.../notifications/BankParsers.kt` | `backend/services/bank_parsers.py` + `android/.../notifications/QuickPeek.kt` | Full 5-bank regex parser moves to Python (`bank_parsers.py`). `QuickPeek.kt` keeps only `autoSkipPatterns` + amount/direction extraction for instant offline overlay display; validated against shared test fixtures |
| `android/.../data/` (`AppDatabase`, `TransactionDao`, `TransactionEntity`, `TransactionRepository`, `Transaction.kt`) | `android/.../api/ApiClient.kt` + minimal raw-capture offline queue | Business logic, 5s dedupe, and savings math removed from Kotlin; replaced by raw capture queue + `/api/ingest` POST |
| `android/.../notifications/SmsReceiver.kt`, `NotifListenerService.kt` | `android/.../notifications/SmsReceiver.kt`, `NotifListenerService.kt` | Capture raw text + run `QuickPeek` for overlay + enqueue upload |
| `android/.../overlay/OverlayService.kt`, `permissions/PermissionHelper.kt`, `MainActivity.kt` | Kept in `android/` | Bridge signatures preserved (`onLoginSuccess` receives opaque JWT); `DASHBOARD_URL` configurable via `BuildConfig` |
| `android/.../sync/SyncWorker.kt` | `android/.../sync/SyncWorker.kt` | Slimmed to WorkManager retry calling `ApiClient` → `/api/ingest` and dispatching `savings_warning` SMS if returned |
| `package.json`, `package-lock.json`, `vercel.json`, `database.json` | Replaced by `backend/requirements.txt`, `pyproject.toml`, `frontend/package.json`, `Dockerfile`, `docker-compose.yml`, `vercel.json`, `api/index.py`, `.env.example` | Same-origin FastAPI serving `frontend/dist` (Docker & Vercel) + Neon Postgres / Alembic |
| `.github/workflows/build-apk.yml` | `.github/workflows/build-apk.yml`, `.github/workflows/ci.yml` | HTTPS-only APK build (`MONEYWISE_URL` repo variable) & PR CI tests |
| `docs/screenshots/*` | `docs/screenshots/*` | Synthetic 1440×900 screenshots captured from the rewritten React + FastAPI app |

---

## 2. Phase Execution Log

1. **Phase 1 — Repo Docs, Config & Backend Skeleton:** Core docs, `.gitignore`, `.env.example`, `backend/database.py`, `models.py`, `schemas.py`, `/health`.
2. **Phase 2 — Auth & Relational Sync:** Argon2 + JWT auth, `/api/user/data` relational split/reassemble, `/api/transaction/add`.
3. **Phase 3 — Budget Math, Goals, Investments & Subscriptions:** Unified `effective_income`, shared JSON fixtures, budgets/goals/subscriptions routers.
4. **Phase 4 — `bank_parsers.py` & `/api/ingest`:** 5-bank parser, `autoSkipPatterns`, `capture_id` + `capture_aliases` 5s dedupe, `savings_warning`.
5. **Phase 5 — Reports & Admin Analytics:** ReportLab PDF, `python-pptx`, `60s` `dl_token`, RBAC `/api/admin/analytics`.
6. **Phase 6 (6a–6c) — React Frontend:** Offline bundled fonts, measured icons, all 8 tabs, `Chart.js`, modals, 9-step tour, offline Guest Mode, `/admin`, Vitest shared fixtures.
7. **Phase 7 — Slim Kotlin Companion:** `EncryptedSharedPreferences`, `QuickPeek.kt`, 401 offline queue recovery, WorkManager, `OverlayService`, configurable `DASHBOARD_URL`.
8. **Phase 8 — Deployment, Releases & Docs:** Verification audit, Neon PgBouncer pooling + Alembic `0001_initial.py`, multi-stage `Dockerfile` + `docker-compose.yml`, Vercel config (`vercel.json`, `api/index.py`, `pyproject.toml`), `.github/workflows/{ci,build-apk}.yml`, synthetic screenshots, and `README.md` rewrite.
