# MoneyWise — Complete Feature Inventory & Business Rules

This document records every user-facing feature, calculation formula, background workflow, and intentional bug fix preserved during the rewrite from Node/Express + Vanilla JS to **Python (FastAPI) + React + Slim Kotlin Capture Agent**.

---

## 1. Authentication, Sessions & Guest Mode

- **Sign In (`POST /api/auth/login`):** Authenticates username/password (upgraded from SHA-256 to `argon2`/`bcrypt` + signed JWT).
- **Create Account (`POST /api/auth/register`):** Creates account (`username`, `email`, `password` min length 8, confirm password check) and initializes empty user records.
- **Continue as Guest:** Local-only offline mode persisted in browser `localStorage` (`mw_user`, `mw_profile`, `mw_expenses`, `mw_subscriptions`, `mw_goals`, `mw_preferences`). Guest mode never calls `/api/user/data` and runs all 50/30/20, goal, subscription, investment, and analytics math locally via `frontend/src/lib/` (validated against shared JSON fixtures with Python).
- **Logout:** Confirms via dialog, invokes `window.AndroidBridge.onLogout()` if inside Android WebView, clears `localStorage` keys, and reloads.

---

## 2. Two-Step Onboarding

- **Step 1 — Profile & Allocation Splits:**
  - Profession selector: `Salaried`, `Freelancer`, `Business Owner`, `Student`, or `Others` (custom text input).
  - Monthly Take-Home Income (`min: 1000`, INR).
  - Auto-balancing `Needs / Wants / Savings` sliders (default `50 / 30 / 20`) + `Reset to 50/30/20` button.
  - `Auto-detect SMS receipts` consent toggle (`smsConsent`).
- **Step 2 — Bank Linking:**
  - *Account Aggregator Simulator:* 10-digit phone + 6-digit OTP verification → `bankingConnected = true`.
  - *Bank Statement File Upload Simulator:* PDF/CSV/XLS file picker → simulated parse toast → `bankingConnected = true`.
  - *Bypass Linking (Manual Entry):* `bankingConnected = false`.

---

## 3. Core Screens & Modals

### 3.1 Financial Dashboard (`Dashboard`)
- **Pull-to-Refresh:** Touch gesture on mobile triggers backend sync (`fetchDataFromBackend()`).
- **Active Alerts Banner Deck:**
  1. *Uncategorized Spend Alert:* Shown when any transaction has `bucket == 'Uncategorized'` or `category == 'Uncategorized'`. Clicking opens the **Uncategorized Spend Resolver Modal** to classify pending items into `Needs`, `Wants`, or `Savings`.
  2. *Budget Capacity Alerts (`Needs` and `Wants` only):* Thresholds at `30%`, `50%` (Notice/Warning), `70%`, `80%` (Warning), `90%`, `95%` (Critical), and `100%` (Critical if `dayOfMonth <= 15`, else Depleted).
  3. *Upcoming Subscription Renewals:* Lists subscriptions renewing within `<= 3` days.
- **Available Balance Hero Card:** Displays `remaining` balance with eye-icon privacy toggle (`••••••`, persisted in `preferences.hideBalance`) and **Add Money** modal (`type: 'credit'`, `bucket: 'Savings'`, `category: 'Other Income'`, `note: 'Manual Income Injection'`).
- **Summary Metric Cards:** Monthly Income (with `Base: ₹X` subtext), Total Saved (`% of income saved`), Total Spent (`% of income spent`).
- **Quick Actions Grid:** `Log Spend`, `Add Bill`, `Add Goal`, `Analytics`.
- **Allocation Progress Cards (`Needs`, `Wants`, `Savings`):**
  - Progress bar turns `warning` at `>= 80%` and `danger` at `>= 100%`.
  - `Needs` and `Wants` show daily recommended allowance: `round(bucketRemaining / remainingDaysInMonth)` where `remainingDays = daysInMonth - today.day + 1`.
- **Recent Transactions:** Latest 5 current-month non-credit transactions.

### 3.2 Transactions / Expenses Ledger (`Transactions`)
- Current-month transactions table sorted newest first.
- **Filters:**
  - Transaction Type: `All Txn Types`, `Expenses Only` (`type != 'credit'`), `Income Only` (`type == 'credit'`). When `Income Only` is selected, Bucket and Subcategory filters hide.
  - Bucket: `All Buckets`, `Needs`, `Wants`, `Savings` (note: `Savings` filter shows non-credit savings transactions).
  - Subcategory: Dynamically filtered by selected bucket; `Other Needs` / `Other Wants` / `Other Savings` match custom user-specified categories too.
- **Categories Mapping:**
  - **Needs:** `Rent`, `Groceries`, `EMI`, `Utilities`, `Transport`, `Medical`, `Other Needs`
  - **Wants:** `Food Delivery`, `OTT Subscriptions`, `Shopping`, `Dining Out`, `Entertainment`, `Other Wants`
  - **Savings:** `Emergency Fund`, `Mutual Funds`, `Stocks`, `Gold`, `PPF`, `Other Savings`
- **Add/Edit Transaction Modal:** Amount, Bucket, Subcategory, Custom Category input (when `Other *` is picked), Date, Note, Recurring Monthly toggle, and (when `Savings`) `Mark as Investment Asset Holding` + Asset Type dropdown.

### 3.3 Subscriptions (`Subscriptions`)
- **Merged List:** Combines explicit `subscriptions` records with current-month `expenses` where `is_recurring == true` OR `category == 'OTT Subscriptions'` OR `note` contains `"subscription"` (case-insensitive, stripping `"Subscription: "` and `"AutoSMS: "` prefixes, deduplicated case-insensitively by name).
- **KPIs:** Monthly Subscription Drain (`₹X/mo`), Forgotten Subscriptions (`> 30` days since `lastUsedDate`), Next Renewal Due (nearest `billingDate` 1–31).
- **Presets & Brand Badges:** `Netflix`, `Prime Video`, `Hotstar`, `Spotify`, `Zee5`, or custom service.
- **CRUD & Sync:** Creating/editing a manual subscription also creates/updates a matching recurring `Wants / OTT Subscriptions` expense (`note: "Subscription: <name>"`). **Mark Used Today** updates `lastUsedDate` (or `expense.date` for ledger-derived subscriptions).

### 3.4 Savings Goals (`Savings Goals`)
- Create/Edit/Delete goals (`name`, `target`, `linkedSplitPercent`). Total `linkedSplitPercent` across all goals cannot exceed `100%`.
- **Add Extra Saving:** Prompt modal creates a `Savings / Emergency Fund` expense with `note: "Goal Injection: <goal.name>"`.

### 3.5 Investments (`Investments`)
- Aggregates `expenses` where `bucket == 'Savings'` and `isInvestment == true`, grouped by `(assetType, note || assetType)`.
- **KPIs:** Total Investment Assets, Monthly SIP Investing Rate, and 5-Year Projected Net Worth (12% CAGR).
- **Visuals & CRUD:** Asset Allocation Doughnut Chart, inline **Log Investment Asset** form, Portfolio Holdings table with **Sell** action (removes underlying investment transactions for that holding).

### 3.6 Spend Analytics (`Spend Analytics`)
- **Food Delivery Aggregate Tracker:** Monthly order count, total spent, and average cost per meal for `category == 'Food Delivery'`.
- **Top 3 Spending Categories** rank cards.
- **3 Charts:** Actual vs Target Allocation (grouped bar), Category Spending Details (horizontal bar), Month-over-Month Comparison (3-month stacked bar).

### 3.7 Monthly Wealth Audit & Reports (`Monthly Audit`)
- In-app financial statement showing `COMPLIANT` (`>= 90`), `WARNING` (`70–89`), or `NON-COMPLIANT` (`< 70`) stamp, compliance score out of 100, bucket variance table, and strategic recommendations.
- **PDF Export (`GET /api/report/pdf`):** Dark-themed (`#05070f`) multi-page passbook PDF (`INR` currency labels for exact parity): Page 1 summary + allocation table + compliance advisory; Page 2+ chronological transaction passbook. *(Possible future enhancement: adding an Investment Asset Breakdown section using `INVESTMENT_ASSET_TYPES`.)*
- **PPTX Export (`GET /api/report/pptx`):** 16:9 3-slide presentation (`₹` currency symbols): Slide 1 title cover; Slide 2 allocation table & health summary; Slide 3 top categories, food delivery aggregate, and audit recommendations. *(Authenticated via `Authorization: Bearer <jwt>` or a 60-second single-purpose `?dl_token=...` issued by `POST /api/report/token`.)*

### 3.8 Settings, Theme, Notifications & Tour
- Modify Net Income + auto-balancing sliders.
- SMS Warning Alert Mobile Number + toggles for Mid-Month Overspend Alert, Subscription Reminders, Bank SMS Auto-read, Onboarding Walkthrough Tooltips (9-step tour across all tabs), and `Clear All Data`.
- Dark/Light theme toggle and Indian number formatting (`1,20,000`).

### 3.9 Admin Console (`/admin`)
- Protected by `require_admin` (checks DB `is_admin` on every request; returns `403 {"error": "Admin access required"}` for non-admins).
- **Deliberate Admin Analytics Change:** Because the original app had no `is_admin` concept, `GET /api/admin/analytics` preserves `totalUsers` across all rows in `users` (admins included) and exposes `adminCount` + `nonAdminCount`, while computing all averages, profession demographics, cumulative expenses/savings, and top 5 categories over **non-admin users only**.
- Admins are promoted/demoted via CLI (`python -m backend.cli promote-admin <username>` / `demote-admin <username>`) or startup sync of already-existing `ADMIN_USERNAMES` (never auto-promoted during `/api/auth/register` or `/api/auth/login`).

---

## 4. Exact Formulas & Business Logic

### 4.1 Auto-Balancing 50/30/20 Sliders
When slider $A \in \{\text{needs}, \text{wants}, \text{savings}\}$ changes to value $v \in [0, 100]$:
- $\text{remaining} = 100 - v$
- Let $B, C$ be the other two sliders and $S = B + C$:
  - If $S == 0$: $B = \text{round}(\text{remaining} / 2)$, $C = \text{remaining} - B$.
  - Else: $B = \text{round}(\text{remaining} \times B / S)$, $C = \text{remaining} - B$.
- Clamp $A, B, C \ge 0$; adjust rounding residual so $A + B + C = 100$ always holds.

### 4.2 Income, Outflows & Balance
- **Effective Monthly Income (unified across all views):**
  $$\text{effectiveIncome} = \text{baseIncome} + \sum_{\text{currentMonth},\ \text{type}=\text{credit}} \text{amount}$$
- **Bucket Spent (current month, `type != 'credit'`):**
  $$\text{spent}[b] = \sum_{\text{currentMonth},\ \text{type}\neq\text{credit},\ \text{bucket}=b} \text{amount}$$
- **Total Spent & Total Saved:** $\text{totalSpent} = \text{spent}[\text{Needs}] + \text{spent}[\text{Wants}]$, $\text{totalSaved} = \text{spent}[\text{Savings}]$.
- **Remaining Balance:** $\text{remaining} = \text{effectiveIncome} - (\text{totalSpent} + \text{totalSaved})$.

### 4.3 Savings Goals Accumulation & ETA
- $\text{activeMonths} = \max(1,\ (Y_{\text{today}} - Y_{\text{created}}) \times 12 + (M_{\text{today}} - M_{\text{created}}) + 1)$
- $\text{monthlyRate} = (\text{effectiveIncome} \times \frac{\text{savingsSplit}}{100}) \times \frac{\text{linkedSplitPercent}}{100}$
- $\text{accumulated} = \min(\text{target},\ \text{round}(\sum \text{Goal Injections} + \text{monthlyRate} \times \text{activeMonths}))$
- $\text{ETA months} = \lceil (\text{target} - \text{accumulated}) / \text{monthlyRate} \rceil$ (when $\text{target} > \text{accumulated}$ and $\text{monthlyRate} > 0$).

### 4.4 Investments 12% CAGR 5-Year Projection
- $r = 0.12 / 12 = 0.01$, $n = 60$ months:
  $$FV_5 = \text{round}\left(P(1+r)^{60} + PMT \cdot \frac{(1+r)^{60} - 1}{r} \cdot (1+r)\right)$$
  where $P$ is total investment holdings and $PMT$ is current-month investment sum.

### 4.5 Compliance Score (`Monthly Audit`)
- Start `score = 100`.
- If `spent.Needs > targetNeeds` (`targetNeeds > 0`): `score -= round(((spent.Needs - targetNeeds) / targetNeeds) * 30)`
- If `spent.Wants > targetWants` (`targetWants > 0`): `score -= round(((spent.Wants - targetWants) / targetWants) * 30)`
- If `spent.Savings < targetSavings` (`targetSavings > 0`): `score -= round(((targetSavings - spent.Savings) / targetSavings) * 20)`
- Clamp `score` to `[0, 100]`.

### 4.6 Budget Threshold Notifications
- Evaluates current-month non-credit debits in `Needs` / `Wants` against `round(effectiveIncome * splitPct / 100)`.
- Once-per-month per-bucket alerts at `30, 50, 70, 80, 90, 95%`; per-transaction alerts at `>= 100%` (deduped by last notified transaction ID).
- **Android Savings Warning (`SmsManager`):** When `/api/ingest` stores a debit and `(effectiveIncome) - (totalDebits) < savingsTarget` (and user has not yet been warned in `YYYY-MM` and `phone_number` is set), `/api/ingest` returns a `savings_warning` payload so Kotlin sends the SMS + system notification. *(Note: when the phone is offline, the queued raw capture cannot trigger the server-computed SMS warning until synced.)*

---

## 5. Android Companion Capture & Overlay Flow

- **Instant Local `QuickPeek.kt`:** Applies `autoSkipPatterns` (`interest`, `refund`, `reversal`, `cashback`) and non-transaction traps (`OTP`, `promo`, `declined`, `failed`) and extracts only `(amount, direction)` for instant `OverlayService` display (`"₹<amount> spent/received"`) even offline.
- **5-Second Auto-Dismiss:** If ignored for 5s, category defaults to `"Uncategorized"` so it surfaces in the web **Uncategorized Spend** resolver banner.
- **Authoritative Server Ingest (`POST /api/ingest`):** Kotlin sends `{ raw_text, source_type, sender_or_package, timestamp, capture_id, category? }`. FastAPI runs `bank_parsers.py` and enforces two-stage deduplication:
  1. `capture_id` lookup (including `capture_aliases` for 5s-absorbed retries and `UNIQUE(user_id, capture_id)` concurrency guard) — idempotent retries never create duplicates.
  2. Client-capture-timestamp **5-second window** `(user_id, amount, txn_type, abs(tsDiff) < 5000)` to merge simultaneous SMS + notification alerts. **Note:** Two genuinely separate transactions with the exact same amount and type within 5 seconds are merged into one row, preserving the original `TransactionRepository` behavior.
  3. Late categorization fills a row only while it is still `Uncategorized` and never overwrites a category the user already set.
- **Offline Savings Warning Limitation:** When the phone is offline, queued raw captures cannot trigger the server-computed `savings_warning` SMS alert until `SyncWorker` successfully reaches `/api/ingest`.

---

## 6. Source Quirks Fixed

| Quirk / Issue | Original Behavior | New Behavior in Target | Reason |
|---|---|---|---|
| **Password & Auth Security** | Plain unsalted SHA-256; `Bearer <username>` header; unauthenticated `/api/report/*` and `/api/admin/analytics` | `argon2`/`bcrypt` password hashing; signed JWT (`Authorization: Bearer <jwt>`); authenticated reports and admin-gated analytics | Eliminate impersonation and exposed user data |
| **Income + Monthly Credits Consistency** *(Approved & Implemented)* | Dashboard & threshold checks used `baseIncome + monthlyCredits`, while Charts, Monthly Audit, Investments, PDF, and PPTX used `baseIncome` only | Unified `effective_income(base_income, expenses)` helper (`baseIncome + monthlyCredits`) used by all callers | Prevent conflicting income, allocation %, and compliance figures across tabs/exports |
| **Investment Asset Type Mismatch** *(Approved & Implemented)* | Investment tab form had `Fixed Deposit`, `PPF / EPF`, `Real Estate`, while Expense modal & Doughnut chart expected `Fixed Deposits`, `PPF`, `Cryptocurrencies` (bucketing others into `Others`) | Canonical `INVESTMENT_ASSET_TYPES` list (`Mutual Funds`, `Stocks`, `Fixed Deposits`, `Gold`, `PPF / EPF`, `Real Estate`, `Cryptocurrencies`, `Others`) defined once in backend (`GET /api/meta/constants`), validated with 422 on unknown values, and shared across forms, charts, and reports | Ensure every logged asset appears under its true category |
| **Admin Analytics DB-Mode Bug** | `server.js` `/api/admin/analytics` read local `DB_FILE` directly in non-KV mode, ignoring GitHub DB mode | Single SQLAlchemy database queried cleanly by all endpoints | Ensure admin stats always match live database |
| **SQLite / Relational Storage & Investments Array** | `/api/user/data` stored entire user state as one JSON blob; investments were stored inside `expenses` (`isInvestment: true`) and aggregated only in client JS (`getInvestmentHoldings`) | Normalized SQLAlchemy relational tables (`users`, `user_profiles`, `user_preferences`, `budget_threshold_warnings`, `transactions`, `subscriptions`, `savings_goals`). Investments remain stored as `transactions` rows (`bucket='Savings'`, `is_investment=True`, `asset_type`) to prevent double-counting Savings outflows, and `GET /api/user/data` reassembles and returns both `expenses` and a separate `investments` array (`[{ name, type, amount, lastDate }]`). `POST /api/user/data` treats `transactions` as the single source of truth so round-tripping the full payload never duplicates investment rows. | Relational integrity, Postgres compatibility, no double-counting in Savings budgets, and clean API parity |

---

## 7. Intentionally Dropped Dead / Broken Code

| Item in Source | Status in Source | Action in Target |
|---|---|---|
| `startSMSTimer()` / `triggerMockSMS()` (`app.js:1949–1998`) | Polls every 90s and crashes trying to access removed `#phone-sms-toast` DOM element | Dropped (real Android capture + `/api/ingest` replaces simulated toast) |
| `BankParsersJS` & `onSimulatedAppNotificationPosted` (`app.js:2922–3200`) | Orphaned 3-bank JS parser & overlay simulator whose DOM elements were removed in commit `fb9499b` | Dropped (replaced by authoritative `backend/services/bank_parsers.py`) |
| `html2pdf.js` CDN script (`index.html:12`) | Loaded in `<head>` but unused (PDF moved server-side) | Dropped |
| `forgotPasswordAlert()` (`index.html:47`) | Called `onclick="forgotPasswordAlert()"` in Login form, undefined in `app.js` | Kept link displaying `"Password reset isn't available yet. Please contact support."` (Possible future feature: token-based email password reset flow) |

---

## 8. Multi-Account Tracking, Credit Cards & Transfers (`multi-account`)

- **Accounts Management (`AccountsTab.jsx`, `AccountModal.jsx`, `/api/accounts`):** Track multiple `savings`, `current`, `credit_card`, `wallet`, or `other` accounts with bank name, **last-4 masked digits only** (`masked_last4`), custom nickname, tracked balance (or `"Not tracked"`), `balance_as_of`, optional `credit_limit`, duplicate merge, deactivate, and per-account `include_in_budget` / `include_in_balance` toggles.
- **Auto-Detection & Balance Updates (`/api/ingest`):** Supports Axis Bank alongside SBI, HDFC, Canara, Union Bank, and SuperMoney; extracts masked last-4 digits and `Avl Bal` / `Avl Lmt`; auto-creates unseen `(bank, last4)` accounts with `needs_setup = true` to show a one-time Dashboard/Accounts configuration banner; and runs Stage-2 5-second deduplication per account.
- **Credit Card & Transfer Accounting (`kind = expense | income | transfer`):** Credit card purchases count once at swipe time (when `include_in_budget = true`), card refunds/reversals reduce spend (`signed_spend_effect`), credit card bill payments and paired own-account transfers classify as `Transfer` and are excluded from 50/30/20 budgets, analytics charts, subscriptions, threshold alerts, and PDF/PPTX audits, and any ledger row can be flipped `Transfer <-> Expense` cleanly via `PATCH /api/transactions/{ledger_id}/kind`.
- **Dashboard & Ledger Scope Filtering:** Switch Dashboard balance/buckets or filter the Ledger by individual account or `"All Budget Accounts"`. Available Balance sums active included deposit accounts when tracked, falling back seamlessly to monthly budget headroom when balances are not tracked.

