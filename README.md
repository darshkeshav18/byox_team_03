<h1 align="center">MoneyWise: Personal Wealth &amp; 50/30/20 Engine</h1>

<p align="center">
  <strong>Spend Smarter. Save Faster. Accumulate Wealth.</strong>
</p>

<p align="center">
  <a href="https://byox-team-03.vercel.app/"><img src="https://img.shields.io/badge/Live%20App-Vercel-000000?style=for-the-badge&logo=vercel" alt="Live App on Vercel"></a>
  <a href="https://github.com/darshkeshav18/byox_team_03/releases"><img src="https://img.shields.io/github/v/release/darshkeshav18/byox_team_03?style=for-the-badge&label=Android%20APK&color=6366f1" alt="Android APK Latest Release"></a>
  <img src="https://img.shields.io/badge/Backend-FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Frontend-React%20%2B%20Vite-3b82f6?style=for-the-badge&logo=react&logoColor=white" alt="React + Vite">
  <img src="https://img.shields.io/badge/Android-Kotlin%20%7C%20WorkManager-7f52ff?style=for-the-badge&logo=kotlin&logoColor=white" alt="Android Kotlin | WorkManager">
  <img src="https://img.shields.io/badge/Container-Docker-2496ed?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>

**MoneyWise** is a full-stack personal finance, budget allocation, and wealth-tracking platform built around a customizable **50/30/20 engine** (*Needs / Wants / Savings*). It includes a responsive React dashboard with multi-account & credit-card tracking, an AI Assistant, Voice Quick-Add, a weighted `0–100` Financial Health Score, server-generated **PDF** and **PPTX** audit reports, an anonymized RBAC admin insights console, and a slim native **Android companion app** that captures bank SMS & notifications in real time.

> This repository is a **Python (FastAPI + SQLAlchemy + React)** rewrite of the original Express/Vanilla-JS [Money_wise](https://github.com/darshkeshav18/Money_wise) application, preserving every feature, calculation, report layout, and companion UX.

---

## Live Demo

- **Web App:** [byox-team-03.vercel.app](https://byox-team-03.vercel.app/) *(supports offline **Guest Mode** for instant exploration without creating an account)*
- **Android APK:** [Latest GitHub Releases](https://github.com/darshkeshav18/byox_team_03/releases)

The website and the Android companion share the same live app. Sign in to sync captured payments, manage accounts, and use the **AI Assistant** (available to any signed-in user after 18+ AI consent; guests see a sign-in prompt).

---

## Install the Android App

1. Open [Releases](https://github.com/darshkeshav18/byox_team_03/releases) on your phone and download **`app-debug.apk`** from the latest release.
2. Tap the downloaded APK and allow **Install unknown apps** for your browser or file manager when prompted.
3. Open **MoneyWise** and sign in with your account (it connects directly to the live deployment).
4. Grant the requested companion permissions when prompted: **Notification Access** (to detect bank app alerts), **Display over other apps** (for the instant `"₹<amount> spent"` categorization overlay), and **SMS** / **Notifications** (for bank SMS capture and threshold alerts).

Android requires a matching signing certificate to install over an existing copy. If an update is rejected, confirm your offline captures have synced before considering a reinstall.

> **Google Play Protect ("Unknown app" prompt):** Because this APK is distributed via GitHub Releases rather than the Play Store, Play Protect may show an *Unverified/Unknown app* prompt during install. Tap **More details** → **Install anyway** to continue (only install builds directly from your trusted GitHub repository).

> **Android 13+ Restricted Settings:** On Android 13 and newer, **Notification Access** and **SMS** toggles for sideloaded APKs start grayed out with a *"Restricted setting"* notice. To unlock them:
> 1. Tap the restricted permission inside MoneyWise Settings once so the dialog appears, then tap **OK**.
> 2. Open your phone's **Settings → Apps → See all apps → MoneyWise**.
> 3. Tap the **⋮** menu (top-right corner) → **Allow restricted settings** and confirm your screen lock/PIN.
> 4. Return to Notification Access / Permissions and toggle MoneyWise on.

*(First connection after idle may take a few seconds while Neon Postgres and serverless functions wake up; the app shows a loading indicator with retry support.)*

---

## Screenshots

### Financial Dashboard & 50/30/20 Allocation
![MoneyWise Financial Dashboard](docs/screenshots/02-dashboard.png)

### Expenses Ledger & Filtering
![MoneyWise Expenses Ledger](docs/screenshots/03-transactions.png)

### Spend Analytics & Category Breakdown
![MoneyWise Spend Analytics](docs/screenshots/04-spend-analytics.png)

### Savings Goals & Monthly Wealth Audit
<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/05-savings-goals.png" alt="Savings Goals" />
      <p align="center"><em>Linked Savings Goals &amp; ETA Tracking</em></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/06-monthly-audit.png" alt="Personal Monthly Audit" />
      <p align="center"><em>Monthly Audit with PDF, PPTX &amp; Print Exports</em></p>
    </td>
  </tr>
</table>

<details>
<summary>View Sign-In &amp; Guest Mode Landing Screen</summary>

![MoneyWise Sign In](docs/screenshots/01-auth-signin.png)

</details>

---

## Key Features

### Web Application (`frontend/`, `backend/`)
- **Custom 50/30/20 Engine:** Auto-balancing *Needs / Wants / Savings* sliders tailored to your profession profile (*Salaried, Freelancer, Business Owner, Student, or Others*), plus real-time daily spending allowance recommendations.
- **Smart Threshold Alerts:** In-app warning banners, toast notifications, and native notification hooks across `30%–100%` bucket usage thresholds and upcoming subscription renewals.
- **Multi-Account Support, Credit Cards & Transfers (`Accounts`):** Track savings, current, credit card, and wallet accounts independently (`AccountsTab` / `AccountModal`), detect bank & last-4 digits from SMS, update balances from `"Avl Bal"` messages, toggle `includeInBudget` / `includeInBalance` per account, merge duplicate accounts, and classify credit-card bill payments and own-account transfers as **Transfers** (excluded from 50/30/20 spending totals, analytics, and alerts, with one-click flip/confirm actions in the Ledger).
- **Financial Health Score (`0–100`):** Computes a weighted score across savings rate, bucket compliance, spend stability, subscription load, and outlier control (`health_score.py`), paired with a **6-Month Score Trend** chart in Spend Analytics (`/api/analytics/health-score`).
- **Voice Quick-Add (`VoiceQuickAddModal`):** Speak or type natural phrases (e.g., *"₹120 for autos"*, *"spent 250 on lunch"*) via the Web Speech API to auto-fill amount, bucket, subcategory, date, note, and account.
- **Transactions, Auto-Categorization & Uncategorized Resolver:** Full ledger with filtering by account, transaction type (`Expenses`, `Income`, `Transfers`), bucket, and category; custom subcategories; balance masking; automatic categorization for confident bank captures; and **Remember for future payments** merchant memory.
- **AI Assistant (`AI Assistant` tab):** Signed-in users (with 18+ AI consent) can ask read-only questions about spending, remaining budget and pace, accounts, transfers, Health Score, subscriptions, goals, merchant totals, and in-app navigation, plus preview and confirm **in-chat bucket/category edits** (`PATCH /api/transactions/{ledger_id}/category`). Replaced `Settings` in the mobile bottom bar (`Settings` remains in the top-left menu and desktop sidebar).
- **Chat Limits & Privacy Modes:** Defaults to 30 messages per rolling minute and 30 per IST day per account. Supports keyless local fallback (`LLM_PROVIDER=fake`) as well as configured Gemini/Groq/Ollama routing without storing or sharing full account numbers.
- **Subscriptions Tracker:** Tracks OTT and recurring bills (`Netflix`, `Spotify`, `Prime Video`, etc.), merges recurring ledger items, flags forgotten subscriptions (`> 30` days), and alerts before due dates.
- **Savings Goals & Investments:** Split-linked savings goals with ETA calculations and contribution injections, plus `Chart.js` asset allocation tracking across canonical asset classes and 12% CAGR 5-year projections.
- **Spend Analytics:** Interactive `Chart.js` visualizations comparing actual vs. target allocation, subcategory spending, 3-month MoM trends, top 3 categories, and food-delivery metrics.
- **Monthly Wealth Audit & Exports:** Compliance scoring (`COMPLIANT` / `WARNING` / `NON-COMPLIANT`), browser print-to-PDF (`@media print`), and server-generated **ReportLab PDF** passbook statements + **python-pptx** `.pptx` presentations using short-lived 60-second `dl_token` links.
- **Offline Guest Mode, Bug Reports & Security Hardening:** Interactive 9-step walkthrough tour, zero-network local Guest Mode (`localStorage`), rate-limited **Report a Bug** feedback flow (`/api/feedback/bugs`), dedicated `/privacy`, `/terms`, and 404 routes (`LegalPage`, `NotFoundPage`), React `ErrorBoundary`, and strict OWASP security headers/CSP in `backend/main.py`.
- **Admin Console (`/admin`):** Role-protected (`require_admin`) platform analytics view covering aggregate user demographics and non-admin spend totals.

### Native Android Companion App (`android/`)
- **Thin WebView Shell & Encrypted Auth (`MainActivity.kt`, `ApiClient.kt`):** Hosts the deployed app over HTTPS with `AndroidBridge`, stores the session JWT in hardware-backed `EncryptedSharedPreferences`, supports `DownloadManager` PDF/PPTX downloads via `?dl_token=...`, and shows cold-start loading and retry states.
- **Instant Offline Overlay (`QuickPeek.kt`, `OverlayService.kt`):** Evaluates `autoSkipPatterns` (*interest, refund, reversal, cashback*), filters traps (*OTPs, promos, declines, balance alerts*), and pops up `"₹<amount> spent"` offline with `Need / Want / Savings` quick buttons and 5-second auto-dismiss.
- **Offline Queue & WorkManager Sync (`SmsReceiver.kt`, `NotifListenerService.kt`, `SyncWorker.kt`):** Captures bank SMS/notifications, queues raw captures offline in `SharedPreferences` (`MoneyWiseQueuePrefs`), preserves queued items across `401` expiry for seamless upload after re-login, and uploads via `WorkManager` with exponential backoff to FastAPI `/api/ingest`.
- **Authoritative Server Parsing, Multi-Account & Alerts:** Backend `bank_parsers.py` parses 6 banks (**SBI**, **HDFC**, **Axis**, **Canara**, **Union Bank / Vyom**, **SuperMoney**), extracts bank + card/account last-4 + `"Avl Bal"`, auto-creates new accounts (`needsSetup`) or pairs transfers, enforces per-account 5-second deduplication (`capture_id` + `capture_aliases`), and returns `savings_warning` threshold alerts.

---

## Project Structure

```text
byox_team_03/
├── .github/workflows/
│   ├── build-apk.yml            # Builds HTTPS APK & publishes to GitHub Releases
│   └── ci.yml                   # Runs pytest, Vitest, Vite build & Android unit tests
├── api/
│   └── index.py                 # Vercel Python serverless ASGI entrypoint
├── android/                     # Slim Kotlin Android companion (Gradle 8.2 wrapper)
│   └── app/src/main/java/com/moneywise/
│       ├── api/ApiClient.kt     # EncryptedSharedPreferences JWT + offline queue + /api/ingest
│       ├── notifications/       # SmsReceiver, NotifListenerService, QuickPeek
│       ├── overlay/             # Instant 5-second categorization overlay
│       ├── permissions/         # Overlay, Notification Listener & SMS permission helpers
│       ├── sync/SyncWorker.kt   # WorkManager retry & savings_warning SMS/notifications
│       └── MainActivity.kt      # WebView host, cold-start UI, AndroidBridge & DownloadManager
├── backend/
│   ├── alembic/                 # Alembic migrations (0001_initial.py -> 0008_bug_reports.py)
│   ├── routers/                 # FastAPI routers (accounts, admin, analytics, auth, budgets, categorization, chat, feedback, goals, ingest, reports, subscriptions, transactions, user_data)
│   ├── services/                # Bank parsers, transfer detector, categorizer, chat, health score, rate limiting, 50/30/20 math, PDF & PPTX generators
│   ├── cli.py                   # promote-admin / demote-admin CLI (direct/unpooled DB URL)
│   ├── database.py              # Engine (SQLite / Postgres / Neon PgBouncer), safety checks
│   ├── main.py                  # FastAPI app, API routes first + same-origin SPA fallback
│   ├── models.py                # Normalized SQLAlchemy ORM tables
│   ├── schemas.py               # Pydantic v2 schemas
│   └── security.py              # Argon2 hashing, single-purpose JWTs (access / dl_token), RBAC
├── docker/
│   └── entrypoint.sh            # Runs `alembic upgrade head` loudly before starting Uvicorn
├── frontend/                    # Vite + React SPA with local @fontsource fonts & Chart.js
├── shared/fixtures/             # Shared JSON fixtures verified by both pytest & Android JUnit
├── docs/                        # Architecture decisions, verification report & screenshots
├── Dockerfile                   # Multi-stage build (Node frontend build -> non-root Python runtime)
├── docker-compose.yml           # Single-command FastAPI + React + Postgres stack with persistent volume
├── vercel.json                  # Vercel static frontend build + /api rewrites + SPA fallback
├── pyproject.toml               # Python runtime dependencies for Vercel
└── .env.example                 # Placeholder environment template (never commit secrets)
```

---

## Getting Started

### Prerequisites
- **Docker** and **Docker Compose** *(recommended — zero manual Python/Node setup needed)*

### 1. Configure Environment Variables
```bash
cp .env.example .env
```
Edit `.env` and set strong random values for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (minimum 32 characters; e.g. `python -c "import secrets; print(secrets.token_hex(32))"`), and set `CORS_ORIGINS=http://localhost:8000`.

### 2. Start the Full Stack (One Command)
```bash
docker compose up --build
```
- **App & API URL:** `http://localhost:8000`
- **Admin Console:** `http://localhost:8000/admin`
- **Health Check:** `http://localhost:8000/health`

Docker automatically boots PostgreSQL, runs `alembic upgrade head`, builds and serves the React SPA from FastAPI on the same origin, and persists database data in the `postgres_data` volume.

### 3. Promote Your First Admin User
Register your account in the web UI first, then promote it inside the running container:
```bash
docker compose exec app python -m backend.cli promote-admin <username>
# To revoke admin access immediately:
docker compose exec app python -m backend.cli demote-admin <username>
```

> **Security Note (`ADMIN_USERNAMES` & Public Deployments):** Startup sync only promotes **already-existing** users listed in `ADMIN_USERNAMES` via a single atomic `UPDATE` and never auto-promotes during `/api/auth/register` or `/api/auth/login`. On any public deployment (Docker or Vercel), **leave `ADMIN_USERNAMES` empty** to prevent username-squatting risk and promote admins explicitly via `python -m backend.cli promote-admin <username>` against the direct database URL.

<details>
<summary>For developers (local venv, Vite dev server, tests &amp; local APK builds)</summary>

#### Local Backend Quick-Start (SQLite)
```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn backend.main:app --reload --port 8000
```
- **SQLite vs. Alembic:** In local `development` mode with `sqlite:///...`, FastAPI calls `Base.metadata.create_all()` automatically on startup for zero-friction quick-start and isolated `pytest` fixtures. In **production** (Docker and Vercel), `create_all()` never runs — schema changes are managed exclusively by **Alembic** (`alembic upgrade head`).

#### Local Frontend Dev Server
```bash
cd frontend
npm install
npm run dev   # Opens http://localhost:5173 (proxies /api/* and /health to :8000)
```

#### Test Suites
```bash
# Backend tests (auth, 50/30/20 fixtures, ingest/parsers, reports, Alembic schema parity, SPA routing)
pytest -v

# Frontend tests (Vitest shared fixtures & AndroidBridge) + production bundle
npm --prefix frontend test
npm --prefix frontend run build

# Android unit tests (QuickPeek 18 shared fixtures + 401 offline queue recovery)
cd android
./gradlew testDebugUnitTest --no-daemon --console=plain
```

#### Local Physical-Device APK Build & USB Debug (`adb`)
Requires **JDK 17** and **Android SDK API 34** (`platform-tools`, `build-tools;34.0.0`, `platforms;android-34`):
```bash
adb reverse tcp:5173 tcp:5173
adb reverse tcp:8000 tcp:8000
cd android
./gradlew testDebugUnitTest assembleDebug "-PMONEYWISE_DASHBOARD_URL=http://127.0.0.1:5173/" --no-daemon --console=plain
adb install -r app/build/outputs/apk/debug/app-debug.apk
```
*(Or replace `127.0.0.1` with `http://<YOUR_LAN_IP>:5173/` when running Vite/Uvicorn bound to `0.0.0.0`. Debug builds enable cleartext HTTP automatically only when `MONEYWISE_DASHBOARD_URL` uses `http://`.)*

</details>

---

## API Endpoints

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | Create user account (Argon2id hash) and return JWT |
| `POST` | `/api/auth/login` | Public | Verify credentials and return JWT |
| `GET` | `/api/user/data` | Bearer JWT | Fetch user profile, transactions, investments, subscriptions, goals, and preferences |
| `POST` | `/api/user/data` | Bearer JWT | Save profile and preferences plus explicit ledger creates, edits, and deletes with row-version checks |
| `GET` / `POST` | `/api/accounts` | Bearer JWT | List or create bank/card/wallet accounts (`last4` masked) |
| `PATCH` / `POST` | `/api/accounts/{id}`, `/{target_id}/merge`, `/{id}/deactivate` | Bearer JWT | Rename, toggle budget/balance flags, merge duplicates, or deactivate accounts |
| `PUT` / `DELETE` | `/api/chat/consent` | Signed-in user | Grant or withdraw 18+ AI Assistant consent |
| `POST` | `/api/chat`, `/api/chat/search/index`, `/api/chat/search` | Signed-in user with consent | Answer MoneyWise questions and manage keyword search indexing |
| `PATCH` | `/api/transactions/{ledger_id}/category` | Signed-in user with consent | Confirm or cancel an AI Assistant bucket/category change |
| `POST` / `PATCH` | `/api/transaction/add`, `/api/transactions/{id}/kind`, `/transfers/confirm` | Bearer JWT | Web quick-add, flip `transfer`/`expense`/`income` kind, or confirm/dismiss transfer pairs |
| `POST` | `/api/ingest` | Bearer JWT | Authoritative Android SMS/notification parser, account matching, dedupe & `savings_warning` |
| `GET` / `POST` | `/api/categorization/suggestions`, `/api/categorization/remember` | Bearer JWT | Read-only category suggestions (`Auto`) and per-merchant preference memory |
| `GET` | `/api/analytics/health-score` | Bearer JWT | Compute weighted `0–100` Financial Health Score & 6-month trend |
| `GET` | `/api/budgets/summary` | Bearer JWT | Unified `effective_income` 50/30/20 dashboard, audit, and investment metrics |
| `PUT` | `/api/budgets/splits` | Bearer JWT | Update income and 50/30/20 allocation percentages |
| `POST` | `/api/budgets/splits/normalize` | Public | Compute auto-balanced 50/30/20 slider values |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/goals`, `/api/goals/{id}`, `/api/goals/{id}/contribute` | Bearer JWT | Savings Goals CRUD (`100%` split cap) and extra savings injections |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/subscriptions`, `/api/subscriptions/{id}`, `/api/subscriptions/{id}/mark-used` | Bearer JWT | Tracked & ledger-merged subscriptions CRUD and usage tracking |
| `POST` | `/api/report/token` | Bearer JWT | Issue a single-purpose 60-second `dl_token` for report downloads |
| `GET` | `/api/report/pdf` | Bearer JWT or `?dl_token=` | Generate multi-page dark ReportLab PDF financial statement |
| `GET` | `/api/report/pptx` | Bearer JWT or `?dl_token=` | Generate 3-slide 16:9 PowerPoint (`.pptx`) monthly wealth audit |
| `POST` / `GET` | `/api/feedback/bugs` | Optional / Admin JWT | Rate-limited user bug report submission and admin list |
| `GET` | `/api/admin/analytics` | Admin JWT | Non-admin aggregated platform analytics (`403` for standard users) |
| `GET` | `/api/meta/constants` | Public | Canonical `INVESTMENT_ASSET_TYPES`, bucket categories & threshold levels |
| `GET` | `/health` | Public | Database connectivity and application health check |

---

## Deployment

MoneyWise supports **two production deployment paths** sharing the same React + FastAPI codebase, PostgreSQL schema, and strict production safety checks:

### (a) Docker Container Deployment
- **Configuration:** Root [`Dockerfile`](Dockerfile) builds `frontend/dist` in Node 20 and runs Uvicorn as a non-root user (`moneywise`) in Python 3.12 with an HTTP `/health` check. [`docker-compose.yml`](docker-compose.yml) runs `app` + `postgres:16-alpine` with the persistent `postgres_data` volume.
- **Startup Migrations:** [`docker/entrypoint.sh`](docker/entrypoint.sh) runs `alembic upgrade head` automatically on every container start (idempotent on restarts, failing loudly if migration errors occur).
- **Required Environment Variables:** `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `JWT_SECRET_KEY` (`>= 32` chars), `CORS_ORIGINS` (e.g. `https://moneywise.yourdomain.com`, never `*`), and `ADMIN_USERNAMES` (keep empty in production). Any container platform (Render, Fly.io, Railway, VPS) can deploy the `Dockerfile` directly by injecting `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `JWT_SECRET_KEY`, and `CORS_ORIGINS`.

### (b) Vercel + Hosted Neon Postgres Deployment
- **Routing & Assets:** [`vercel.json`](vercel.json) builds `frontend/dist` for the Vercel CDN, routes `/api/*` and `/health` to the Python ASGI entrypoint at [`api/index.py`](api/index.py) (excluding frontend/Android/test files via `excludeFiles`), and rewrites all non-API paths to `/index.html` so `/admin` refreshes cleanly. Dependencies live in [`pyproject.toml`](pyproject.toml).
- **Database Variables (Neon via Vercel Marketplace):**
  - `DATABASE_URL` *(or Marketplace-injected `POSTGRES_URL`)* — **Pooled** PgBouncer URL (`sslmode=require`) used by the running serverless app (`NullPool` + disabled psycopg3 auto-prepared statements for transaction-pool safety).
  - `DATABASE_URL_UNPOOLED` *(or Marketplace-injected `POSTGRES_URL_NON_POOLING`)* — **Direct (unpooled)** URL used manually from your workstation for Alembic migrations and `python -m backend.cli`.
- **One-Time & Schema-Change Migrations:** Vercel builds do **not** run database migrations automatically, and the production runtime never runs DDL on cold starts. Run Alembic manually from your laptop whenever setting up a fresh database or pulling schema changes:
  ```bash
  # Point DATABASE_URL_UNPOOLED to your Neon Direct Connection string (never commit this URL!)
  DATABASE_URL_UNPOOLED="postgresql+psycopg://USER:PASS@EP-DIRECT.../neondb?sslmode=require" alembic upgrade head
  ```
- **Promoting an Admin on Vercel + Neon:**
  ```bash
  DATABASE_URL_UNPOOLED="postgresql+psycopg://USER:PASS@EP-DIRECT.../neondb?sslmode=require" python -m backend.cli promote-admin <username>
  ```
- **Cold Starts & Platform Limits:** Static frontend assets load directly from Vercel's CDN; after idle periods, the first API request will be slower while Neon wakes from scale-to-zero and the Python function cold-starts. ReportLab PDF and `python-pptx` generation fit cleanly within Vercel Hobby limits (`500 MB` Python bundle limit vs. `~115 MB` dependencies, `300s` max duration, `4.5 MB` payload cap).
- **Required Vercel Environment Variables:** `APP_ENV=production`, `DATABASE_URL` (pooled Neon URL with `sslmode=require`), `JWT_SECRET_KEY` (`>= 32` random chars), `CORS_ORIGINS` (your `https://<vercel-domain>` URL, never `*`), and `ADMIN_USERNAMES` (empty).

### Publishing the Android APK via GitHub Actions

1. Review and merge the app changes into `main`. In Vercel, check that the production deployment is **Ready** and serves the merged commit. Verify signed-in AI Assistant flows and test a fresh supported bank capture on a phone. Remembered merchant preferences, in-chat category edits, multi-account tracking, and bug reports require running Alembic migrations through head (`0008_bug_reports`).
2. Check the GitHub Actions repository variable `MONEYWISE_URL` under **Settings → Secrets and variables → Actions → Variables**. It supplies the HTTPS dashboard and capture API URL baked into the APK. Use the live production origin, such as `https://byox-team-03.vercel.app`.
3. Open **Actions → Build Android APK → Run workflow**, select `main`, and start the build. The workflow also runs automatically when a push to `main` touches Android files or the shared bank parser fixture. It runs Android unit tests, builds the HTTPS-only `app-debug.apk`, and publishes it under a tag containing the date, commit, and run number. [Workflow](.github/workflows/build-apk.yml)
4. Check **Releases** for the APK and verify that the tag points to the tested commit. Update the release title and notes to describe the features, access rules, and install steps. The tag identifies a source snapshot. The APK's displayed Android version comes from Gradle.
5. Download the release APK on a phone, install it, and sign in. The WebView loads the live Vercel app, so later server and web updates at that URL appear in an existing compatible APK.
