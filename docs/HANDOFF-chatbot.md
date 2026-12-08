# MoneyWise chatbot handoff

- Branch: `chatbot-backend`, with `origin/main` integrated at `6c8cf7c`.
- Last implementation commit: `774e788` (chat retrieval and automatic catch-up). Run `git rev-parse HEAD` for the current tip.
- Latest Alembic revision: `0004_chat_keyword_search`, after `0003_chat_usage`, `0002_ledger_save`, and `0001_initial`. Check origin again before adding a migration.

## Done

- Admin-only chat endpoint and capability, with database authorization on every request.
- Keyless fake provider, database-backed usage reservations, and read-only spending, budget, subscription, comparison, and goal answers.
- Admin UI with device consent and retry feedback, plus the existing guest card and non-admin preview.
- Stage 1 is merged. The owner confirmed that the old chat revision was unapplied and approved the new order.
- Stage 2a/2b add the public rollout switch, 18+ consent and revocation, atomic usage reservations, and a free Gemini Flash-Lite route that accepts only fixed generic labels. The paid Gemini and embedding adapters and the fakes remain available. Tests use mocked Gemini payloads and isolated SQLite.
- Stage 2c adds consent-bound ledger keyword search, a 50-row reconciliation endpoint, and versioned approved help. SQLite and disposable PostgreSQL 16 passed lifecycle and cross-account isolation tests. Full suite: 79 pytest tests, 23 Vitest tests, and frontend build.
- Free-mode chat now uses approved help and exact merchant totals across all current indexed matches. Signed-in consenting browsers reconcile the index while visible and online. Full suite: 81 pytest tests including local PostgreSQL, 26 Vitest tests, and a successful frontend build.

## Next

- Fetch and read this handoff and Workstream B's handoff when resuming.
- Owner-run checks remain for pooled Neon, a live free-tier Gemini call with synthetic data, and signed-in web and APK behavior. Keep public access off until those checks pass and launch is approved. Hosted embeddings and vector search remain deferred.
- To try the new chat behavior, use a synthetic admin account, opt in, and add a manual transaction whose note is `Merchant: Example Cafe`. Let the index catch up, then ask “How much did I spend at Example Cafe this month?” or “Can I export to Excel?” No retrieval content goes to Gemini.
- To smoke-test search locally with a synthetic account and `LLM_PROVIDER=gemini_free`, obtain a receipt with `PUT /api/chat/consent`. Send it as `consentReceipt` to `POST /api/chat/search/index` until `pending` is false. Then call `POST /api/chat/search` with the receipt, `corpus` of `ledger` or `help`, and a `query`. Check that another account's receipt is rejected, an edited row is hidden before reconciliation, and consent withdrawal clears derived data. Use the app's pooled URL for requests and the direct URL for `alembic upgrade 0004_chat_keyword_search` on that disposable database only.
- When authorized for a provider smoke test, use synthetic data and a key from a Google project verified as Free Tier with Cloud Billing disabled. Set `LLM_PROVIDER=gemini_free`, `GEMINI_FREE_TIER_CONFIRMED=true`, and `GEMINI_PAID_SERVICE_CONFIRMED=false`. The overall limit defaults to 10 calls per rolling 24 hours and should be checked against the project quota.
- The help drafts below are approved. TC-03 remains open where the ledger lacks reliable merchant evidence. TC-05 and TC-22 are deferred. Audit and investment tools are outside scope.
- The UTC capture date limitation remains tracked in `docs/DECISIONS.md`.
- Deployment and merge are owner actions. Provider evaluation uses synthetic data only.

## Open the working local demo

Build the frontend from the repository root. Force a same-origin API URL so this browser only talks to the local backend.

```powershell
$env:VITE_API_BASE_URL = '/'
npm.cmd --prefix frontend run build
wsl.exe -d Ubuntu
```

In Ubuntu, use the existing WSL virtual environment.

```bash
cd /mnt/c/Samhita/MoneyWise
.venv/wsl/bin/python -m backend.chat_demo
```

Open http://localhost:8765/ and sign in to the disposable account printed in the terminal. Open **AI Assistant**, complete the consent prompt, then ask “How much did I spend at Example Cafe this month?” The seeded answer is ₹500 across two payments. “Compare my spending at Example Cafe this month and last month” uses a synthetic ₹300 prior-month total. “Can I export to Excel?” uses approved help.

The launcher binds to localhost, builds a temporary SQLite database, applies the current migrations only there, and clears the database when the server exits normally. Every launch gets a fresh demo account, ledger, and JWT signing key. The demo uses free-mode local answers with hosted calls disabled. No Google key or billing is needed. Signed-in Vercel and physical APK verification remain owner-run rollout checks.

The demo also includes subscription and savings-goal data. Ask “Show my recurring payments” or “When will I reach my Emergency Fund goal at this pace?” The free-tier path understands supported phrases through MoneyWise's own router. It uses Gemini only for generic task labels when a verified free-tier key is configured.

## Release order

1. Confirm a restorable backup on the intended Neon database. Verify its revision with `python -m alembic current` using `DATABASE_URL_UNPOOLED` set to the direct URL. From `0002_ledger_save`, `python -m alembic upgrade 0004_chat_keyword_search` applies both chatbot revisions. Check the resulting revision before deploying the chatbot code.
2. Configure the Vercel backend with its pooled URL and `LLM_PROVIDER=gemini_free`. Use an API key from a verified Free Tier Google project with billing disabled for an optional hosted routing test. Keep the paid-service confirmation off and public access off for the admin smoke.
3. Once the database and configuration are ready, integrate this branch into `main` and verify the Vercel build. Test the signed-in admin in the website and physical APK. The installed APK must point at the deployed MoneyWise site. Turn public chat on after the device and privacy checks.

## Verification commands

Run from the repository root. The pytest migration test creates its own temporary SQLite database. There is no need to run Alembic against a real database.

```text
python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run build
```

For this Windows machine, the Python suite ran through Ubuntu WSL because Windows Application Control blocked native dependencies. The local WSL virtual environment is under the ignored `.venv/wsl` directory. Use `npm.cmd` in PowerShell if its execution policy blocks `npm.ps1`.

## Approved help content

| Question | Draft answer |
|---|---|
| How do I change my budget split? | Open **Settings → Modify Budget Parameters**. Adjust Needs, Wants, and Savings, then select **Save Split Allocations**. |
| Where can I see my available balance? | Open **Dashboard → Available Balance**. Tap the eye icon on the card to show or hide the amount. |
| How do I categorize a captured payment? | Open **Dashboard → Uncategorized Spend** when the alert appears. Select the transaction and assign its category. |
| How do I add money toward a savings goal? | Open **Savings Goals**, find the goal, and select **Add Extra Saving**. Enter the amount and confirm. |
| How do I mark a subscription as used? | Open **Subscriptions**, find the subscription, and select **Mark Used Today**. |
| Where are my reports? | Open **Monthly Audit**, then choose **Export PDF** or **Export PPTX** for PowerPoint. |
| Can I export to Excel? | Excel export isn't available. Open **Monthly Audit** for PDF and PowerPoint reports. |
| What plans are available? | Plans and pricing aren't final yet. |
