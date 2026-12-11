# Architecture & Implementation Decisions (`docs/DECISIONS.md`)

This log records every technical assumption or conservative choice made during the MoneyWise rewrite (`byox_team_03`), alongside the rationale and rejected alternative(s).

---

## Frontend Decisions (Phases 6a–6c)

### 1. Local Offline Typography (`@fontsource/inter` & `@fontsource/outfit`)
- **Decision:** Bundle `@fontsource/inter@5.3.0` (`latin-400`, `500`, `600`, `700`) and `@fontsource/outfit@5.3.0` (`latin-600`, `700`, `800`) locally via npm with `font-display: swap` and system fallback stack (`system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif`) in `frontend/src/styles/fonts.css`.
- **Reason:** Scan of original `Money_wise/style.css`, `index.html`, `admin.html`, and `app.js` showed `300` weight is never used anywhere in the app (`Inter` uses `400/500/600/700`, `Outfit` uses `600/700/800`), while `@import url('https://fonts.googleapis.com/...')` violated offline / zero-CDN constraints. Importing only used Latin weights preserves 100% offline rendering and exact original typography metrics without dead weight bloat.
- **Alternative Rejected:** Keeping external Google Fonts CDN (breaks offline Android WebView & fails zero-CDN rule), importing full multi-script / unused `100-900` italic bundles (unnecessary asset bloat), or relying solely on system sans-serif fallback (produced ~15–20px card height drift vs original).

### 2. Icon Sizing & Dormant `<i>` CSS Selectors (`lucide-react@0.468.0`)
- **Decision:** Remove dormant `.selector svg` size/stroke-width overrides added in Phase 6a from `frontend/src/styles/style.css` and match the **actual browser-measured** dimensions of the original app in Chromium (`24×24`, `stroke-width: 2px` everywhere except explicit inline widths `16px`/`14px`/`12px`/`10px`/`36px`). Retain color/cursor/flex-shrink SVG rules (`.user-type-btn svg`, `.widget-food svg`, `.toast svg`, `.balance-card-header svg`).
- **Reason:** In the original app, `lucide.createIcons()` replaces `<i data-lucide="...">` with `<svg>`. Consequently, original CSS rules targeting `.sidebar-link i`, `.btn-table i`, `.mobile-nav-item i`, `.user-type-btn i`, and `.empty-state i` did not match the rendered `<svg>` elements in Chromium, leaving every standard button/nav/action icon at Lucide's `24×24`, `2px` stroke default. Measuring in headless Chromium exposed that `18px`/`20px` guesses shrunk the React sidebar and header icons relative to the original.
- **Alternative Rejected:** Keeping `size={18}`/`size={20}` approximations in JSX (caused sidebar nav, footer theme toggle, logout button, and header icons to look smaller than the original).

### 3. Pathname Switch vs. `react-router-dom`
- **Decision:** Use a lightweight `window.location.pathname` state switch + `popstate` listener in `frontend/src/App.jsx`, normalizing `/admin.html` to `/admin` via `window.history.replaceState`.
- **Reason:** MoneyWise uses only two URL paths (`/` tabbed SPA and `/admin`). Avoiding `react-router-dom` preserves minimal dependencies while keeping URL refresh and back/forward behavior clean.
- **Alternative Rejected:** Adding `react-router-dom` (~20 kB+ extra dependency for two routes).

### 4. Merged Subscription Renewal Alerts & Dynamic Wants Budget Percentage (Phase 6b)
- **Decision:** Render the live computed `% of Wants budget` in `SubscriptionsTab` and evaluate `upcomingWithin3Days` renewal banners over merged subscriptions (both explicit `subscriptions` and `Ledger Auto` recurring items detected in `budgetMath.js`).
- **Reason:** Original `index.html` left `"0% of Wants budget"` static in the DOM while `computeSubscriptionsSummary` already computes the true ratio, and surfacing all upcoming recurring renewals prevents silent missed due-date warnings. Documented visually in Phase 6b parity review.
- **Alternative Rejected:** Hardcoding `0% of Wants budget` to mimic an accidental bug in `Money_wise/index.html:690`.

### 5. Monthly Audit Export (`dl_token` + Browser Print-to-PDF)
- **Decision:** Keep all three export paths cleanly accessible in `ReportTab.jsx`: authenticated `Export PDF` and `Export PPTX` mint a short-lived (60s) single-purpose `dl_token` via `POST /api/report/token` and open `${window.location.origin}/api/report/{pdf|pptx}?dl_token=...`; `Print / Save PDF` invokes `window.print()` under `@media print` (with `#alerts-banner-container` also hidden during print) so offline / Guest users always have a local PDF option.
- **Reason:** Preserves Android WebView `DownloadManager` compatibility via absolute tokenized URLs without putting the primary login JWT into URL query strings or requiring server access for offline Guest Mode printing.
- **Alternative Rejected:** Embedding long-lived login JWTs in URLs or calling `html2pdf.js` CDN.

## Phase 6c Decisions

### 6. Completing Step 6 (`tour-step-6`) of the 9-Step Walkthrough Tour
- **Decision:** Add Step 6 (`Asset Portfolio & SIPs`) on `InvestmentsTab.jsx` so the 9-step tour (`TOUR_STEPS_META`) advances monotonically `1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → complete`.
- **Reason:** Original `Money_wise/index.html` defined 9 indicator dots (`dot`) and tour steps 1–5 and 7–9, omitting `id="tour-step-6"` in HTML — causing `showTourStep(6)` in `app.js` to stall on the Investments tab with no visible card or `"Got It"` button.
- **Alternative Rejected:** Skipping Step 6 or hard-jumping Step 5 → Step 7 while displaying 9 progress dots.

### 7. Zero-Request Offline Guest Mode Guard
- **Decision:** Guard `fetchMetaConstants()` behind `if (!user?.loggedIn || user?.isGuest) return;` alongside `refreshFromBackend()`, `syncUserData()`, `syncSavingsThresholdToAndroid()`, and server report exports in `ReportTab.jsx`.
- **Reason:** Guarantees zero `/api/` HTTP requests during an offline Guest Mode session (confirmed via Chrome CDP network event log: `0` `/api/` requests across onboarding, settings updates, and reload), falling back to synced `DEFAULT_INVESTMENT_ASSET_TYPES` in `constants.js`.
- **Alternative Rejected:** Unconditionally polling `/api/meta/constants` on page load/reload during Guest sessions.

### 8. Admin Number Formatting & Legacy Simulation Modals
- **Decision:** Reuse the shared `formatNumber()` helper in `AdminPage.jsx` instead of the older integer-only `formatNumber()` copy in `Money_wise/admin.html`, and replace `modal-quick-categorize` / `startSMSTimer()` mock popups with the live backend ingestion + `UncategorizedModal` pipeline (while keeping `AccountAggregatorModal` & `StatementUploadModal` for onboarding).
- **Reason:** Original `admin.html`'s simplified `formatNumber()` inserted misplaced commas around decimal floats (e.g., `7,76,8.9`); the unified helper formats both integers and decimals cleanly in Indian notation. Simulated JS SMS popups were superseded by Android's capture + `POST /api/ingest` pipeline (Phase 4 & Phase 7).
- **Alternative Rejected:** Replicating broken float comma placement on `/admin` or maintaining duplicate fake JS bank SMS timers alongside the real `/api/ingest` backend.

---

## Backend Decisions (Phases 1–5 Summary)
- **Unified Income (`effective_income`):** `baseIncome + monthlyCredits` applied uniformly across Dashboard, thresholds, charts, Goals, Investments (`12%` CAGR projections), PDF/PPTX, and vitest/pytest fixtures.
- **Canonical Asset Types:** `INVESTMENT_ASSET_TYPES` served from `GET /api/meta/constants` and validated on write (`"Fixed Deposits"`, `"PPF / EPF"`, `"Real Estate"`, etc.) replacing mixed singular/plural variants in original HTML.
- **Two-Stage Dedupe (`/api/ingest`):** Exact `UNIQUE(user_id, capture_id)` idempotency + `capture_aliases` table wrapping a 5-second capture-timestamp dedupe window.
- **Admin RBAC (`require_admin`):** DB-backed `is_admin` checked on every request; `totalUsers` includes admins while aggregates (`avgIncome`, `totalExpenses`, `totalSavings`, `professionSplit`, `topCategories`) cover non-admin accounts only.

---

## Phase 7 Decisions (Kotlin Android Slimming)

### 9. `SharedPreferences` Capture Queue (`MoneyWiseQueuePrefs`) vs. Room + `kotlin-kapt`
- **Decision:** Remove Room (`AppDatabase`, `TransactionDao`, `TransactionEntity`), `kotlin-kapt`, and `TransactionRepository`, replacing offline capture buffering with a compact synchronized JSON queue (`pending_captures` + 25-entry bounded `recent_capture_payloads`) in `ApiClient.kt` backed by `SharedPreferences`.
- **Reason:** Because the backend now owns full parsing, normalization, and persistent transaction storage, Android only needs a lightweight offline buffer for un-uploaded raw SMS/notification captures and brief late-categorization lookups from the 5-second overlay. Eliminating Room + `kapt` removes schema/migration overhead and significantly shrinks build dependencies.
- **Alternative Rejected:** Keeping Room + SQLite on Android just to buffer transient capture payloads.

### 10. Minimal `QuickPeek.kt` + 5-Second Client Overlay Suppression
- **Decision:** Keep all bank-specific parsers and SQLite/Room rules exclusively on FastAPI (`backend/services/bank_parsers.py`), while retaining only a single small file `QuickPeek.kt` (`autoSkipPatterns`, `nonTransactionPatterns`, `trailingBalanceClauseRegex`, debit/credit direction + amount extraction) so the overlay pops up instantly (`"₹<amount> spent"`) offline and dismisses after 5s (`OverlayService.kt`), paired with a 5-second `shouldLaunchOverlayForCapture` window in `ApiClient.kt`.
- **Reason:** Preserves the exact instant offline overlay UX required by the brief while preventing dual SMS + banking app notifications for the same debit from spawning double overlays; the backend still remains the source of truth for canonical parsing, `capture_id` idempotency, and 5-second capture-timestamp deduplication (`capture_aliases`).
- **Alternative Rejected:** Waiting on `/api/ingest` network round-trips before showing the overlay (breaks instant & offline behavior) or porting all 5 bank parsers into Kotlin.

### 11. Debug-Only Cleartext HTTP Manifest & Configurable `BuildConfig` URLs
- **Decision:** Parameterize `BuildConfig.DASHBOARD_URL` (default `"http://10.0.2.2:5173/"`) and optional `BuildConfig.API_BASE_URL` (default `""`) via `-PMONEYWISE_DASHBOARD_URL` / `-PMONEYWISE_API_BASE_URL` or matching environment variables in `android/app/build.gradle`. Place `android:usesCleartextTraffic="true"` exclusively in `android/app/src/debug/AndroidManifest.xml`, omitting it from `src/main/AndroidManifest.xml`.
- **Reason:** Allows local HTTP testing against an emulator (`10.0.2.2`) or LAN dev server (`http://<LAN_IP>:5173/`) in `debug` builds without shipping hardcoded deployment URLs or allowing insecure HTTP cleartext in `release` APKs.
- **Alternative Rejected:** Hardcoding a production tunnel/PaaS URL in `MainActivity.kt` or enabling global `usesCleartextTraffic="true"` in `src/main/AndroidManifest.xml`.

---

## Phase 8 Decisions (Verification, Docker, Vercel + Neon & Releases)

### 12. Encrypted JWT Storage (`EncryptedSharedPreferences`) & HTTPS-Only Published `app-debug.apk`
- **Decision:** Move `jwt_token` in Android `ApiClient.kt` from plain `SharedPreferences` (`MoneyWisePrefs`) to `EncryptedSharedPreferences` (`MoneyWiseSecureAuthPrefs`, AES256-SIV/AES256-GCM via Android Keystore) with `allowBackup="false"`; retain `${allowCleartextTraffic}` in `src/debug/AndroidManifest.xml` so any `https://` `MONEYWISE_DASHBOARD_URL` (such as GitHub Actions release builds) forces `android:usesCleartextTraffic="false"` in the built APK manifest.
- **Reason:** Satisfies the brief requirement to publish a pre-configured `app-debug.apk` on GitHub Releases while ensuring released builds remain strictly HTTPS-only and protect session JWTs at rest.
- **Alternative Rejected:** Leaving `usesCleartextTraffic="true"` active in CI `app-debug.apk` or publishing an unsigned `app-release-unsigned.apk` that fails direct sideloading on phones.

### 13. Same-Origin Static SPA Serving + Vercel CDN Rewrites
- **Decision:** Register all `/api/*` routes, `/health`, and an explicit `/api/*` JSON `404` catch-all in `backend/main.py` before serving `frontend/dist` static assets and falling back to `index.html` for `/admin`; on Vercel (`vercel.json`), serve `frontend/dist` from CDN, route `/api/(.*)` and `/health` to `api/index.py`, and rewrite `/((?!assets/|api/|health).*)` to `/index.html`.
- **Reason:** Guarantees one-origin deployment for both Docker (`uvicorn`) and Vercel without `/api/*` ever returning `index.html` and without `/admin` returning `404` on page refresh.
- **Alternative Rejected:** Running a separate Nginx container or maintaining two separate origins requiring permissive cross-origin CORS.

### 14. Neon Pooled vs. Direct URLs & Alembic Schema Migrations
- **Decision:** Adopt Neon Postgres via Vercel Marketplace with two separated URLs (`DATABASE_URL` / `POSTGRES_URL` pooled via PgBouncer for runtime `NullPool` + `prepare_threshold=None`; `DATABASE_URL_UNPOOLED` / `POSTGRES_URL_NON_POOLING` direct for `alembic upgrade head` & `python -m backend.cli`). Replace cold-start `create_all()` in production with versioned Alembic migrations (`0001_initial.py`), keeping `create_all()` exclusively for local SQLite quick-start and `pytest`.
- **Reason:** Avoids cold-start DDL races and PgBouncer prepared-statement errors in serverless Python while running `alembic upgrade head` automatically inside `docker/entrypoint.sh` for single-command Docker deployments.
- **Alternative Rejected:** Running `create_all()` on Vercel cold starts, triggering `alembic upgrade head` inside Vercel builds without guaranteed DB build credentials, or using Supabase (7-day inactivity pause requiring manual dashboard resume).

### 15. Strict GitHub Actions Workflow Trigger Scope (`build-apk.yml`)
- **Decision:** Use explicit `push.paths` (`android/**`, `shared/fixtures/bank_parser_fixtures.json`, `.github/workflows/build-apk.yml`) + `workflow_dispatch` in `.github/workflows/build-apk.yml` (since GitHub Actions syntax forbids combining `paths` and `paths-ignore` under the same `push:` trigger), paired with fail-fast `MONEYWISE_URL` validation.
- **Reason:** Matches the exact operational goal — pushes touching only `docs/**`, `README.md`, `backend/**`, or `frontend/**` skip APK releases cleanly, while Android/fixture changes or manual dispatches publish a clean HTTPS APK release once `MONEYWISE_URL` is configured.
- **Alternative Rejected:** Overly broad `paths-ignore` rules that risk triggering release APKs on unrelated root config/CI edits.

### 16. Frontend-Only AI Assistant UI Prototype & Bottom Navigation Swap (`chatbot-ui-prototype`)
- **Decision:** Build the AI Assistant tab as a pure React/CSS UI prototype isolated behind a single client boundary (`sendChatMessage(message, history)` in `frontend/src/lib/chatClient.js`), replacing `Settings` in the mobile bottom navigation bar (`MobileNavBar.jsx`) with `AI Assistant` (`MW` circular badge icon) while keeping `Settings` (`#nav-settings`) in the three-bar hamburger drawer and desktop `Sidebar.jsx`.
- **Reason:** Allows live UI demonstration without backend endpoints, AI keys, database changes, or network requests, keeps mobile bottom navigation at four uncluttered slots, preserves `Settings` accessibility (drawer link, header initials shortcut, and Step 9 walkthrough tour targeting `#tab-settings`), and lets the future FastAPI `POST /api/chat` backend swap into `chatClient.js` without UI component changes.
- **Alternative Rejected:** Adding a 5th overcrowded tab to the mobile bottom bar, or adding temporary mock `/api/chat` backend routes before backend AI architecture is finalized.

### 17. Regular `--no-ff` Merge to `main` & Non-Destructive Rollback Plan (`be6095124180e70f3eaccb4859d32d2d03b4850f`)
- **Decision:** Merged `chatbot-ui-prototype` into `main` using `git merge --no-ff chatbot-ui-prototype` (merge commit `be6095124180e70f3eaccb4859d32d2d03b4850f`) with pre-merge safety tag `pre-chatbot-ui-merge` anchored at `8edd4e335b53197417ad57bb6af5e747e763ef04`.
- **Reason:** Preserves linear rollback semantics on `main` without rewriting history or requiring force-push, and deploys cleanly to `https://byox-team-03.vercel.app/` (and the thin Android WebView APK pointing to it) with zero backend or Android changes.
- **Git Rollback Commands (documented, do not force-push):**
  ```bash
  git checkout main
  git pull origin main
  git revert -m 1 be6095124180e70f3eaccb4859d32d2d03b4850f
  git push origin main
  ```
- **Vercel Instant Rollback Option:** Open **Vercel Dashboard → `byox-team-03` → Deployments**, select the previous `8edd4e3` production deployment, and click **Promote to Production** to restore the previous bundle immediately while preparing any Git revert commit.
## Admin-only chatbot demo

- The server checks the account's current admin status for each chat request. The signed-in user payload exposes the same policy through `capabilities.chat`. Guests and signed-in non-admins retain their existing experiences.
- Consent is stored in browser storage per device and origin. Revisit device-only consent before opening chat beyond admins. The provider for this branch is the keyless FakeProvider. Conversation history stays in React state and usage records contain metadata only.
- Quotas are 30 requests per admin and 100 across all admins per IST day, plus 5 requests per admin in a rolling minute. Reservations count before provider work so overlapping requests cannot exceed the configured limits.
- Food combines Groceries, Food Delivery, and Dining Out. Ledger rows have no reliable merchant identity, so shop-name search remains open under TC-03. Chat goal estimates count explicit Savings → Emergency Fund debits whose note equals `Goal Injection: <goal name>`. The rate uses the current IST month and up to two earlier calendar months since goal creation, including months with zero contributions. Goal names are the only link on existing rows, so identically named goals need clarification.
- The admin starter asks about the Wants budget. The dashboard's Available Balance is computed in browser-local JavaScript and can differ at a month boundary from a server calculation using IST. The preview starter is retained.
- Existing ingest dates are derived in UTC. Captures from midnight through 05:29 IST may fall into the preceding ledger date. A separate change could derive the reporting date in IST from trusted capture timestamps and define how to handle older entries without a timestamp.
- Existing browser saves can delete and recreate transactions from stale browser state. A separate change could use row-level create/update/delete operations keyed by stable transaction IDs, leaving capture metadata and new server rows intact, with a concurrency test covering a capture arriving during a browser edit.
- Draft app-help entries require review before activation. Pricing and plan-limit tests TC-05 and TC-22 are deferred. Audit and investment tools are outside the demo.
# Ledger saves and stable transaction identity

- Stage 1 uses `0002_ledger_save` after `0001_initial`. The owner asked us to assume that `0002_chat_usage` has never been applied to a shared database. The owner will confirm before re-parenting that chatbot migration and naming it `0003_chat_usage`. The owner approves the final chain before merge.
- Keep the legacy transaction `id` in API responses for compatibility. The signed-in ledger uses the new server-issued `ledgerId` and `rowVersion`. Backfill one ID per existing row, including legacy rows that share an external ID. The migration preserves existing rows and capture aliases. A downgrade removes the new IDs, versions, and create keys.
- Signed-in saves use explicit create, edit, and delete operations. Retrying an identical create while the row exists uses the original result. Reusing its key with different values returns a conflict. Edits and deletes are scoped to the signed-in user and checked against the expected version at write time. Reset submits deletes for the rows the browser has seen. A capture that arrives after that snapshot remains in the ledger.
- Cached clients that send the old full `expenses` snapshot receive a 409 asking them to refresh. This rejects the whole save. The current UI reloads confirmed rows after a conflict. A cached page may display its attempted change until refreshed. Guest Mode continues to save its state locally.
- Browser edits update only editable fields and preserve capture metadata. The existing capture date logic is unchanged. Captures between 00:00 and 05:29 IST can still use the previous ledger date.
- Before applying the migration to production, verify a restorable backup or restore point and coordinate the upgrade and application rollout. Run Alembic with `DATABASE_URL_UNPOOLED` set to the intended direct database URL. Confirm `alembic current` shows `0001_initial`, run `alembic upgrade 0002_ledger_save`, then verify `alembic current` shows the new revision. Never downgrade the schema while the new application is still serving writes.

## Categorization (Workstream B)

### 18. Rule-Based Categorizer as Pure Functions (`backend/services/categorizer/`)
- **Decision:** Start the categorization funnel with a fixed keyword list for well-known merchants (`rules.py`), matched on whole words against a cleaned merchant key (`merchant.py`), longest keyword first. The functions take text and return a suggestion; they do not read the database and are not yet called by any route.
- **Reason:** Needs no AI provider, no schema change and no shared-file edit, so it cannot collide with the chatbot workstream, and it is fully covered by synthetic fixtures (`shared/fixtures/categorizer_fixtures.json`).
- **Assumptions:** Only debits are categorized. A bucket the user already chose is never overridden; a rule pointing at another bucket gives no suggestion. Brand names score `0.9`, generic words such as `pharmacy` or `rent` score `0.6`. Unknown payees (people, small shops) get no guess. The starter merchant list is a draft awaiting team review.
- **Alternative Rejected:** Substring matching (would turn "Cola" into Ola / Transport), or storing rules in the database before the statuses and migration order are agreed.

### 19. Reference Extraction, Statement Matching and Redaction as Pure Functions
- **Decision:** Add three stand-alone pieces that no route calls yet: `backend/services/statements/reference.py` (reference-number extraction), `backend/services/statements/matcher.py` (one-to-one statement-to-ledger matching) and `backend/services/categorizer/redact.py` (redaction before any external AI call).
- **Reason:** They need no schema change, no upload endpoint and no shared-file edit, so they can be built and tested with synthetic data while the migration order is still being settled.
- **Assumptions (reference):** Only labelled numbers count (`Ref`, `Refno`, `UPI Ref No`, `RRN`, `UTR`, `Txn ID`, `IMPS`, `NEFT`, or the `UPI/<digits>/` statement form) and they need at least 6 digits. A bare long number is ignored because it may be a phone or account number. References are compared without separators or leading zeros.
- **Assumptions (matcher):** Amounts are compared in paise. A shared reference and direction is a match even when the amount or date disagree; the statement is then treated as the correction. Otherwise the amount and direction must be equal, the dates at most 2 days apart (configurable), and rows whose references conflict never match. Closer dates win, then text similarity. Any date difference, even one day, is reported under "different" so the caller decides what counts as a correction. Equal numbers of identical look-alikes are paired; when one side has an unpaired look-alike the whole group is returned as "ambiguous" and nothing is guessed. Category corrections are out of scope because statements carry no categories.
- **Assumptions (redaction):** Labels are kept and only the values are replaced (`[REF]`, `[BALANCE]`, `[ACCOUNT]`, `[PHONE]`, `[NUMBER]`), so the bank parser still reads the same amount, direction and merchant from redacted text (tested against every parser fixture). The payment amount and payee text are kept. Known limit: a private person's name as payee, or a UPI ID that is not a phone number, is kept; this needs a decision in the privacy review.
- **Alternative Rejected:** Matching on amount and date alone when references disagree, or auto-pairing ambiguous look-alikes by list order.

### 20. CSV Statement Parser and Run-Together Merchant Names
- **Decision:** Add `backend/services/statements/parser.py`, a CSV-only statement parser built on Python's standard `csv` module with no new dependency, and extend `backend/services/categorizer/` to recognise merchant names that banks send run together. Neither is called by any route yet.
- **Reason:** CSV parsing needs no new package and no upload endpoint, so it can be finished and tested on invented layouts (`shared/fixtures/statements/`) before real anonymized samples and the Excel decision arrive.
- **Assumptions (parser):** The header row is found by column names, not by bank, and needs a date, a description and either one amount column or a debit and a credit column. The transaction date is preferred over the value date. Dates are read day-first (`DD/MM/YYYY`, `DD-Mon-YY` and similar). With a single amount column the direction comes from a Dr/Cr column, then a `Dr`/`Cr` suffix on the amount, then the sign (minus or brackets mean money out; an unsigned amount with no other hint is read as money in). Lines before the header, lines with no digits in the date cell, and lines with only one filled cell are skipped as titles, totals or footers and listed in `skipped_lines`. A dated line that cannot be read is listed in `errors` and never stops the parse. An unreadable balance is left empty rather than reported. The reference comes from the reference column when present, otherwise from the description via `extract_reference`.
- **Assumptions (merchant names):** `Pvt`, `Private`, `Ltd`, `Limited`, `LLP`, `Inc`, `www` and `com` are dropped from merchant keys. A name that starts with a brand keyword of at least 5 letters matches at confidence `0.75` (for example `BLINKITCOMMERCE`). Generic words such as `hospital` and brands shorter than 5 letters never match this way; short brands that need it get an explicit keyword (`uberindia`, `olacabs`).
- **Alternative Rejected:** A separate parser per bank, adding `openpyxl` for Excel now, or matching any substring of a merchant name.

### 21. Owner Answers for Phase 1 and the Matcher's Date Rule
- **Decision (owner answers, 2026-12-07):** (1) When the user tapped a bucket on the popup, the rules may choose a category inside that bucket and never change the bucket. (2) The UTC capture-date limitation is left alone in this phase. (3) Suggested rows count in dashboards and reports, because the payment is real and only the category is a guess. (4) The onboarding statement picker shows an honest "coming soon" message instead of a fake success. (5) In statement matching, the same amount and direction with dates 1 to 2 days apart is Verified and both dates are kept; only a different amount, or a date the user confirms is wrong, is Corrected.
- **Matcher change for (5):** `Match.differences` lists `date` only when the dates are further apart than the window, which can only happen on a reference-number match. `Match.date_gap_days` reports the gap, and both dates stay available on the statement row and the ledger entry.
- **Link to transactions:** Workstream B data will reference a transaction by `ledger_id` (unique per user and permanent since `0002_ledger_save`), not by `external_id`, which some legacy rows share.
- **Process:** category changes from the UI go through the existing versioned ledger save; B does not write around `row_version`. B's first migration waits for the chatbot migrations and follows them in the chain.
- **Alternative Rejected:** Treating every one-day posting delay as a correction, which would flag most captured payments.

### 22. Read-Only Category Suggestions Route (`GET /api/categorization/suggestions`)
- **Decision:** Add `backend/routers/categorization.py` with one read-only route that works out rule-based suggestions on every call and saves nothing. Suggestions are keyed by `ledgerId`. The router is registered with two added lines in `backend/main.py`.
- **Reason:** It lets the ledger show "Suggested" categories before Workstream B has its own table, with no migration and no write path outside the existing versioned ledger save.
- **Assumptions:** Only debits that are not investment holdings are considered. A row is eligible when it is Uncategorized, or sits in exactly `Other Needs`, `Other Wants` or `Other Savings`; a custom category the user typed is left alone. When the row already has a Needs / Wants / Savings bucket, the suggestion stays inside that bucket and a rule pointing elsewhere gives no suggestion. The merchant text is the row's `note`, where the parsed payee is stored, so a user who edits the note changes the suggestion. Because nothing is stored, a suggestion the user ignores keeps appearing until the row has a real category.
- **Alternative Rejected:** Writing the suggested category straight onto the transaction during this phase, which would bypass the user's confirmation and the row-version check.

### 23. "Suggested" Badge with Confirm and Change in the Ledger
- **Decision:** The Transactions table shows "Suggested: <category>" under the category of a row that has a suggestion, with a Confirm button and a Change button. Confirm applies the suggested bucket and category through the existing `commitFinanceData` ledger save (one small handler added to `App.jsx`). Change opens the existing edit window. The fetch and helper functions live in a new `frontend/src/lib/categorizationApi.js`, not in `api.js`.
- **Reason:** The user stays in control: nothing is categorized until they tap, and the change goes through the same row-version check as any other edit.
- **Assumptions:** Only signed-in users get suggestions; Guest Mode makes no request. Suggestions are optional, so any failure (offline, server error) silently shows no badges and never blocks the ledger. The browser re-checks each row before showing a badge, so a suggestion fetched before an edit is not shown on a row that has since been categorized, and a bucket the user chose is never overridden. Suggestions are fetched again only when the set of rows needing a category changes. Hovering the badge shows the reason. A stale row version on Confirm gives the existing "please refresh" message.
- **Alternative Rejected:** Applying suggestions automatically, or calling the save API directly from the new file, which would bypass confirmation or the row-version system.

### 24. Honest "Coming Soon" Statement Window
- **Decision:** `StatementUploadModal.jsx` no longer has a file picker or a pretend "12 entries logged" success. It shows "Statement import is coming soon. Nothing has been imported." and a Close button.
- **Reason:** The old window read no file, yet reported a successful import and finished onboarding as if the bank were linked. That misleads the user about their data.
- **Assumptions:** The component keeps its name and still accepts the same props, so `OnboardingScreen.jsx` needs no change; `onParsed` is simply never called, so closing the window leaves the user on the same onboarding step with the bank not linked. The onboarding card that opens the window keeps its current wording for now.
- **Alternative Rejected:** Hiding the card entirely, which needs an edit to the onboarding screen and removes the hint that the feature is planned.

### 25. Automatic Categorization When a Capture Is Stored
- **Decision:** `POST /api/ingest` runs the merchant rules on a new debit and saves the bucket and category when the rule's confidence is at least 0.85 (`AUTO_APPLY_MIN_CONFIDENCE` in `backend/services/categorizer/auto.py`). Below that, or with no rule, the payment is saved as Uncategorized exactly as before. No table, column or migration was added.
- **Reason:** The owner wants a recognized payment to appear already categorized in Transactions without pressing Confirm, while every payment is still saved.
- **Assumptions:** Only exact known brands (0.9) are applied; run-together names (0.75) and generic words (0.6) remain suggestions. A bucket tapped in the popup is never changed: with the first upload the rule may only pick the category inside it. A tap that arrives after upload replaces an automatic bucket only while `row_version` is still 1, meaning nobody has tapped or edited the row since capture; `row_version` is only read. A late tap that agrees with the automatic bucket keeps the specific category. Because nothing is stored about how a row was categorized, a row first saved with a tap and never changed can also take one later, different tap. A payment auto-filed under Savings (for example a broker) is not marked as an investment holding. An automatically categorized capture answers with `action: "auto_filed"`. Credits are unchanged.
- **Safety:** The categorizer call is wrapped so any error means "no automatic category"; the capture is saved as before. Only the error's type name is logged, never the message, payee or amount.
- **Alternative Rejected:** Applying every rule match regardless of confidence, which would silently file weak guesses; and storing the prediction in a new table now, which needs migration `0005` and waits for `chatbot-backend`.

### 26. "Auto" Tag Worked Out on the Server, Nothing Stored
- **Decision:** The suggestions route also returns `autoCategorized`, the rows whose category the app chose. The ledger shows a small "Auto" tag on them. A row qualifies when it is a captured debit, its `row_version` is still 1, and re-running the confident rules on the payee parsed from the stored bank message gives exactly its current bucket and category.
- **Reason:** The user should see which categories were the app's choice, without a new table or column before migration `0005` is allowed.
- **Assumptions:** `row_version` is 1 only until the first saved change, so any user change ends "Auto" for good: changing the category, confirming a suggestion, a later popup tap that changes the bucket, and also editing only the note or amount. Setting the category back by hand does not bring the tag back. The payee is read from the stored bank message, re-parsed with the stored bank label; the message itself is never returned to the browser. The browser also compares the row's current bucket and category, so the tag disappears at once after an edit. Guests get no tag. Any error in this check is caught, logged by type only, and simply means no tag.
- **Alternative Rejected:** Tagging every row whose category equals the rule's choice regardless of `row_version`; a local run showed this wrongly tagged a suggestion the user had confirmed by hand.

### 27. End-to-End Proof of the Auto-Categorization Flow
- **Decision:** The complete flow is covered by one backend test file and one frontend test file, plus a hand check in a locally running copy on a throwaway SQLite database kept outside the repository. No product code was changed for this.
- **Reason:** The owner asked for proof that a captured payment is categorized, saved, editable, and that the edit persists with the same `ledger_id`.
- **Assumptions:** In the automated test, "refresh" and "reopening the app" are a new load of the user's data, and "signing out and back in" is a new sign-in with a new token, because the server keeps no browser state. The frontend test uses the existing `ledgerSync.js` functions unchanged to show a category change is sent as an edit of the same row. All payees and messages are invented.
- **Alternative Rejected:** A browser-automation test suite, which needs a new package.

### 28. "Remember for Future Payments" (Per-User Merchant Memory)
- **Decision:** A new table `merchant_preferences` stores, per user, the bucket and category to use for a merchant. A "Remember for future payments" checkbox, ticked by default, appears when the user confirms a suggestion or edits a captured payment whose merchant can be identified. For a new payment the order is: a bucket tapped for that payment, then the remembered category, then the rules.
- **Reason:** The owner wants one confirmed or hand-picked category to teach the app, even when the rule match was weak or there was no match at all.
- **Assumptions:** The merchant identity is the cleaned-up payee read from the stored bank message (not the editable note): lowercase, accents and company words removed, compared for exact equality. A name made only of generic words such as "Mart" or "Medical Store", a bare number, or a name shorter than 3 characters has no identity and is never remembered; such a payment can still be categorized normally. The browser saves the category through the existing versioned ledger save first and only then asks the server to remember it; the server re-checks that the bucket and category are really saved on that row and reads the merchant itself, so the browser never sends a merchant name. Unticking the box makes no request. Remembering the same merchant again updates the one row. Nothing ever rewrites an existing payment: for older rows of the same merchant the remembered category is only offered as a suggestion (`source: "history"`). Payments typed in by hand, credits and investment rows cannot teach a preference. A remembered row counts as "Auto" under the same rule as section 26. Each lookup is filtered by user ID.
- **Safety:** The lookup during capture runs in a savepoint and every use of the table is wrapped, so a database that has not had the migration yet still captures and categorizes payments as before; only remembering is unavailable. Errors are logged by type only.
- **Migration:** `0005_merchant_preferences`, approved by the owner before `chatbot-backend` merged. It is attached after `0002_ledger_save` for now and must be re-pointed to `0004_chat_keyword_search` before it is run on any real database, so the chain keeps one head.
- **Alternative Rejected:** Matching by a keyword inside the name, which would let "mart" match unrelated shops; storing the preference in the browser, which would not survive reinstalling or reach the phone's captures; and writing the remembered category onto old payments, which the owner asked not to do.

## Working chatbot, stages 2a and 2b

- The owner confirmed `0002_chat_usage` was never applied to a shared database. The approved chain is `0001_initial` → `0002_ledger_save` → `0003_chat_usage`. The renamed migration includes account consent and usage accounting.
- `CHAT_PUBLIC_ENABLED=false` keeps eligible chat to admins. When enabled, signed-in users can opt in. The server checks the current access policy and consent receipt on each chat request. The browser stores the receipt per account and device. Withdrawal invalidates it across devices and stops new requests. A request already admitted or sent cannot be recalled.
- Gemini Developer API uses `gemini-3.5-flash-lite` for chat and `gemini-embedding-2` with 1,536 dimensions. A server-side key and `GEMINI_PAID_SERVICE_CONFIRMED=true` are required for hosted adapters. The setting is the owner's attestation of active Cloud Billing on the key's project. The app cannot verify billing. The public setting stays off until the owner clears launch prerequisites, including privacy and age eligibility.
- This checkpoint uses at most one Gemini call per chat request. The app renders financial values from its existing read-only tools. Only the system instructions, tool descriptions, and bounded redacted conversation text can be sent at this stage. The embedding adapter is independently switchable and has no call site in the app yet.
- Default quotas are 30 chat requests per user per IST day, 5 per rolling minute, and a placeholder 10/day overall. Set the overall limit using the owner's AI Studio quotas and account for calls per chat request once the final loop is wired. Atomic reservations cover the configured costs. The defaults are USD 0.50/day for chat, USD 0.05/day for embeddings, and USD 15/month combined. If reliable usage is unavailable, retain the reservation. The costs are estimates at the configured model rates.
- Retrieval, workers, derived-data deletion on consent revocation, and pooled PostgreSQL retrieval tests are future work for 2c. Row-level security is deferred by owner decision. Server-bound owner scoping and isolation tests remain required for 2c. The existing UTC capture date still affects the 00:00–05:29 IST window.
## Free-tier chatbot, revised Stage 2b

- The intended web and APK rollout uses `LLM_PROVIDER=gemini_free` with a dedicated Gemini Free Tier project and Cloud Billing disabled. `GEMINI_FREE_TIER_CONFIRMED=true` is the owner's confirmation of that Google-side setting. The app cannot independently verify billing. Real calls also require the server key and `GEMINI_PAID_SERVICE_CONFIRMED=false`. Missing or contradictory settings leave local answers available.
- The unpaid adapter accepts only the fixed labels `compare_spending`, `top_spending_category`, and `budget_pace`. Google receives static instructions, the label, and a constrained output schema. Original questions, history, dates, merchant names, identifiers, ledger or help text, and calculation results stay inside MoneyWise. Responses are validated as either the proposed operation or a request for clarification.
- Keep the account access gate and 18+ consent. Free-mode receipts are scoped to the revised disclosure. Switching modes requires renewed consent. The paid-mode adapter remains available behind its existing explicit paid settings.
- Keep the 30-per-user IST day and 5-per-minute chat limits. In free mode, the overall limit controls separate Gemini reservations in a rolling 24-hour window. It defaults to 10 and must be compared against the owner's actual AI Studio quota. One optional hosted call uses a two-second timeout. Quota, format, and connection failures use the local response.
- Stage 2c starts only after the owner reviews the revised Stage 2b. Its first scope is private keyword retrieval and approved help. Hosted embeddings, pgvector, and semantic search are deferred for this version. There are no schema changes in the revised 2b.
## Private keyword retrieval, Stage 2c

- `0004_chat_keyword_search` adds private per-user documents and a resumable cursor. PostgreSQL uses a GIN full-text index. SQLite uses whole-token keyword matches for development. Approved help is a versioned server-side catalog of the eight reviewed entries.
- The authenticated free-mode search API requires a current consent receipt. The owner is resolved from the access token. Search binds the owner and joins each document to the current ledger ID and row version. User and transaction IDs from request bodies are not accepted for scoping.
- A call to `POST /api/chat/search/index` reconciles at most 50 changed or missing documents and reports whether more remain. The cursor wraps to pick up older edits. The capture and ledger-writing routes do no indexing work. The caller must invoke batches to catch up. Automatic invocation and use in the chat answer flow are for the next stage.
- The indexing query selects a whitelist of fields and never loads raw bank messages. Only cleaned browser-authored notes can provide descriptions. Merchant identity is accepted from explicit `Merchant:` or `Subscription:` labels. Bank-derived descriptions use their ledger categories alone. Private-looking labels are skipped and remaining text is untrusted data.
- Consent withdrawal and indexing are serialized for the same account. Database cascades clear search documents and cursor state when consent is deleted. Deleted transactions remove their documents. Edits are hidden by the live-version join until the next reconciliation.
- No retrieval payload goes to Gemini. Pooled Neon verification is an owner-run smoke test on a disposable database. Row-level security, hosted embeddings, vector search, and changes to the UTC capture dates remain deferred.
## Retrieval in chat and automatic catch-up

- The consented free-mode app requests one index batch when it opens or comes back online or into view. It drains pending 50-row batches serially with a short delay. When caught up, a visible online app checks once a minute. Logout, a receipt change, or withdrawal stops the browser scheduler and aborts its outstanding request. A 401 or 403 stops retries. No indexing runs on Android capture or relies on a background Vercel process after a request ends.
- Private merchant questions match an exact normalized merchant label. The database aggregates all current, indexed, matching debit rows for the authenticated owner and date range, including pages beyond the first three search results. Same-days comparisons use the previous month's corresponding dates. Results disclose indexed-label coverage and avoid claiming a zero when there is no reliable match.
- Chat help uses the highest matching approved entry and says when there is no match. Retrieval and computed figures stay on the MoneyWise backend. The free Gemini adapter still receives only its fixed task labels. The earlier paid and fake modes retain their existing behavior.
- The latest migration remains `0004_chat_keyword_search`. Public rollout requires an owner-run synthetic smoke test through Vercel and the physical APK. Live Gemini behavior and pooled Neon remain unverified in automated local testing.

## Stage 2 guarded Gemini wording

- Stage 2 branches from main after Workstream B merged. Alembic has a single head at `0005_merchant_preferences`, with `0004_chat_keyword_search` as its direct parent. Stage 2 adds no schema revision.
- The synthetic path requires `gemini_free`, a server-side key, free-tier confirmation, an exact username on `CHAT_TEXT_ALLOWLIST`, and a new synthetic-mode receipt. With paid confirmation and owner approval the same path uses a separate paid-mode receipt and does not require the synthetic allowlist. Server checks run on each request and recheck eligibility before provider calls. Public access remains off by default.
- Local routing runs first. An unfamiliar question can make one Gemini routing call using a redacted question and up to six shortened turns. Allowed arguments are limited to fixed period and scope values for spending. Merchant matching and help search remain keyword-based and owner-scoped. The wording request can include up to three short approved-help or redacted merchant excerpts. Calculated figures, dates, counts, balances, ledger identifiers, and raw ledger rows stay on the server.
- Gemini selects reviewed English phrasing with exact placeholders. MoneyWise fills the values and retains the template if the provider adds any wording or numbers outside those formats. Simple spending supports alternate sentence order. Other tools retain their reviewed answer body with an optional introduction. A quota error adds a short note when it fits. Invalid tools, bad output, and provider failures fall back locally.
- Two calls at most per eligible question share the 10-second request deadline. The legacy label call and both text calls share a 10-call rolling daily ceiling. The owner reported a 15 RPM, 250,000 TPM and 500 RPD Free tier for Gemini 3.5 Flash-Lite. The owner runs the live evaluation on disposable synthetic data. Voice, embeddings, and vector search remain out of this phase.
- “Can I spend” and “left to spend” ask about the current budget. If the user has not named a single bucket, ask which one. Carry a clear bucket or spending-period correction from the immediately previous user turn. Figures always come from the signed-in user's data and are recalculated on each request. Top spending category combines Groceries, Food Delivery, and Dining Out as Food.
- The intent classifier distinguishes budget overview, pace, and remaining budget. It can carry an explicitly named bucket or a merchant period across recent related turns. A topic switch ends the chain. The opt-in hosted classifier can suggest remaining budget, pace, same-days comparison, or unused subscriptions within its fixed argument contract. A hosted budget bucket must match the user's wording. The authenticated owner and all calculations remain server-controlled.
- The default per-account chat limit is now 30 messages per rolling minute. The 30 messages per IST day and the separate Gemini call allowance continue to apply. The local evaluation can run its ten scenarios consecutively.

### 29. Reference Numbers Are Not Part of a Merchant's Identity

- **Decision:** `merchant_identity()` removes a bank reference before building the key: a trailing "Refno / Ref No / Reference Number / UTR / RRN / Txn ID" followed by digits, and any stand-alone number of 6 or more digits. "Campus Cafe Refno 111122223333" and "CAMPUS CAFE Refno 999988887777" both give `campus cafe`.
- **Reason:** A check on the live site after the merge showed that SBI messages of the form "trf to NAME Refno 1234..." keep the reference inside the parsed payee. The reference differs on every payment, so a remembered category never matched the next payment. The first tests missed it because their made-up messages had no reference.
- **Assumptions:** Only the identity used for remembering is cleaned; the bank parser and the stored note are unchanged, and the rules were unaffected because they match whole words. Short numbers and letter-digit names such as "Studio 54" or "Tata 1mg" are kept. A payee that is nothing but a reference has no identity. No preference had been saved on a real database before this fix, so no stored key needs converting.
- **Alternative Rejected:** Changing the SBI parser to cut the reference out of the payee, which would also change the notes users see and belongs to the shared parser fixtures.

## Confirmed category edits through chat

- The category edit runs before provider routing, behind CHAT_EDIT_ENABLED and the usual chat access and consent checks. It is a local, single-debit action. The model's tools remain read-only.
- Matching uses exact normalized browser merchant labels or captured payees parsed with B's existing helper, exact paise, and supported IST periods. A 'last' query keeps all matches on the latest matching day, up to five. Unknown merchant data requires an amount or date clue. Capture dates stored with the inherited UTC behavior are not rewritten.
- An opaque five-minute action is tied to the account, consent receipt, stable ledger ID, version, and intended bucket. An unrelated accepted chat turn clears open offers. A typed confirmation requires the single pending preview ID. A candidate selection creates a separate preview; it cannot commit a write.
- Confirmation checks the version under a transaction and saves the category change and audit state together. The same confirmed action can be replayed without another write. The old and new category are recorded; the existing subcategory is retained only when valid in the new bucket. Cancelled offers leave no committed audit history. Merchant preferences, raw capture data, and Android behavior are untouched.
- The browser refreshes finance data after an acknowledged write. Keyword indexing continues through the existing version and catch-up mechanisms.

- Gemini pins are environment-configurable but only the two documented stable IDs are currently allowlisted. The default thinking enums follow the REST spelling. Only safe failure categories cross the transport error boundary.

## Local intent, slots, and ledger lists

- Edit detection previously missed singular buckets and plural transaction wording. Bare amounts only worked in narrow positions. A short bucket reply depended on reconstructing a filtered history turn. Normalization and explicit local edit context preserve amount, merchant, date and source bucket across a clarification. Context is a parsing hint. The server still resolves and versions the owned row.
- Run explicit rules first. A small character-trigram cosine comparison against checked-in intent examples adds typo tolerance without a runtime model or dependency. Require at least 0.76 similarity and a 0.12 lead before acting on a similarity result. The 0.34–0.76 band can offer likely intents. Similarity alone cannot start an edit. Fuzzy slot selection requires a close, distinct match and uses only the applicable categories or matching owner's merchant vocabulary.
- A reference to a selected, previewed or recently saved expense requires an owner/consent-bound action ID and the latest chat usage marker. The current ledger version must still match. New offers and unrelated turns replace the marker. Corrections and reversals create previews and still require confirmation.
- List requests run locally before Gemini in every provider mode. Each list has at most ten owner-filtered debit rows and the full matching total. The browser keeps list rows out of chat history, and the server drops the list response from provider history. The shipped spending-by-merchant exact-label index remains unchanged.
- The benchmark includes 480 synthetic utterances, 40 per intent, with 144 held-out variants grouped by base phrase. Slot accuracy counts a slot only when the intent is also correct. The 90% intent and 95% slot floors leave room for deliberate clarification while catching class-wide regressions. The write safety regression uses real preview/confirm flows against SQLite in addition to checking for wrong edit proposals in the benchmark.
## Text-to-SQL isolation

The synthetic demo executes against a request-local SQLite snapshot. The trusted server reads a bounded set of the authenticated owner's data from the application database. SQLGlot validates the PostgreSQL-form proposal before rendering the SQLite subset. This replaces the proposed PostgreSQL role, views and pooler session binding. No production DDL or migration is required. Joins and nested subqueries are out of scope. The optional PostgreSQL test verifies the source boundary; the model's SQL still executes only in SQLite.

---

## Multi-Account, Credit Cards & Transfers (`multi-account`, `0007_multi_account`)

- **Alembic Head & Safe Backfill (`0007_multi_account`):** Chains cleanly after `0006_chat_category_edit`. Creates `accounts` (user, bank, `account_type`, strictly 4-digit `masked_last4`, `nickname`, nullable `balance` + `balance_as_of`, nullable `credit_limit`, `include_in_budget`, `include_in_balance`, `needs_setup`, `active`) and adds `account_id`, `kind` (`expense | income | transfer`), `transfer_pair_id`, and `suggested_transfer_pair_id` to `transactions`. Upgrades backfill `kind = 'income'` for existing `txn_type = 'credit'` rows, create one `"Primary"` account (`balance = NULL`) per existing user, and assign `account_id` so existing user totals remain identical before and after migration.
- **Definition of Common Available Balance:** Previously, MoneyWise had no tracked account balances and displayed `budgetRemaining = effectiveIncome - (totalSpent + totalSaved)` as Available Balance. With `multi-account`, `compute_available_balance()` sums `balance` across active non-card accounts where `include_in_balance = true` and `balance IS NOT NULL`; when no deposit account has a tracked balance yet (legacy users, `"Not tracked"` accounts, or offline Guest Mode), it seamlessly falls back to `budgetRemaining` (while surfacing both numbers on the Dashboard). Credit cards default to `include_in_balance = false` and `include_in_budget = true`.
- **Single-Count Credit Card Accounting & Refunds:** Credit card purchases count once at purchase time against 50/30/20 budgets (never deducting deposit balances). Subsequent credit card bill payments and card-side `"payment received"` credits classify as `kind = 'transfer'` (`bucket = 'Transfer'`, `category = 'Credit Card Payment'`), excluding them from spending, categories, charts, subscriptions, goals, threshold alerts, and PDF/PPTX audits. Card refunds/reversals (`kind = 'expense'`, `txn_type = 'credit'`) subtract from spend (`signed_spend_effect`) rather than inflating income.
- **Per-Account 5-Second Dedupe & Balance Priority:** `/api/ingest` resolves `(user_id, bank, masked_last4)` first so 5-second dedupe (`Stage 2`) only absorbs duplicate SMS+notification alerts on the **same** account, while same-amount transactions within 5 seconds on **different** accounts remain separate. Account balances use SMS `Avl Bal` as ground truth (setting `balance_as_of`), adjust tracked deposit balances by `±amount` when `Avl Bal` is absent, and leave unknown balances as `None` (`"Not tracked"`).
- **Transfer Classification Risks & Manual Override:**
  - *False-positive mitigation:* CC bill payment keywords require explicit bill/card payment context rather than generic words like `"card"` (so `"Gift Card"` or `"Hallmark Cards"` stays an expense). Server-detected transfers override any popup bucket tap.
  - *False-negative mitigation:* Generic UPI transfers to card-bill apps (`VPA`) with no `"credit card"` wording still pair if the matching card-side `"Payment received"` SMS arrives within 48h; uncertain own-account deposit pairs (`>10 min` or lacking transfer keywords) stay `expense`/`income` with `suggested_transfer_pair_id` for 1-click user confirmation; any row can be flipped `Transfer <-> Expense` in place via `PATCH /api/transactions/{ledger_id}/kind` (`row_version`-checked).
- **Browser Save Preservation:** `ledgerChanges` in `frontend/src/lib/ledgerSync.js` and `_ledger_fields()` in `backend/routers/user_data.py` preserve `kind` and `accountId` (with ownership IDOR check) across versioned edits without overwriting `transfer_pair_id`, `raw_text`, or `capture_id`.
- **Chatbot Scope:** Chatbot code (`backend/services/chat/**`, `routers/chat.py`, `ChatTab.jsx`) was left untouched; exact view/query update instructions are recorded in `docs/HANDOFF-categorization.md` section 7.

