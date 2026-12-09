# MoneyWise categorization handoff (Workstream B)

Read this file fully at the start of every session. Also read the chatbot
workstream's handoff (`docs/HANDOFF-chatbot.md` on branch `chatbot-backend`).
Never edit their file. Do not create any other agent-context file.

## 1. Context

- MoneyWise: personal finance app on the 50/30/20 rule (Needs / Wants / Savings).
  Android captures bank SMS and notifications; the server parses them into a ledger.
- Repo: `github.com/darshkeshav18/byox_team_03` (live: `byox-team-03.vercel.app`).
  The original app `github.com/darshkeshav18/Money_wise` is a read-only reference.
- Stack: FastAPI + SQLAlchemy + Pydantic v2 + Alembic (`backend/`), React + Vite
  (`frontend/`), thin Kotlin WebView app (`android/`), Neon Postgres on Vercel,
  SQLite locally. Vercel entry: `api/index.py`.
- Key decisions: the server is authoritative for parsing
  (`backend/services/bank_parsers.py`); `POST /api/ingest` dedupes by `capture_id`
  and a 5-second window (`capture_aliases`); categories live in
  `backend/services/constants.py`; `effective_income = baseIncome + monthlyCredits`;
  Guest Mode is offline with its own maths; fixtures in `shared/fixtures/` are anonymized.
- Rules: own feature branch, never `main`. No force-push, no deleting branches,
  tags or releases, no GitHub / Vercel / Neon settings changes. No secrets,
  database URLs or real SMS / statements in the repo or in chat; synthetic data
  only. Schema changes go through Alembic plus the models-match-migrations test.
  Production migrations are run by Toshimah only. Run pytest, Vitest and the
  frontend build before reporting done. Never weaken a test. Record assumptions
  in `docs/DECISIONS.md`. Do not edit the README without asking. Explain in
  simple language, show a plan first, and ask before changing app behaviour.

## 2. Goal and design

- Goal: categorize captured payments automatically, show them as "Suggested",
  and let the user verify them against an uploaded bank statement.
- Funnel, cheapest first: merchant rules -> per-user merchant memory -> LLM
  (allowed categories only, strict output, low confidence = Uncategorized).
  Capture is never blocked by the AI. A user-chosen category always wins.
- Two separate facts per row: how the category was chosen (`user`, `rule`,
  `history`, `ai`, `statement`, `unknown`) and whether the bank confirmed it
  (Suggested -> Verified / Corrected). The original prediction is kept.
- Statement verification: CSV / Excel first, PDF later. One-to-one matching on
  amount, direction, date within about 2 days, reference, then text. Preview
  first; nothing is applied until the user approves.
- Exports: Suggested ledger (stamped unverified) and Verified ledger.
- Privacy: redact before any external AI call; opt-in; nothing sensitive in logs.
- Build order: (1) statuses + Suggested label, rules only; (2) merchant memory
  + corrections; (3) AI step; (4) popup and ledger UI; (5) CSV / Excel upload,
  matching, preview; (6) exports; (7) PDF and more banks; (8) accuracy,
  privacy review, docs.

## 3. Known problems

| Problem | Where | Status |
|---|---|---|
| Every browser save deletes and recreates all of a user's transactions, wiping capture data and any new B columns | `sync_user_data`, `backend/routers/user_data.py` | FIXED on `main` by Samhita (`0002_ledger_save`, merged 2026-12-07). Rows are edited in place; capture data is kept. Her code: do not edit |
| Capture date stored in UTC (00:00-05:29 IST lands on the previous day) | `routers/ingest.py`, `routers/transactions.py` | OPEN. Not in this phase (answer 2). Do not touch |
| Statement picker is fake ("12 entries logged") | `frontend/src/components/StatementUploadModal.jsx` | Fixed in Phase 1A-4: honest "coming soon" message |
| 5-second rule can merge two real same-amount payments | `routers/ingest.py` | Known, inherited, unchanged |
| Raw SMS kept forever in `transactions.raw_text` and the phone queue | `models.py`, `ApiClient.kt` | OPEN, retention rule undecided |
| Popup sets only a bucket ("Other Needs" etc.), never a category | `routers/transactions.py` | Known, design must allow for it |
| No merchant column; payee text sits in the editable `note` | `models.py` | Worked around: the payee is re-read from `raw_text` (`services/merchant_memory.py`) |
| Migration `0005_merchant_preferences` has not been run on the real database | `backend/alembic/versions/` | OPEN. The owner runs `alembic upgrade head` (never the assistant). Until then capture and rules work; only "remember" is inactive. It now sits after `0004_chat_keyword_search` (re-pointed 2026-12-08) |
| Vercel request limit 4.5 MB; no background workers | deployment | Design constraint for uploads and the AI step |
| Not tested on a physical phone | `android/` | OPEN |

## 4. Decisions and answers from Toshimah

- Only `docs/HANDOFF-categorization.md` is created as a coordination file. No other agent-context file.
- Commits and PRs carry no AI co-author or attribution lines; Toshimah is the only author.
  (History was rewritten once on 2026-12-07 to remove such lines, a one-time approved exception.
  The no-force-push rule applies again. Local branch `backup-categorization-before-rewrite` must not be deleted.)
- The browser-save bug was Samhita's to fix and is now fixed on `main` (see section 3). Never edit her fix.
- B's data goes in its OWN separate table, linked to a transaction by `ledger_id` (unique per user,
  permanent). Not `external_id`: some old rows share one.
- B's first migration waits until `chatbot-backend` is merged into `main` and will be `0005`
  (after her `0003_chat_usage` and `0004_chat_keyword_search`).
- Answers given 2026-12-07:
  1. Popup taps: if the user tapped a bucket, the rules may pick the category inside that same bucket.
     Never change the bucket the user chose.
  2. IST dates: not in this phase. Leave the UTC date bug alone.
  3. Dashboards: Suggested rows count in dashboards and reports (real payments; only the category is a guess).
  4. Statement picker: replace the fake "12 entries logged" with an honest "coming soon" message. No fake success.
  5. Date difference: same amount and direction, 1-2 days apart = Verified, keeping both dates. Only a
     different amount, or a date the user confirms is wrong, = Corrected. (Matcher updated.)
- Hard rules for Phase 1:
  - Any category change from the UI goes through Samhita's existing edit path (`commitFinanceData`,
    `ledgerChanges`, `row_version`). Never bypass it.
  - Shared files: small ADDITIONS only; show Toshimah the exact lines and get an OK before editing.
  - New frontend API calls go in `frontend/src/lib/categorizationApi.js`, not `api.js`.
  - Bring `main` in with `git merge origin/main` (not rebase). Never force-push.
- Approved shared-file additions for Phase 1A (approved 2026-12-07, not yet made unless section 5 says so):
  - `backend/main.py`: `from backend.routers import categorization` after the `backend.security` import,
    and `app.include_router(categorization.router)` after `app.include_router(ingest.router)`.
  - `frontend/src/App.jsx`: a `handleApplySuggestedCategory(id, bucket, category)` handler after
    `handleDeleteExpense` that calls `commitFinanceData({ nextExpenses })`, and the prop
    `onApplySuggestedCategory={handleApplySuggestedCategory}` on `<ExpensesTab>`.

- Auto-categorization goal (approved 2026-12-08). No migration, no new table, no shared files:
  1. A new payment is categorized automatically when a rule is confident; the user does not press Confirm.
  2. A payment is always saved; no confident rule = Uncategorized. A bucket tapped in the popup, before
     or after upload, is kept and a rule may only pick the category inside it.
  3. The user changes a category through the existing edit flow; a saved user choice always wins.
  4. Categories and edits persist; `ledger_id` stays the same.
  - Threshold approved: auto-apply at confidence >= 0.85 (exact known brands, 0.9). Run-together names
    (0.75) and generic words (0.6) are only suggested.
  - Phases: 1 auto-categorize at capture; 2 "Auto" tag worked out on the server from `raw_text`, nothing
    stored; 3 persistence and end-to-end test. One phase at a time, report and wait.
  - Follow-up, not to be built yet: migration `0005` storing each original prediction for accuracy tracking.

- "Remember for future payments" (asked and approved 2026-12-08):
  - Owner approved creating migration `0005_merchant_preferences` now, attached after `0002_ledger_save`
    for the moment, although `chatbot-backend` is not merged. It must NOT be run on any real database
    until its `down_revision` is changed to `0004_chat_keyword_search`. This replaces the earlier
    "no migration until chatbot-backend is merged" rule for this one migration only.
  - Owner approved appending the `MerchantPreference` class at the end of SHARED `backend/models.py`.
  - Order for a new payment: a bucket tapped for that payment, then the user's remembered category for
    the merchant, then the rules. Preferences are per user. Changing one never changes past payments.
  - Merging to `main` is the owner's decision. On 2026-12-08 the owner said to merge `categorization`
    into `main`, and approved changing one line in `backend/tests/test_phase8_migrations_and_spa.py`
    (Samhita's) so the expected newest migration is `0005_merchant_preferences`.

Still open (do not assume answers):
1. Review of the starter merchant rules in `backend/services/categorizer/rules.py`.
2. Banks and CSV / Excel layouts first, with anonymized samples.
3. For old rows, what counts as a user-chosen category?
4. Do Suggested rows count in chatbot answers? (Dashboards and reports: yes.)
5. Import entry point: onboarding picker or ledger?
6. Statement-only rows and ambiguous matches after review.
7. Retention of statement data and raw SMS; contents of each export.
8. Which parts of B are available before Pro exists?
9. AI provider and spending cap for B. (The chatbot side uses Gemini.)
10. Excel statements need a new package (`openpyxl`) in shared config files: when, and who tells Samhita?
11. Private payee names and non-phone UPI IDs survive redaction: acceptable for the AI step?

## 5. Current state

- Branch: `categorization`. `origin/main` was merged in again on 2026-12-08 (`67374b4`, which contains
  Samhita's merged `chatbot-backend`); the only conflict was `docs/DECISIONS.md`, both sides kept.
  Run `git log -1 --oneline` for the branch tip.
- Done (all pure code, not called by the app):
  - `backend/services/categorizer/`: `rules.py` (merchant rules, run-together names), `merchant.py`
    (name clean-up), `redact.py` (redaction before any AI call).
  - `backend/services/statements/`: `reference.py` (reference numbers), `parser.py` (CSV statements,
    built-in `csv` only), `matcher.py` (one-to-one matching in paise; 1-2 day gaps are matches and the
    gap is in `Match.date_gap_days`).
  - Tests: `backend/tests/test_categorizer_rules.py`, `test_redaction.py`, `test_statement_*.py`.
    Fixtures: `shared/fixtures/categorizer_fixtures.json`, `shared/fixtures/statements/`.
  - Assumptions: `docs/DECISIONS.md` sections 18 to 21.
- Phase 1A (approved 2026-12-07; no migration; one sub-step at a time, report and wait after each):
  - 1A-1 DONE: merged `origin/main`, switched the link to `ledger_id`, matcher updated for answer 5.
  - 1A-2 DONE: `GET /api/categorization/suggestions` in new `backend/routers/categorization.py`.
    Read-only, saves nothing. Rule suggestions for the user's debit rows that are Uncategorized or
    exactly "Other Needs / Other Wants / Other Savings", keyed by `ledger_id`, merchant text from the
    row's `note`. For an "Other ..." row the suggestion stays inside that bucket. The two
    approved lines are in `main.py`. Tests: `backend/tests/test_categorization_suggestions.py`.
  - 1A-3 DONE: "Suggested: <category>" badge in `ExpensesTab.jsx` with Confirm (one tap, through her save
    path via the approved `handleApplySuggestedCategory` in `App.jsx`) and Change (opens the existing
    edit window). API call and helpers in new `frontend/src/lib/categorizationApi.js`; styles appended
    to `style.css`. Signed-in users only. Tests: `frontend/src/lib/__tests__/categorizationApi.test.js`.
    Checked by hand in a local run with a synthetic account.
  - 1A-4 DONE: `StatementUploadModal.jsx` shows "Statement import is coming soon. Nothing has been
    imported." with a Close button. No file picker, no fake success message, and it never calls
    `onParsed`, so the bank is not marked as linked. The card that opens it in `OnboardingScreen.jsx` was
    reworded (owner approved) to "Statement import is coming soon. Nothing can be imported yet."
    with a "Coming soon" badge; only those two lines of text changed.
  - Phase 1A is complete.
- Auto-categorization work (approved 2026-12-08, see section 4):
  - Phase 1 DONE: `backend/routers/ingest.py` runs the rules when a capture is stored.
    `backend/services/categorizer/auto.py` holds `AUTO_APPLY_MIN_CONFIDENCE = 0.85` and
    `confident_category()`. No tap + confident rule = that bucket and category (`action` is
    `auto_filed`); otherwise Uncategorized as before. Tap with the upload = tapped bucket kept, rule may
    pick the category inside it. Tap arriving later (`_apply_late_category`) = applied when the row is
    still Uncategorized, or when `row_version` is still 1 (nobody touched the row since capture) and the
    tapped bucket differs; a tapped or edited row is never changed. Any categorizer error is caught
    (`_auto_category`), only the error type is logged, and the capture is saved as before.
    Tests: `backend/tests/test_ingest_auto_categorization.py`.
  - Phase 2 DONE: `GET /api/categorization/suggestions` also returns `autoCategorized`
    (`ledgerId`, `bucket`, `category`). A row is listed when it is a captured debit, `row_version` is
    still 1, and re-running the confident rules on the payee parsed from `raw_text` gives its current
    bucket and category. Nothing is stored; `raw_text` is never returned. `ExpensesTab.jsx` shows a
    small "Auto" tag via `isAutoCategorized()` in `categorizationApi.js` (which also has
    `fetchCategoryInfo()` and `categoryInfoRequestKey()`); style `.auto-category-tag` in `style.css`.
    Any saved user change (category, note, amount, confirming a suggestion) removes the tag for good.
    Suggested badge is unchanged and now only appears for old rows and medium-confidence matches.
    Tests: `backend/tests/test_ingest_auto_categorization.py`,
    `frontend/src/lib/__tests__/categorizationApi.test.js`. Checked by hand locally.
  - Phase 3 DONE: end-to-end tests only, no product code.
    `backend/tests/test_auto_categorization_end_to_end.py` covers: known merchant auto-categorized;
    unknown merchant saved as Uncategorized; popup bucket respected with and after the upload;
    categorizer error still saves; a user correction survives a reload, re-sent captures and a new
    sign-in with the same `ledger_id`; an out-of-date edit gets 409 and changes nothing.
    `frontend/src/lib/__tests__/categorizationFlow.test.js` covers the browser side (edit is sent as an
    edit of the same row, never a create). Hand check done locally on a throwaway database outside
    the repo: edit, refresh, reopened tab, sign out and back in.
  - The auto-categorization goal is complete.
- "Remember for future payments" DONE (2026-12-08):
  - Table `merchant_preferences` (`MerchantPreference` in `models.py`, migration
    `0005_merchant_preferences`): one row per user and merchant key, with bucket and category.
  - `backend/services/categorizer/identity.py`: `merchant_identity()` gives the key (lowercase, accents
    and company words removed, exact match). Names made only of generic words ("Mart", "Medical
    Store"), bare numbers and very short names give None and are never remembered.
  - `backend/services/merchant_memory.py`: `captured_payee()` (payee from `raw_text`),
    `remembered_category()`, `load_preferences()`, `remember_category()` (save or update).
  - `routers/ingest.py`: `_remembered()` looks the merchant up inside a savepoint; `_auto_category()`
    uses it before the rules and never across a tapped bucket. Any failure is caught and logged by
    type only.
  - `routers/categorization.py`: `GET /suggestions` also returns `rememberable` (`ledgerId`,
    `merchant`) and offers a remembered category for older rows with `source: "history"`;
    `POST /api/categorization/remember` (`ledgerId`, `bucket`, `category`) saves the preference only
    when that bucket and category are already saved on the row (409 otherwise; 400 for Uncategorized;
    422 when the merchant cannot be identified; 503 when the table is missing).
  - Frontend: "Remember for future payments" checkbox, ticked by default, on the Suggested badge in
    `ExpensesTab.jsx` and in `ExpenseModal.jsx` (shown only when the server lists the row as
    rememberable). The category is saved first through the normal versioned save, then
    `rememberCategory()` in `categorizationApi.js` is called. Unticked = no call.
  - Tests: `backend/tests/test_merchant_memory.py`, `frontend/src/lib/__tests__/categorizationApi.test.js`.
    Hand check done locally on a throwaway database.
  - Not built: a screen to list or forget remembered merchants; the checkbox in the "Categorize
    Ignored Transaction" window (it only picks a bucket and is wired through `App.jsx`).
  - MERGED TO `main` on 2026-12-08 (`c0cc908`, a normal `--no-ff` merge, at the owner's request). The
    live site was checked without signing in: the new routes answer and the new ledger code is in the
    served bundle. Not yet checked: a signed-in session on the live site, a real phone capture, and
    the real database. Migration `0005` still has to be run by the owner (section 3).
  - Fixed 2026-12-08 after a live check: bank reference numbers ("NAME Refno 1234...") were part of
    the merchant identity, so remembering never matched. `identity.py` now strips them
    (DECISIONS section 29). Merged to `main` the same day.
  - Seen on the owner's live account: only one old payment, saved without its bank message, so no
    badge, tag or checkbox can show on it. A new capture is needed to see the features.
  - Idea, not approved: add "Uncategorized" to the category filter in `ExpensesTab.jsx`.
  - Nothing else may start until the owner approves it.
  - Follow-up, NOT built (needs `chatbot-backend` merged first, then the owner's OK): migration `0005`
    storing each original prediction, its source and confidence, linked by `ledger_id`. It would let
    the "Auto" tag survive a note-only edit, stop a first-tap row taking a second tap, and give
    accuracy numbers.
- Phase 1B (only after `chatbot-backend` merges): B table + migration `0005` linked by `ledger_id`;
  run the rules during ingest and store prediction, source and confidence; record "user chose this
  category" on confirm or change. Capture must never fail because of categorization.
- Later, do not start: 2 merchant memory, 3 AI step via Samhita's wrapper with redaction and opt-in,
  4 Android popup, 5 real statement upload and preview, 6 exports, 7 PDF / more banks, 8 accuracy,
  privacy review, real-phone test.
- Known limits of auto-categorization: "Auto" ends after any saved change, even a note-only edit; a
  row first saved with a tap and never changed can take one later, different tap; a payment auto-filed
  under Savings is not marked as an investment holding; only exact known brands are auto-applied.
- Known limits of Phase 1A: no suggestions in Guest Mode; a badge cannot be dismissed for good until
  the B table exists; dashboards are unchanged because nothing is applied until the user confirms.
- Alembic (checked 2026-12-08): one chain, `0001` -> `0002_ledger_save` -> `0003_chat_usage` ->
  `0004_chat_keyword_search` -> `0005_merchant_preferences` (head, B's). `0005` has not been run on
  any real database (see section 3). Fetch and list heads
  before creating one; if two heads appear, stop and ask.
- How the ledger works now (Samhita's fix, on `main`): each transaction has `ledger_id`,
  `row_version` and `create_key`. In the browser a row's `id` is its `ledger_id`. Saves send explicit
  creates, edits and deletes (`frontend/src/lib/ledgerSync.js`); an edit changes only user-editable
  fields and bumps `row_version`; a stale version gets a 409 "please refresh".
- Test commands (from the repo root):
  - `python -m pytest -q`
  - `npm --prefix frontend test`
  - `npm --prefix frontend run build`
  - `cd android && ./gradlew testDebugUnitTest` (only if Android changes)
- Unfinished: nothing half-done.
- Watch: on 2026-12-07 one full `pytest` run showed 1 failure that did not come back in 19 further
  runs; the failing test's name was not captured. Timing-sensitive tests exist in
  `test_phase2_auth_sync.py`, `test_phase4_ingest_and_parsers.py` and `test_phase5_reports_and_admin.py`
  (not B's). If it recurs, capture the name with `python -m pytest -q -rf` and tell Toshimah.

## 6. Parallel-work rules

- Workstream A (Samhita + Codex, chatbot) owns: `backend/routers/chat.py`,
  `backend/services/chat/**`, the chat models, migrations `0003_chat_usage` and `0004_chat_keyword_search`,
  the `capabilities` field in `routers/user_data.py`, and the chat edits in
  `App.jsx`, `ChatTab.jsx`, `chatClient.js`, `api.js`. Also theirs: the browser-save fix
  (`sync_user_data`, `_apply_ledger_changes`, `ledgerSync.js`, the change-list save in `App.jsx`,
  `ledger_id` / `row_version` / `create_key`, migration `0002_ledger_save`).
- B owns: `routers/ingest.py`, `bank_parsers`, categorizer and statement services,
  new B models, statement and export endpoints, the ledger and statement upload
  UI, and the Android popup and `ApiClient` changes.
- Shared files (`models.py`, `schemas.py`, `main.py`, `database.py`, `App.jsx`,
  `api.js`, the Alembic versions folder): small additive edits only, and tell
  Toshimah first.
- One Alembic chain. Fetch and list heads before any migration. If A is not
  merged, do not migrate on top of `main`: ask. If two heads appear, stop and ask.
- Reuse A's LLM wrapper (`backend/services/chat/llm/`) once merged; never build a second one.
- Fetch at the start of each session; bring `main` in with `git merge origin/main` (not rebase). A is
  expected to merge first. Toshimah decides the merge order.
- Do not touch the browser-save or date bugs without approval.
- End of session: update sections 4 and 5, commit, push.

---

## 7. Production Demo Update (`demo-production`)

Added live classroom demo readiness on `demo-production` (branched from `origin/main` at `f0ed080`), keeping all chat code untouched and keeping Alembic head cleanly at `0005_merchant_preferences` (compatible with Workstream A's pending `0006_chat_category_edit`):

- **Idempotent Demo Account Seeder & Reset CLI (`backend/demo_seed.py`):**
  - Run with direct Neon URL `DATABASE_URL_UNPOOLED` (prompts silently via `getpass` when omitted; refuses `-pooler.` URLs unless local `--allow-sqlite`):
    ```powershell
    python -m backend.demo_seed --reset
    ```
  - Prompts interactively for username & hidden password (never committed to repo). Seeds current & prior IST month transactions across Needs, Wants, Savings, credit income, `Example Cafe` (`₹500` current month, `₹300` prior month for Chatbot), `Example Streaming` / `Example Music` subscriptions, `Emergency Fund` goal + injections, `Nifty 50 Index SIP` investment, `kaveri dairy` preference, `BLINKITCOMMERCE` (`Suggested: Groceries 75%`), `Campus Cafe Refno ...` uncategorized, `BESCOM Power` (`₹1,450` vs `₹1,485` mismatch in `demo_statement.csv`), and cash `Local Fruit Market (Cash)`.
- **Gated Classroom Demo Endpoints & Panel (`backend/routers/demo.py`, `DemoCapturePanel.jsx`):**
  - Strictly gated server-side by `DEMO_MODE_ENABLED=true` and `DEMO_ALLOWED_USERNAMES=<demo_username>`, exposed via `UserDataResponse.demoMode` (leaving `UserCapabilities` untouched for Workstream A). Non-allowlisted real users get `demoMode: false` and `403` on `/api/demo/*`; guests get `401`.
  - Presets submit real `POST /api/ingest` calls under the presenter's JWT across HDFC, SBI, Canara, Union Bank, and SuperMoney formats, plus duplicate-replay and `POST /api/demo/reset`.
  - Early-morning `00:00–05:29 IST` clicks use `buildDemoIngestTimestamp()` to stay on today's IST ledger date without altering global `backend/routers/ingest.py` UTC behavior.
- **CSV Statement Verification (`backend/routers/statements.py`, `StatementVerifyModal.jsx`):**
  - `POST /api/statements/preview` & `POST /api/statements/apply` enforce `1 MB` / `2,000` row Vercel serverless limits with JSON transport (no `python-multipart` needed).
  - Matches [demo_statement.csv](../shared/fixtures/statements/demo_statement.csv) (exact, 1-day gap, amount mismatch `BESCOM Power`, statement-only `NAMMA METRO CARD TOPUP`, ledger-only cash item), applies only after approval with `rowVersion` optimistic locking, renders `Verified` / `Corrected` pills in `ExpensesTab`, and downloads a formula-injection-safe CSV.
- **One-Page Presenter Guide:** See [DEMO-SCRIPT.md](./DEMO-SCRIPT.md).
