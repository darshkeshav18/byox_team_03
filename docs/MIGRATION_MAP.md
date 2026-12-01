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
| `package.json`, `package-lock.json`, `vercel.json`, `database.json` | Dropped; replaced by `backend/requirements.txt`, `frontend/package.json`, `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `.env.example` | No real user data copied |
| `.github/workflows/build-apk.yml` | `.github/workflows/build-apk.yml` | Kept with updated `paths-ignore` (`backend/**`, `frontend/**`, `docs/**`) |
| `docs/screenshots/*` | `docs/screenshots/*` | Copied verbatim |

---

## 2. Updated Phase Execution Plan

1. **Phase 1 — Target Repo Docs, Config & Backend Skeleton:** Docs (`FEATURES.md`, `MIGRATION_MAP.md`, `screenshots/`), `.gitignore`, `.env.example`, `backend/requirements.txt`, `main.py` (`/health`), `database.py`, `models.py` (normalized relational tables), `schemas.py`, and initial `pytest` suite.
2. **Phase 2 — Auth (JWT + Argon2/Bcrypt) & `/api/user/data` Relational Sync:** Register, login, JWT auth dependency, relational split/reassemble for `GET`/`POST /api/user/data`, `/api/transaction/add`, plus proposal for authenticated `DownloadManager` PDF/PPTX downloads.
3. **Phase 3 — Budget Math, Goals, Investments & Subscriptions Services:** `budget_503020.py`, `subscriptions.py`, shared JSON test fixtures, routers for transactions/budgets/goals/subscriptions, and confirmation of unified income & asset-type fixes.
4. **Phase 4 — `bank_parsers.py` & `/api/ingest` Endpoint:** Port all 5 parsers + `autoSkipPatterns` + `capture_id` idempotency + 5s dedupe interaction + optional `category` + `savings_warning` payload + shared parser fixtures (`pytest`).
5. **Phase 5 — PDF/PPTX Reports & Admin Analytics:** `reports_pdf.py` (ReportLab), `reports_pptx.py` (python-pptx), `/api/report/*` (authenticated), and `/api/admin/analytics` (admin-protected per approved design).
6. **Phase 6 — React Frontend (Vite + Vitest):** All 8 SPA tabs + `/admin`, modals, `Chart.js` graphs, dark/light themes, `androidBridge.js`, offline Guest Mode (`frontend/src/lib/`), and Vitest tests running the shared JSON fixtures.
7. **Phase 7 — Slim Kotlin Capture Agent (`android/`):** Implement `QuickPeek.kt` + shared fixture Kotlin unit test, `ApiClient.kt` + minimal offline queue, slim `SmsReceiver`, `NotifListenerService`, `SyncWorker`, configurable `DASHBOARD_URL`, and verify `gradle assembleDebug`.
8. **Phase 8 — Docker, Compose & CI/CD:** `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` (FastAPI + React/Nginx + Postgres), root `README.md`, and `.github/workflows/build-apk.yml`.
