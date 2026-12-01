# Phase 6b Report — Core Feature Tabs, Charts, Audit Reports & Modals

**Git Tag:** `phase-6b-done` (on `main`)  
**Scope Completed:** Local offline font bundling (`@fontsource/inter`, `@fontsource/outfit`), Chromium-measured icon parity pass, **Transactions Ledger**, **Subscriptions**, **Savings Goals**, **Investments**, **Spend Analytics (`chart.js`)**, **Monthly Audit** (60s `dl_token` PDF/PPTX downloads + browser print-to-PDF), **Uncategorized Spend Resolver**, and supporting CRUD/dialog modals.

---

## 1. Files Changed / Added

### Fonts & Icon Parity
- `frontend/package.json` & `frontend/package-lock.json` — Pinned `@fontsource/inter@5.3.0` and `@fontsource/outfit@5.3.0`.
- `frontend/src/styles/fonts.css` — Imports Latin subsets with `font-display: swap` only for weights actually used (`Inter`: `400, 500, 600, 700`; `Outfit`: `600, 700, 800`).
- `frontend/src/main.jsx` — Loads `./styles/fonts.css` before `./styles/style.css`.
- `frontend/src/styles/style.css` — Removed dormant `.selector svg` sizing overrides that never matched `<svg>` in original Lucide UMD; hid `#alerts-banner-container` under `@media print`.
- Updated Phase 6a icon components (`AlertsDeck.jsx`, `AuthScreen.jsx`, `DashboardTab.jsx`, `MobileHeader.jsx`, `MobileNavBar.jsx`, `OnboardingScreen.jsx`, `Sidebar.jsx`, `ToastContainer.jsx`) to match exact browser-measured SVG sizes & stroke widths.

### Math, Tests & Modals
- `frontend/src/lib/budgetMath.js` — Added `generateId`, `getCurrentMonthTransactions`, `computeMonthlySpentByCategory`, `getFoodDeliveryStats`, `getMoMHistory`, `allocationByType`/`principal5` in `computeInvestmentSummary`, compliance `rows`/`recommendation` in `computeMonthlyAudit`, and `evaluateThresholdNotification`.
- `frontend/src/lib/__tests__/budgetMathAndBridge.test.js` — Added Phase 6b unit tests (`Food Delivery` stats, MoM fallback, 50%/threshold de-duplication, absolute `dl_token` report URL builder).
- Modals & Dialogs (`frontend/src/components/`):
  - `ConfirmDialog.jsx`, `PromptDialog.jsx`, `AddIncomeModal.jsx`
  - `ExpenseModal.jsx`, `SubscriptionModal.jsx`, `GoalModal.jsx`, `UncategorizedModal.jsx`

### Phase 6b Feature Tabs (`frontend/src/components/`)
- `ExpensesTab.jsx` — Transaction ledger with type/bucket/subcategory filters, recurring/investment badges, edit/delete actions, and empty state.
- `SubscriptionsTab.jsx` — Stat cards, brand tiles, merged recurring (`Ledger Auto`) detection, `Forgotten?` (>30d) badges, `Mark Used Today`, edit/delete.
- `GoalsTab.jsx` — Goal progress cards, monthly allocation rate, ETA calculation, 100% split validation, and `Add Extra Saving` prompt flow.
- `InvestmentsTab.jsx` — `chart.js` directly rendered Doughnut chart, canonical `INVESTMENT_ASSET_TYPES` selector, 12% CAGR 5-year projection, holdings table, and `Sell` flow.
- `InsightsTab.jsx` — Food Delivery tracker, Top 3 Categories rank cards, and 3 `chart.js` canvases (`Actual vs Target Allocation`, horizontal `Category Spending Details`, stacked `Month-over-Month Comparison`).
- `ReportTab.jsx` — Audit compliance statement (`COMPLIANT` / `WARNING` / `NON-COMPLIANT`), score `/100`, `Print / Save PDF` (`window.print()`), and tokenized `Export PDF` / `Export PPTX` downloads.
- `App.jsx` — Wired all Phase 6b tabs, modals, persistence, `/api/user/data` sync, and threshold system notification checks (`triggerSystemNotification`).

### Documentation & Parity Evidence
- `docs/DECISIONS.md` — Initialized repository decision log.
- `docs/parity/phase6b/` — 14 synthetic side-by-side screenshots (`orig-*.png` vs `new-*.png`).
- `README.md` — Updated project tree and phase notes for Phase 6b.

---

## 2. How to Run & Verify
```bash
# Terminal 1 (Backend on :8000)
uvicorn backend.main:app --reload --port 8000

# Terminal 2 (Frontend dev server on :5173)
cd frontend
npm install
npm run dev
```
- **Vitest (`npm --prefix frontend test`):** `9 passed (9)` in `811ms` / `3.71s`.
- **Vite Production Build (`npm --prefix frontend run build`):** Built cleanly into `frontend/dist/` (`vite v5.4.21`):
  - `dist/index.html`: `0.46 kB` (`gzip: 0.31 kB`)
  - `dist/assets/index-*.css`: `44.73 kB` (`gzip: 8.54 kB`)
  - `dist/assets/index-*.js`: `471.07 kB` (`gzip: 148.72 kB`, includes `chart.js` & `lucide-react`)
  - Local Latin `@fontsource` assets: `outfit-latin-{600,700,800}` (`14.05–14.14 kB` woff2) + `inter-latin-{400,500,600,700}` (`23.66–24.45 kB` woff2).
- **Backend Tests (`pytest -q`):** `28 passed, 1 warning` (Starlette `httpx` deprecation warning).

---

## 3. Icon Audit & Offline Fonts Verification (Chrome CDP)
Measured against `http://localhost:3100/` (original) vs `http://localhost:5173/` (React) at `1440×900` via headless Chromium CDP:
- **Zero CDN Requests (`Network.requestWillBeSent`):** `EXTERNAL_REQUESTS: []` (0 requests outside `localhost:5173` / `:8000`).
- **Fonts Loaded (`document.fonts`):** All 7 imported subsets (`Inter` 400/500/600/700 and `Outfit` 600/700/800) reported `status: "loaded"`.
- **Icon Audit Results (Original vs. React):**
  - Sidebar navigation icons & logout/theme buttons: `24×24`, `strokeWidth: 2px`; clickable areas `231×48.38` and `111.5×36` (exact 1:1 match).
  - Quick Action icons: `24×24`, `strokeWidth: 2px`; clickable cards `247.25×122` (exact match).
  - Alert & Toast icons: `24×24`, `strokeWidth: 2px` (exact match).
  - Balance Eye icon (`#balance-toggle-eye`): `16×24`, `strokeWidth: 2px` (minor wrapper: wrapped in a `<span style={{ display: 'inline-flex' }}>` for React accessibility `role="button"` vs bare `<svg>` click target in original).
  - Dashboard `Add Money` `+`: `14×24`, `strokeWidth: 2px`, button `985×43.59` (exact match).
  - Daily Recommendation `Info` icon: `22.31×24`, `22.55×24`, `24×24` vs original `22.33×24`, `22.55×24`, `24×24` (flex behavior identical).
  - Remaining non-dashboard inline-width icons (`Plus` `16×24`, `Edit3`/`Trash2` `16×24` on sub/goal cards vs `24×24` in Ledger table, `Check` `12×24`, `Ghost`/`Repeat`/`TrendingUp` `10×24`, `Receipt` `10×10`) matched to original inline widths.

---

## 4. Visual Parity Screenshots & Observed Differences (`docs/parity/phase6b/`)
All 14 screenshots captured using synthetic data (`₹80,000` Freelancer profile, `injectMockData()` dataset on `:3100` vs synced DB user `phase6b_30562` on `:5173`):

| Tab | Original (`Money_wise`) | New React (`Phase 6b`) |
| :--- | :--- | :--- |
| Dashboard | `docs/parity/phase6b/orig-dashboard-dark.png` | `docs/parity/phase6b/new-dashboard-dark.png` |
| Transactions | `docs/parity/phase6b/orig-transactions-dark.png` | `docs/parity/phase6b/new-transactions-dark.png` |
| Subscriptions | `docs/parity/phase6b/orig-subscriptions-dark.png` | `docs/parity/phase6b/new-subscriptions-dark.png` |
| Savings Goals | `docs/parity/phase6b/orig-goals-dark.png` | `docs/parity/phase6b/new-goals-dark.png` |
| Investments | `docs/parity/phase6b/orig-investments-dark.png` | `docs/parity/phase6b/new-investments-dark.png` |
| Spend Analytics | `docs/parity/phase6b/orig-insights-dark.png` | `docs/parity/phase6b/new-insights-dark.png` |
| Monthly Audit | `docs/parity/phase6b/orig-report-dark.png` | `docs/parity/phase6b/new-report-dark.png` |

**Live Flows Tested End-to-End:**
- `GET /api/meta/constants` returned `8` asset types.
- `POST /api/ingest` (`Cafe Demo`, `₹420` HDFC notification) created an `Uncategorized` transaction, surfaced `"Uncategorized Spend: You have 1 transaction(s) requiring allocation"` in `AlertsDeck`, opened `UncategorizedModal` (`₹420`), and categorized it cleanly into `Wants / Other Wants`.
- `AddIncomeModal` (`₹5,000` credit) updated Monthly Income immediately from `₹80,000` to `₹85,000`.
- `POST /api/report/token` -> `/api/report/pdf?dl_token=...` returned HTTP `200` (`4285` bytes, `%PDF-` magic header) and `/api/report/pptx?dl_token=...` returned HTTP `200` (`31663` bytes, `PK` ZIP/PPTX magic bytes).

**Observed Differences / Deviations vs Original:**
1. **`Monthly Audit` `Print / Save PDF` button:** Added next to `Export PPTX` and `Export PDF` (`window.print()` using `@media print`) per Phase 6b brief, plus `#alerts-banner-container` is suppressed in `@media print`.
2. **Subscriptions Wants % & Merged Renewal Alerts:** `SubscriptionsTab` dynamically displays `177% of Wants budget` (original HTML left `"0% of Wants budget"` static), and `AlertsDeck` surfaces due-soon alerts for recurring `Ledger Auto` items (`Rent payment`) alongside manual subscriptions.
3. **Insights `ChefHat` Icon Color:** React CSS applies `.widget-food svg { color: var(--color-wants); }` (pink `#f43f5e`, matching the original CSS rule author's intent which used `.widget-food i` and missed `<svg>`).
4. **Canonical Asset Types:** `InvestmentsTab` / `ExpenseModal` use the 8 canonical `INVESTMENT_ASSET_TYPES` (`Fixed Deposits`, `PPF / EPF`, `Real Estate` included) validated by FastAPI Pydantic schemas.
5. **Phase 6c Scope Remaining:** `Settings` controls, AA Simulator / Statement Upload / Quick-Categorize modals, 9-step walkthrough tour, fully offline Guest Mode sample/zero-network assertions, and full `/admin` Console arrive in **Phase 6c**.

---

## 5. Open Questions
None for Phase 6b — proceeding to Phase 6c under the approved autonomous run plan.
