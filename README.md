<h1 align="center">MoneyWise: Personal Wealth &amp; Manager</h1>

<p align="center">
  <strong>Personal Finance &amp; 50/30/20 Wealth Engine — Know Where Every Rupee Goes</strong>
</p>

<p align="center">
  <a href="https://byox-team-03.vercel.app/"><img src="https://img.shields.io/badge/Live%20App-Vercel-000000?style=for-the-badge&logo=vercel" alt="Live App on Vercel"></a>
  <a href="https://github.com/darshkeshav18/byox_team_03/releases"><img src="https://img.shields.io/github/v/release/darshkeshav18/byox_team_03?style=for-the-badge&label=Android%20APK&color=6366f1" alt="Android APK Latest Release"></a>
  <img src="https://img.shields.io/badge/Backend-FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Frontend-React%20%2B%20Vite-3b82f6?style=for-the-badge&logo=react&logoColor=white" alt="React + Vite">
  <img src="https://img.shields.io/badge/Android-Kotlin-7f52ff?style=for-the-badge&logo=kotlin&logoColor=white" alt="Android Kotlin">
  <img src="https://img.shields.io/badge/Container-Docker-2496ed?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>

**MoneyWise** helps you track everyday spending, manage multiple bank and credit card accounts without double-counting bills, and stay on top of your monthly budget using a customizable **50/30/20 rule** (*Needs / Wants / Savings*).

It works both on the **web** and as a lightweight **Android companion app** that automatically reads bank SMS & payment alerts offline and turns them into organized ledger entries.

> Built with **FastAPI + SQLAlchemy + React + Kotlin**, evolved from the original [Money_wise](https://github.com/darshkeshav18/Money_wise) project.

---

## Quick Navigation
- [Try It Live](#try-it-live)
- [What You Can Do](#what-you-can-do)
- [Screenshots](#screenshots)
- [Android App Install Guide](#android-app-install-guide)
- [Run Locally](#run-locally)
- [Project Layout & Technical Reference](#project-layout--technical-reference)
- [Deployment](#deployment)

---

## Try It Live

- **Web App:** [byox-team-03.vercel.app](https://byox-team-03.vercel.app/)
  *(Click **Continue as Guest** to explore offline immediately without signing up, or create an account to sync across devices.)*
- **Android App:** [Download Latest APK from GitHub Releases](https://github.com/darshkeshav18/byox_team_03/releases)

*(If the app hasn't been used recently, the first request may take a few seconds while the cloud database wakes up.)*

---

## What You Can Do

### Budget & Multi-Account Clarity
- **Smart 50/30/20 Budget Splits:** Set your monthly income and profession (*Salaried, Freelancer, Business Owner, Student, or Others*). Auto-balancing sliders adjust *Needs / Wants / Savings* and show a **safe daily spending allowance** for the rest of the month.
- **Multiple Accounts & Credit Cards (`Accounts`):** Track SBI, Axis, HDFC, Canara, Union Bank, credit cards, and wallets separately—updating balances automatically from `"Avl Bal"` SMS alerts and letting you choose which accounts count toward your shared budget.
- **No Double-Counted Card Bills:** Credit card purchases count once when you spend; paying the card bill later is automatically marked as a **Transfer** so it never inflates your spending totals. You can flip any entry between *Transfer* and *Expense* in one tap.
- **Early Overspend Warnings:** Get threshold alerts (`30%–100%`) when *Needs* or *Wants* heat up, plus upcoming renewal reminders.

### Zero-Effort Logging (Android + Web)
- **Instant Android SMS Overlay:** When a bank alert arrives (`SBI`, `HDFC`, `Axis`, `Canara`, `Union Bank`, `SuperMoney`), a quick `"₹<amount> spent"` popup lets you tap **Need**, **Want**, or **Savings** in one second—even without internet. Offline captures queue safely on your phone and sync once online.
- **Auto-Categorization & Merchant Memory:** Confident bank alerts are categorized automatically, while unclear ones wait in an *Uncategorized* resolver. Choosing **Remember for future payments** saves your preference for that merchant.
- **Voice Quick-Add:** Tap the mic on the web dashboard and say something natural like *"₹120 for autos"* or *"spent 250 on lunch"*—MoneyWise fills in the amount, bucket, category, and account automatically.

### AI Assistant, Health Score & Reports
- **AI Assistant (`AI Assistant` tab):** Signed-in users (after accepting 18+ AI consent) can ask plain-English questions about spending, remaining budgets, accounts, transfers, goals, and subscriptions—and even move a misfiled transaction between buckets right inside the chat.
- **Financial Health Score (`0–100`):** Grades your monthly habits across savings rate, budget compliance, spend stability, subscription load, and outliers, plotted alongside a **6-month trend chart**.
- **Subscriptions, Goals & Investments:** Merge recurring bills with OTT trackers (flagging unused ones after 30 days), track linked savings goals with ETAs, and view 5-year investment projections.
- **One-Tap Exports (`Monthly Audit`):** Download a clean multi-page **PDF financial statement** or a 3-slide **PowerPoint (`.pptx`)** audit report, or print directly from the browser.

### Privacy & Reliability
- **Offline Guest Mode & 9-Step Tour:** Try the full budgeting workflow locally in your browser with zero account required, guided by a 9-step walkthrough.
- **Feedback, Legal & Security:** Includes built-in **Report a Bug**, `/privacy` and `/terms` pages, role-protected `/admin` analytics, Argon2 password hashing, encrypted Android JWT storage, and strict HTTP security headers.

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

## Android App Install Guide

The Android companion wraps the live web app and adds background SMS/notification capture.

1. Open [**Releases**](https://github.com/darshkeshav18/byox_team_03/releases) on your Android phone and download **`app-debug.apk`**.
2. Allow **Install unknown apps** for your browser/file manager if prompted, then install.
3. Open **MoneyWise** and sign in with your account.
4. Grant the prompted permissions: **Notification Access**, **Display over other apps** (for the instant categorization popup), and **SMS / Notifications**.

<details>
<summary>Troubleshooting Play Protect &amp; Android 13+ Restricted Settings</summary>

- **Google Play Protect ("Unknown app"):** Because builds come directly from GitHub Releases rather than the Play Store, tap **More details → Install anyway**.
- **Android 13+ Grayed-Out Toggles ("Restricted setting"):**
  1. Tap the restricted toggle once so the notice appears, then tap **OK**.
  2. Open **Phone Settings → Apps → See all apps → MoneyWise**.
  3. Tap **⋮** (top-right) → **Allow restricted settings** and unlock with your PIN/biometrics.
  4. Return to Notification Access / Permissions and turn MoneyWise on.
- **Updating an existing install:** Android requires matching signing keys; make sure offline captures have synced before uninstalling and reinstalling if needed.

</details>

---

## Run Locally

### Option 1: Docker (Easiest — 1 Command)
Requires **Docker** and **Docker Compose**.

```bash
cp .env.example .env
```
Open `.env` and set strong values for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (32+ characters), plus `CORS_ORIGINS=http://localhost:8000`. Then run:

```bash
docker compose up --build
```
- **Web App & API:** `http://localhost:8000`
- **Admin Console:** `http://localhost:8000/admin`
- **Health Check:** `http://localhost:8000/health`

Docker starts Postgres, applies all database migrations automatically, and serves the React frontend from FastAPI.

*(Optional)* Promote a registered user to admin:
```bash
docker compose exec app python -m backend.cli promote-admin <username>
```

<details>
<summary>Option 2: Manual Dev Setup (Python + Vite), Test Suites &amp; USB APK Debugging</summary>

#### Backend (Local SQLite)
```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn backend.main:app --reload --port 8000
```
*Note: In `APP_ENV=development` with SQLite, tables auto-create on startup. Production (Docker/Vercel) uses Alembic migrations (`0001`–`0008`) only.*

#### Frontend (Vite Dev Server)
```bash
cd frontend
npm install
npm run dev   # Opens http://localhost:5173 (proxies /api/* to :8000)
```

#### Run All Tests
```bash
pytest -v                       # Backend tests
npm --prefix frontend test      # Frontend Vitest suite
npm --prefix frontend run build # Production bundle check
cd android && ./gradlew testDebugUnitTest --no-daemon --console=plain
```

#### USB Debug APK (`adb` + JDK 17 + Android SDK 34)
```bash
adb reverse tcp:5173 tcp:5173
adb reverse tcp:8000 tcp:8000
cd android
./gradlew testDebugUnitTest assembleDebug "-PMONEYWISE_DASHBOARD_URL=http://127.0.0.1:5173/" --no-daemon --console=plain
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

</details>

---

## Project Layout & Technical Reference

```text
byox_team_03/
├── .github/workflows/    # CI checks (ci.yml) & automated APK builds (build-apk.yml)
├── api/index.py          # Vercel serverless FastAPI entrypoint
├── android/              # Kotlin Android WebView shell, SMS/notification listeners, WorkManager sync
├── backend/
│   ├── alembic/          # Database migrations (0001_initial.py -> 0008_bug_reports.py)
│   ├── routers/          # API routes (auth, user_data, accounts, transactions, ingest, categorization, chat, analytics, budgets, goals, subscriptions, reports, feedback, admin)
│   └── services/         # Bank parsers, transfer detection, categorizer, chat engine, health score, PDF/PPTX exports
├── frontend/             # React + Vite SPA, Chart.js analytics, offline Guest Mode
├── shared/fixtures/      # Cross-platform JSON test fixtures (Python + JS + Kotlin)
├── docs/                 # Feature specs, architecture decisions, handoff notes & screenshots
├── Dockerfile            # Multi-stage Node + Python production container
├── docker-compose.yml    # Local App + Postgres setup
└── vercel.json           # Vercel build, API routing & SPA rewrites
```

<details>
<summary>API Endpoints Reference (Click to expand)</summary>

| Method | Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register`, `/api/auth/login` | Public | Register or log in (Argon2id + JWT) |
| `GET` / `POST` | `/api/user/data` | Bearer JWT | Load and version-safely sync profile, ledger, goals & prefs |
| `GET` / `POST` / `PATCH` | `/api/accounts`, `/{id}`, `/{target_id}/merge`, `/{id}/deactivate` | Bearer JWT | Manage multiple bank/card accounts and merge duplicates |
| `POST` / `PATCH` | `/api/transaction/add`, `/api/transactions/{id}/kind`, `/transfers/confirm` | Bearer JWT | Web quick-add, flip transfer/expense kind, confirm transfer pairs |
| `POST` | `/api/ingest` | Bearer JWT | Authoritative Android capture parsing, dedupe & alerts |
| `GET` / `POST` | `/api/categorization/suggestions`, `/api/categorization/remember` | Bearer JWT | Category suggestions (`Auto`) and remembered merchant rules |
| `PUT` / `DELETE` | `/api/chat/consent` | Signed-in user | Grant or withdraw 18+ AI Assistant consent |
| `POST` | `/api/chat`, `/api/chat/search/index`, `/api/chat/search` | Consent user | Ask AI Assistant questions and search ledger |
| `PATCH` | `/api/transactions/{ledger_id}/category` | Consent user | Confirm or cancel in-chat category edits |
| `GET` | `/api/analytics/health-score` | Bearer JWT | Weighted `0–100` Financial Health Score & 6-month trend |
| `GET` / `PUT` / `POST` | `/api/budgets/summary`, `/splits`, `/splits/normalize` | JWT / Public | 50/30/20 metrics and auto-balancing split helper |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/goals`, `/api/goals/{id}/contribute` | Bearer JWT | Savings Goals CRUD (`100%` split cap) |
| `GET` / `POST` / `PUT` / `DELETE` | `/api/subscriptions`, `/{id}/mark-used` | Bearer JWT | Recurring bills & usage tracking |
| `POST` / `GET` | `/api/report/token`, `/pdf`, `/pptx` | JWT / `dl_token` | Generate ReportLab PDF & PowerPoint (`.pptx`) exports |
| `POST` / `GET` | `/api/feedback/bugs` | Optional / Admin | Submit or review bug reports |
| `GET` | `/api/admin/analytics`, `/api/meta/constants`, `/health` | Admin / Public | Admin platform metrics, categories metadata & health check |

</details>

---

## Deployment

MoneyWise runs cleanly on either **Docker** (`Dockerfile` + `docker-compose.yml`) or **Vercel + Neon Postgres** (`vercel.json` + `api/index.py`).

<details>
<summary>Vercel + Neon Postgres &amp; Android APK Release Steps</summary>

1. **Vercel Environment Variables:**
   - `APP_ENV=production`
   - `DATABASE_URL` *(or Marketplace `POSTGRES_URL`)* — **Pooled** Neon connection string (`sslmode=require`)
   - `JWT_SECRET_KEY` — 32+ random characters
   - `CORS_ORIGINS` — your exact `https://<app>.vercel.app` URL (never `*`)
   - `ADMIN_USERNAMES` — keep **empty** in production; promote admins via CLI instead.
2. **Run Database Migrations Manually (after schema changes):**
   Vercel builds do not run DDL automatically. Use your **direct unpooled** Neon URL from your terminal (never commit it):
   ```bash
   DATABASE_URL_UNPOOLED="postgresql+psycopg://USER:PASS@EP-DIRECT.../neondb?sslmode=require" alembic upgrade head
   ```
   *(Current migration head: `0008_bug_reports`. Same `DATABASE_URL_UNPOOLED` works with `python -m backend.cli promote-admin <username>`.)*
3. **Publish a New Android APK:**
   Set the GitHub Actions variable `MONEYWISE_URL` to your live HTTPS Vercel URL (e.g., `https://byox-team-03.vercel.app`), verify Vercel's production build is **Ready**, and run **Actions → Build Android APK** ([`.github/workflows/build-apk.yml`](.github/workflows/build-apk.yml)). It builds and publishes `app-debug.apk` automatically to **GitHub Releases**.

</details>
