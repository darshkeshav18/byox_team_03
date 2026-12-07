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
