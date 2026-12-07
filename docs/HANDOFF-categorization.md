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
| Every browser save deletes and recreates all of a user's transactions, wiping capture data and any new B columns | `sync_user_data`, `backend/routers/user_data.py` | OPEN. Owner: chatbot side (Samhita), to be fixed later, not a priority. B must not touch it and must design around it (see section 4) |
| Capture date stored in UTC (00:00-05:29 IST lands on the previous day) | `routers/ingest.py`, `routers/transactions.py` | OPEN, fix proposed (IST, new rows only), not approved |
| Statement picker is fake ("12 entries logged") | `frontend/src/components/StatementUploadModal.jsx` | OPEN |
| 5-second rule can merge two real same-amount payments | `routers/ingest.py` | Known, inherited, unchanged |
| Raw SMS kept forever in `transactions.raw_text` and the phone queue | `models.py`, `ApiClient.kt` | OPEN, retention rule undecided |
| Popup sets only a bucket ("Other Needs" etc.), never a category | `routers/transactions.py` | Known, design must allow for it |
| No merchant column; payee text sits in the editable `note` | `models.py` | To be added in Phase 1 |
| Vercel request limit 4.5 MB; no background workers | deployment | Design constraint for uploads and the AI step |
| Not tested on a physical phone | `android/` | OPEN |

## 4. Decisions and answers from Toshimah

- 2026-12-07: only `docs/HANDOFF-categorization.md` is created as a coordination file.
- 2026-12-07: this handoff and the Phase 1 plan (below) are approved.
- 2026-12-07: the browser-save bug will be fixed later by Samhita's side; it is not a priority now.
  Consequence for B (approved 2026-12-07): do not put B data in new columns on
  `transactions`, because every browser save recreates those rows. Keep it in a separate table
  keyed by `user_id` + the transaction's `external_id`, which survives a browser save.
  A payment captured moments before a stale browser save can still disappear until the bug is fixed.
- 2026-12-07: approved and built as stand-alone code (not called by the app): reference extractor,
  statement-to-ledger matcher, redaction function.
- 2026-12-07: approved and built as stand-alone code: CSV statement parser (built-in `csv` only,
  no new package) and clean-up of run-together merchant names. The matcher was not changed.
- History of categorization rewritten on 2026-12-07 to remove AI co-author trailers (approved by
  Toshimah, one-time exception). File content is unchanged; only commit hashes and messages changed.
  The no-force-push rule applies again. Commits carry no co-author or AI attribution lines.

Still open (do not assume answers):
1. (answered above)
2. (answered) B waits for `chatbot-backend` to merge into `main`, then rebases and creates `0003_...` on top of `0002_chat_usage`.
3. IST date fix for new rows only: approved or not?
4. May the categorizer refine the category inside a bucket the user tapped on the popup?
5. Review of the starter merchant rules in `backend/services/categorizer/rules.py`.
6. May `StatementUploadModal` stop claiming "12 entries logged"?
7. Banks and CSV / Excel layouts first, with anonymized samples.
8. For old rows, what counts as a user-chosen category?
9. Do Suggested rows count in dashboards, reports and chatbot answers?
10. Import entry point: onboarding picker or ledger?
11. Statement-only rows and ambiguous matches after review.
12. Retention of statement data and raw SMS; contents of each export.
13. Which parts of B are available before Pro exists?
14. AI provider and spending cap.
15. Should a date difference of 1-2 days with the same amount count as Verified (keeping both dates) instead of 'different'/Corrected?
16. Excel statements need a new package (`openpyxl`) in shared config files: when, and who tells Samhita?

## 5. Current state

- Branch: `categorization` (from `origin/main` at `3914e8d`).
- Last code/docs commit before this handoff update: `e74f694` (after the history rewrite; the old
  hashes such as `0ca263b` no longer exist on GitHub). Run `git log -1 --oneline` for the branch tip.
- Done:
  - Read-only review and Understanding Report.
  - Rules categorizer as pure functions, not yet called by any route:
    `backend/services/categorizer/` (`merchant.py`, `rules.py`),
    `shared/fixtures/categorizer_fixtures.json`, `backend/tests/test_categorizer_rules.py`.
  - Also pure and not yet called by any route (assumptions in `docs/DECISIONS.md` section 19):
    `backend/services/statements/reference.py` (reference-number extraction),
    `backend/services/statements/matcher.py` (one-to-one matching, amounts in paise),
    `backend/services/categorizer/redact.py` (redaction before any AI call),
    with `backend/tests/test_statement_reference.py`, `test_statement_matcher.py`, `test_redaction.py`.
  - `backend/services/statements/parser.py`: CSV statement parser (`parse_statement_csv`), tested on
    two invented layouts in `shared/fixtures/statements/` (`backend/tests/test_statement_parser.py`).
    Assumptions in `docs/DECISIONS.md` section 20.
  - Rules now also match run-together merchant names and drop company filler words.
- Not started, can be done without the merge: nothing further is approved. Ideas: an evaluation
  script for rule accuracy on a labelled synthetic set; real anonymized bank layouts for the parser.
- Next (Phase 1, each needs the answer shown):
  - New side table for B data + migration `0003_...` (approved; WAITING for `chatbot-backend` to merge into `main` first).
  - Call the rules from `routers/ingest.py`; add the fields to `schemas.py` and `serialize_transaction` (answers 1, 2, 4).
  - Confirm / change category endpoint in `routers/transactions.py`.
  - "Suggested" badge and one-tap confirm in `ExpensesTab.jsx`.
- Latest Alembic revision: `0001_initial` on `main`; `0002_chat_usage` on
  `chatbot-backend` (not merged, checked 2026-12-07). B has created no migration. B must not create `0002`.
- Chatbot side's plan (from their handoff, 2026-12-07): Stage 1 is the browser-save fix on a new
  branch `ledger-save-fix` (no commits yet); Stage 2 (Gemini provider) waits until that fix is on
  `main`. So the fix may reach `main` before `chatbot-backend`. Re-check the Alembic heads and the
  agreed order with Toshimah before creating `0003`.
- Test commands (from the repo root):
  - `python -m pytest -q`
  - `npm --prefix frontend test`
  - `npm --prefix frontend run build`
  - `cd android && ./gradlew testDebugUnitTest` (only if Android changes)
- Unfinished: nothing half-done. No shared file has been edited except an
  appended section in `docs/DECISIONS.md`.

## 6. Parallel-work rules

- Workstream A (Samhita + Codex, chatbot) owns: `backend/routers/chat.py`,
  `backend/services/chat/**`, the `ChatUsage` model, migration `0002_chat_usage`,
  the `capabilities` field in `routers/user_data.py`, and the chat edits in
  `App.jsx`, `ChatTab.jsx`, `chatClient.js`, `api.js`. Also theirs: the browser-save fix
  (`sync_user_data`, branch `ledger-save-fix`).
- B owns: `routers/ingest.py`, `bank_parsers`, categorizer and statement services,
  new B models, statement and export endpoints, the ledger and statement upload
  UI, and the Android popup and `ApiClient` changes.
- Shared files (`models.py`, `schemas.py`, `main.py`, `database.py`, `App.jsx`,
  `api.js`, the Alembic versions folder): small additive edits only, and tell
  Toshimah first.
- One Alembic chain. Fetch and list heads before any migration. If A is not
  merged, do not migrate on top of `main`: ask. If two heads appear, stop and ask.
- Reuse A's LLM wrapper (`backend/services/chat/llm/`) once merged; never build a second one.
- Fetch at the start of each session; rebase onto `origin/main` often. A is
  expected to merge first. Toshimah decides the merge order.
- Do not touch the browser-save or date bugs without approval.
- End of session: update sections 4 and 5, commit, push.
