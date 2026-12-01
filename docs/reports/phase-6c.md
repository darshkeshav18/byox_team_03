# Phase 6c Report — Settings, Onboarding Modals, 9-Step Tour, Guest Mode & Admin Console

**Git Tag:** `phase-6c-done` (on `main`)  
**Scope Completed:** `SettingsTab`, `AccountAggregatorModal`, `StatementUploadModal`, full 9-step walkthrough tour (`TourTooltip`), strictly offline `localStorage`-backed Guest Mode, and RBAC-protected `/admin` Console (`/admin.html` redirect + Sign-In + `403 Admin access required` card + full analytics with zero pre-auth flash).

---

## 1. Files Changed / Added

- `frontend/src/lib/api.js` — Added `fetchAdminAnalytics(token)` calling `GET /api/admin/analytics` with `Authorization: Bearer <token>`.
- `frontend/src/styles/style.css` — Ported `.admin-container`, `.admin-header`, `.admin-stats-grid`, `.stat-box`, `.admin-main-grid`, `.dist-row`, `.bar-wrapper`, `.bar-fill` rules from original `admin.html`.
- `frontend/src/components/AccountAggregatorModal.jsx` — 2-step Account Aggregator consent OTP modal (`#modal-aa-sim`, phone -> 6-digit OTP -> verified).
- `frontend/src/components/StatementUploadModal.jsx` — Bank statement file upload dropzone modal (`#modal-statement-upload`, PDF/CSV/XLS).
- `frontend/src/components/OnboardingScreen.jsx` — Replaced Phase 6a onboarding placeholders with live `AccountAggregatorModal` & `StatementUploadModal` flows.
- `frontend/src/components/TourTooltip.jsx` — Reusable 9-dot walkthrough tooltip card (`#tour-step-1`..`#tour-step-9`) + `TOUR_STEPS_META`.
- Tour Integration (`DashboardTab.jsx`, `ExpensesTab.jsx`, `SubscriptionsTab.jsx`, `GoalsTab.jsx`, `InvestmentsTab.jsx`, `InsightsTab.jsx`, `ReportTab.jsx`, `SettingsTab.jsx`) — Wired steps 1–9 across every tab.
- `frontend/src/components/SettingsTab.jsx` — Income & lock-step 50/30/20 sliders, SMS alert phone, Overspend/Renewal/SMS Consent/Tooltips toggles, and `Clear All Data` database reset.
- `frontend/src/components/AdminPage.jsx` — Zero-flash `/admin` page handling unauthenticated Sign-In, `401` reset, `403` `"Admin access required"` card, and authorized Admin Analytics view.
- `frontend/src/App.jsx` — Wired 9-step tour state machine, `SettingsTab` handlers, strict Guest Mode zero-API guards, and `AdminPage` (`/admin.html -> /admin` `replaceState` preserved).
- `frontend/src/lib/__tests__/budgetMathAndBridge.test.js` — Added Phase 6c Vitest tests for `TOUR_STEPS_META` (`1..9`) and `fetchAdminAnalytics` `403` handling.
- `docs/DECISIONS.md` — Recorded Phase 6c design decisions (Step 6 repair, zero-API Guest guard, Admin formatting fix).
- `docs/parity/phase6c/` — 8 synthetic side-by-side & RBAC screenshots (`orig-tour-step1-dark.png`, `new-tour-step1-dark.png`, `orig-settings-dark.png`, `new-settings-dark.png`, `orig-admin-dark.png`, `new-admin-dark.png`, `new-admin-signin-dark.png`, `new-admin-forbidden-dark.png`).
- `README.md` — Updated repo tree & phase status for Phase 6c completion.

---

## 2. How to Run & Verify
```bash
# Backend
uvicorn backend.main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev
```
- **Vitest (`npm --prefix frontend test`):** `11 passed (11)` in `3.87s`.
- **Vite Production Build (`npm --prefix frontend run build`):** Built cleanly (`vite v5.4.21`):
  - `dist/index.html`: `0.46 kB` (`gzip: 0.31 kB`)
  - `dist/assets/index-*.css`: `46.29 kB` (`gzip: 8.75 kB`)
  - `dist/assets/index-*.js`: `494.97 kB` (`gzip: 154.09 kB`)
- **Backend Tests (`pytest -q`):** `28 passed, 1 warning` (unchanged since Phase 5; re-verify cleanly before tagging Phase 7).

---

## 3. Live Chrome CDP Flow Checks (`verify_phase6c.py`)
All flows verified against FastAPI (`:8000`) + Vite (`:5173`) and compared side-by-side with `Money_wise` (`:3100`):
1. **Guest Mode Zero Network Requests:** Continued as Guest -> AA Consent Modal (`9876543210` / `123456`) -> completed all 9 tour steps -> updated Settings (`₹1,00,000`, `60%` Needs) -> reloaded page -> confirmed `₹1,00,000` persisted in `localStorage`. Total requests matching `/api/`: **`0 []`**.
2. **9-Step Tour Walkthrough:** Verified Steps `1..9` (`Remaining Balance` → `Modify Budget & System`) advance cleanly on every `"Got It"` click and finish back on Dashboard with `tourCompleted: true`.
3. **Database Reset (`Clear All Data`):** Confirmed dialog wiped `localStorage` and returned cleanly to the Sign-In view.
4. **Admin RBAC & Redirects:**
   - Visiting `/admin.html` redirected cleanly to `/admin` and rendered Admin Sign-In with zero analytics DOM (`ANALYTICS_DOM_WHEN_UNAUTH: False`).
   - Signing in as standard user `reg_31357` displayed `"Admin access required"` (`#admin-forbidden-card`) with zero analytics DOM (`HAS_STATS_403: False`).
   - Promoting `adm_31357` via `python -m backend.cli promote-admin adm_31357` and signing in rendered live analytics (`Active User Base: 4 (3 standard • 1 admin)`, `Average Monthly Income: ₹53,333`, `Cumulative Outflows: ₹1,03,516`, `Cumulative Asset Value: ₹32,000`).

---

## 4. Visual Parity Screenshots & Observed Differences (`docs/parity/phase6c/`)

| View | Original (`Money_wise`) | New React (`Phase 6c`) |
| :--- | :--- | :--- |
| Tour Step 1 | `docs/parity/phase6c/orig-tour-step1-dark.png` | `docs/parity/phase6c/new-tour-step1-dark.png` |
| System Settings | `docs/parity/phase6c/orig-settings-dark.png` | `docs/parity/phase6c/new-settings-dark.png` |
| Admin Console (Authorized) | `docs/parity/phase6c/orig-admin-dark.png` | `docs/parity/phase6c/new-admin-dark.png` |
| Admin Sign-In (Unauthenticated) | *(Unauthenticated access was open in original)* | `docs/parity/phase6c/new-admin-signin-dark.png` |
| Admin Forbidden (`403`) | *(None in original)* | `docs/parity/phase6c/new-admin-forbidden-dark.png` |

**Observed Differences / Deviations vs Original:**
1. **Step 6 (`tour-step-6`) Fixed:** Original `Money_wise/index.html` omitted `#tour-step-6`, stranding users on the Investments tab mid-tour. React adds Step 6 (`Asset Portfolio & SIPs`) cleanly so all 9 steps work end-to-end.
2. **Admin RBAC & Float Formatting:** `/admin` enforces JWT + `require_admin` DB verification with dedicated Sign-In & `403` states (original `/admin.html` was unauthenticated), displays the `standard • admin` user count breakdown, and formats decimal currencies accurately (fixing original comma bugs like `₹7,76,8.9`).
3. **Settings `Clear All Data` Server Sync:** Signed-in users resetting data also push empty slices via `syncUserData`, whereas Guest Mode clears `localStorage` offline.

---

## 5. Open Questions
None for Phase 6c — proceeding to **Phase 7** (Kotlin Android app slimming) under the approved autonomous plan.
