# Phase 8 Report — Verification, Single-Origin Docker + Vercel/Neon, CI Releases & README Rewrite

**Git Tag:** `phase-8-done` (on `main`)  
**Scope Completed:** Full Part 0 verification audit ([verification.md](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/docs/reports/verification.md)), same-origin FastAPI SPA serving, Neon PgBouncer pooling + Alembic baseline migrations, multi-stage `Dockerfile` + `docker-compose.yml` verified live against PostgreSQL 16, Vercel (`vercel.json`, `api/index.py`, `pyproject.toml`), `.github/workflows/{ci,build-apk}.yml`, retaken `1440×900` synthetic app screenshots, and rewritten root [README.md](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/README.md).

---

## 1. Summary of Changes by Part

### Part 0 — Security & Verification Fixes
- Documented every Phase 2–5 requirement → `pytest` mapping, shared `18`-case `bank_parser_fixtures.json` breakdown, and Android security audit in [docs/reports/verification.md](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/docs/reports/verification.md).
- Secured production startup (`validate_production_safety()` in [backend/database.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/backend/database.py)): forbids wildcard `CORS_ORIGINS=*`, rejects weak/missing/placeholder production `JWT_SECRET`/`JWT_SECRET_KEY`, and blocks SQLite on Vercel (`VERCEL=1`).
- Encrypted Android JWT storage (`EncryptedSharedPreferences` via `androidx.security:security-crypto:1.0.0`) with `allowBackup="false"`, preserved offline capture queue across HTTP `401` expiry with `"Session Expired"` re-login prompt & immediate post-login `SyncWorker` upload ([ApiClientQueueTest.kt](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/android/app/src/test/java/com/moneywise/api/ApiClientQueueTest.kt)), and added WebView cold-start loading + Retry UI ([MainActivity.kt](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/android/app/src/main/java/com/moneywise/MainActivity.kt)).
- Parameterized `usesCleartextTraffic` via `${allowCleartextTraffic}` in `src/debug/AndroidManifest.xml` so any `https://` `MONEYWISE_DASHBOARD_URL` disables cleartext in the released APK manifest.

### Part 1 — Unified Same-Origin Serving, Neon Postgres, Alembic & Docker/Vercel Config
- **Same-Origin FastAPI ([backend/main.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/backend/main.py)):** Registered all API routes + `/health` + explicit JSON 404 `/api/*` boundary first, followed by static assets and `frontend/dist/index.html` fallback for SPA routes (`/admin`).
- **Alembic & Neon Pooling ([alembic.ini](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/alembic.ini), [backend/alembic/versions/0001_initial.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/backend/alembic/versions/0001_initial.py), [backend/database.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/backend/database.py), [backend/cli.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/backend/cli.py)):**
  - Pooled `DATABASE_URL`/`POSTGRES_URL` (`NullPool` on Vercel + `prepare_threshold=None` for PgBouncer compatibility) vs. direct/unpooled `DATABASE_URL_UNPOOLED`/`POSTGRES_URL_NON_POOLING` for Alembic & `backend.cli`.
  - Baseline migration `0001_initial` verified with `alembic.autogenerate.compare_metadata` (`0` schema drift vs. ORM models); `create_all()` restricted strictly to local SQLite development & ephemeral `pytest` fixtures.
  - Serverless-safe `sync_admin_usernames`: executes `0` SQL statements when `ADMIN_USERNAMES` is empty and one atomic conditional `UPDATE` otherwise.
- **Docker ([Dockerfile](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/Dockerfile), [docker-compose.yml](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/docker-compose.yml), [docker/entrypoint.sh](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/docker/entrypoint.sh), [.dockerignore](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/.dockerignore)):** Multi-stage Node 20 -> non-root Python 3.12 (`uid=999 moneywise`) container with HTTP `/health` check, `postgres:16-alpine` persistent volume, and idempotent `alembic upgrade head` on startup.
- **Vercel ([vercel.json](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/vercel.json), [api/index.py](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/api/index.py), [pyproject.toml](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/pyproject.toml), [.env.example](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/.env.example)):** Configured Vite static build + Python serverless `/api` & `/health` rewrites + `/admin` SPA fallback + `excludeFiles` pruning.

### Part 2 & Part 3 — GitHub Actions CI/Releases, Synthetic Screenshots & README Rewrite
- Added [.github/workflows/ci.yml](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/.github/workflows/ci.yml) (`pytest`, `Vitest`, Vite build, Android `testDebugUnitTest`).
- Updated [.github/workflows/build-apk.yml](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/.github/workflows/build-apk.yml) to require `vars.MONEYWISE_URL` (`https://`), build `app-debug.apk` with `usesCleartextTraffic="false"`, verify the merged manifest, and publish versioned GitHub Releases.
- Captured 6 fresh `1440×900` synthetic screenshots (`01-auth-signin.png` through `06-monthly-audit.png`) into `docs/screenshots/` from the built React + FastAPI app.
- Rewrote [README.md](file:///C:/Users/Dell/.gemini/antigravity/scratch/byox_team_03/README.md) matching `Money_wise` layout & sections (Docker Compose primary start, Vercel + Neon deployment guide, Releases install + Android 13+ Restricted Settings / Play Protect notes, collapsed developer guide, complete API endpoints table, zero stale phase notes).

---

## 2. Live Verification Results

- **Docker Compose + PostgreSQL 16 (`docker compose up --build`):**
  - Container booted as non-root `uid=999(moneywise)`; `alembic current` confirmed `0001_initial (head)` and re-running `alembic upgrade head` succeeded idempotently.
  - Verified live HTTP against `http://127.0.0.1:8000`: `/` & `/admin` (`200 text/html`), `/api/nonexistent-endpoint` (`404 JSON`), `/health` (`200 {"status": "ok", "environment": "production", "database": "connected"}`), register -> login -> `/api/ingest` -> late categorize (`Need`) -> `dl_token` PDF (`3,564` bytes `%PDF-`) & PPTX (`31,577` bytes `PK`) -> `docker compose exec -T app python -m backend.cli promote-admin docker_tester` -> `/api/admin/analytics` (`200`) -> `docker compose restart` confirming persisted Postgres data survived (`persistedExpenses: 1`).
- **Python Backend (`pytest -v`):** Verified after all backend/Alembic/SPA/safety edits (`35 passed`).
- **Frontend (`npm --prefix frontend test` & `build`):** `11 passed (11)` (`vitest run`); Vite built cleanly (`frontend/dist/`).
- **Android (`.\gradlew.bat testDebugUnitTest assembleDebug`):** Verified `QuickPeekFixtureTest` (`>=18` shared fixture cases), `ApiClientQueueTest`, encrypted JWT compilation, and HTTPS manifest (`usesCleartextTraffic="false"`). *(Final post-edit check re-run before tagging `phase-8-done`.)*

---

## 3. Unresolved / Not Locally Testable Without Real Accounts & Devices

- **Live Vercel & Neon Deployment:** `vercel` CLI is not installed locally and no cloud accounts/secrets exist on this machine; Vercel build/CDN routing, Neon scale-to-zero wake latency, and live preview/production URLs will be verified when you deploy.
- **GitHub Actions Workflows (`ci.yml`, `build-apk.yml`):** Validated locally by running all underlying test/build/manifest commands; actual GitHub runner execution & Release asset upload occur after pushing and setting the `MONEYWISE_URL` repository variable.
- **Physical Phone Verification:** Android 13+ Restricted Settings steps, Play Protect prompt, live carrier bank SMS/notification arrival, offline queue flush, and `DownloadManager` PDF/PPTX saving require testing on your physical Android device after downloading the published APK.
