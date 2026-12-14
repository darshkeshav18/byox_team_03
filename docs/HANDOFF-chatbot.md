# MoneyWise chatbot handoff

- Branch: `chatbot-category-edit`, based on `origin/main` at `f0ed080`. Stage 2 is already merged.
- Feature commit: `38abc1e`. Latest regression commit: `a8da7f6`. Run `git rev-parse HEAD` for the branch tip.
- Latest Alembic revision: `0006_chat_category_edit`, after `0005_merchant_preferences`. Its upgrade and downgrade use disposable test databases.

## Category edits through chat

### Understanding follow-up in draft PR #5

Restart the disposable demo on port 8776 after building the frontend:

```bash
cd /mnt/c/Samhita/MoneyWise
.venv/wsl/bin/python -m backend.chat_demo --understanding-demo --port 8776
```

Use `moneywise_demo` and the password printed by the demo. This flag enables editing for the synthetic admin and seeds Swiggy and Netflix expenses without contacting Gemini. After consent, try these in order without confirming either reverse preview:

1. “Move my ₹320 Example Cafe payment today from Wants to Needs” and confirm it.
2. “can you change the 320 transactions thats a need to a want”
3. “change the 320 example cafe payment today from need to a wan”
4. To exercise a genuinely missing bucket, say “change the 320 example cafe payment today from need” and then “wants”.
5. “get me todays ledger” and “show me todays spends”.

For ambiguity, try “mark the swiggy one as savings” and choose “the second one”. For a topic switch, change the subject before typing yes. The archived reply cannot confirm an edit.

Re-run the benchmark with `.venv/wsl/bin/python -m backend.evaluate_chat_understanding --baseline`. Held-out intent accuracy increased from 108/144 to 135/144, and slot accuracy from 43/100 to 100/100. The remaining held-out mistakes were a top-category clarification, a comparison interpreted as a spending total, and one greeting variant, counted across their variants. No held-out edit preview had a wrong labelled slot. These are synthetic results.

The feature is off by default. Keep `CHAT_PUBLIC_ENABLED=false` for admin-only access and set `CHAT_EDIT_ENABLED=true` only in the environment being tested. For local answers use `LLM_PROVIDER=gemini_free` with no Gemini key. The edit itself always uses the local parser.

After building the frontend as below, start the disposable demo in WSL.

```bash
cd /mnt/c/Samhita/MoneyWise
CHAT_EDIT_ENABLED=true .venv/wsl/bin/python -m backend.chat_demo --port 8776
```

Open localhost on port 8776, sign in with the synthetic credentials printed by the demo, and consent in AI Assistant. Ask “Move my ₹320 Example Cafe payment today from Wants to Needs.” Check the merchant, date, amount, and the default subcategory in the preview. Select **Confirm change** or type **yes** while the preview is the last assistant message. Check the ledger and budget after confirmation. Ask again using the target bucket to test the no-op, or use the ₹180 expense to test Cancel.

For a later owner-approved rollout, use a backup or restore point and the direct Neon URL. In WSL on the revision-containing checkout, read it into the environment without echoing it. Check that `current` is the intended database and at `0005_merchant_preferences` before running the upgrade.

```bash
(
  set +x
  set -e
  read -r -s -p 'Direct Neon URL: ' DATABASE_URL_UNPOOLED
  printf '\n'
  export DATABASE_URL_UNPOOLED
  .venv/wsl/bin/python -m alembic current
  read -r -p 'If the intended direct database is at 0005_merchant_preferences, type upgrade: ' confirm
  [ "$confirm" = upgrade ]
  .venv/wsl/bin/python -m alembic upgrade 0006_chat_category_edit
  .venv/wsl/bin/python -m alembic current
)
```

Verification passed with 295 pytest tests, two skipped PostgreSQL-only tests, 44 Vitest tests, and a frontend build. The local Docker engine was unavailable. The feature stays off until the database and owner review are ready. Gemini model pins default to `gemini-3.5-flash-lite` and `gemini-embedding-2`. Startup accepts only these vetted IDs. REST thinking values are uppercase, and the transport classifies failures without logging the key or payload. No live Gemini call is required to review the category feature.

## Stage 2 review

The owner confirmed Stage 1 was deployed and checked. Workstream B merged separately. Its merchant-preference revision follows the existing chat revision. The current production database head after Workstream B was not verified.

The guarded text path uses `LLM_PROVIDER=gemini_free`. For an unpaid synthetic environment only, use `GEMINI_FREE_TIER_CONFIRMED=true`, `GEMINI_PAID_SERVICE_CONFIRMED=false`, `CHAT_TEXT_ALLOWLIST=sammie_b`, `CHAT_PUBLIC_ENABLED=false`, and `EMBEDDINGS_ENABLED=false`. Set the key privately in the environment. The listed user must be an admin with synthetic data and must accept the updated consent. Old consent cannot grant text sharing. Paid confirmation is an owner attestation and stays off until billing and instructor approval.

For a disposable local evaluation with separate seeded data, run this in WSL from the repo root. The script does not use the production account or database. It runs ten synthetic scenarios.

```bash
(
  set +x
  read -r -s -p 'Free-tier Gemini key: ' GEMINI_API_KEY
  printf '\n'
  export GEMINI_API_KEY
  .venv/wsl/bin/python -m backend.chat_demo --evaluate-gemini
)
```

The owner reported Gemini 3.5 Flash-Lite limits of 15 RPM, 250,000 TPM and 500 RPD. The app reserves each call and caps the shared Gemini budget at 10 calls per rolling day. The local suite passed 224 pytest tests, with two PostgreSQL-only cases skipped. All 42 Vitest tests passed. The build passed with a bundle-size warning. Live Gemini evaluation and owner review remain before rollout. No merge or deployment was performed.

## Budget follow-up retest

Restart the local demo from this branch. Sign in as the seeded `moneywise_demo` admin. Ask “Tell me about my spending”, “tell me about my budget”, “how much money can i spend this month?”, then “no how much money left to spend this month??”. The last two prompts ask which budget to check. Reply “Wants”. The answer starts with “₹8,500 left in your Wants budget this month”. Ask “And how much money do I have left to spend?” to check that a clearly selected bucket carries into the next turn.

Latest verification: 269 pytest tests passed, two PostgreSQL-only tests skipped, 42 Vitest tests passed, and the frontend build passed with a bundle-size warning. The ten synthetic scenarios passed with mocked Gemini. The backend reported `0005_merchant_preferences` as the only Alembic head. The new chat limit was tested at requests 30 and 31. Live Gemini remains an owner check.

The Stage 2 PR targets `main`, which already includes Workstream B's capture, categorization, and merchant reference fix. The owner reviews and merges. Before the combined release, confirm that Vercel serves the merged commit and that production Neon is at `0005_merchant_preferences` for remembered merchant categories. Follow the Android release steps in [README.md](../README.md) after the web and device smoke tests.

### Intent classification demo

Ask “Do I have any headroom left in my budget?” and reply “Wants”. The demo returns ₹8,500 left. Say “Actually, Needs?” to switch to ₹15,000 left, or “Aur kitna paisa bacha?” to carry that bucket forward. To see a topic change, ask “What bills am I still paying every month?” The demo reports ₹318. In a separate sequence, ask “How much did Example Cafe cost me this month?” and “Actually, yesterday?” to correct the period while retaining the merchant. Let the index catch up first. The demo allows 30 messages per rolling minute and 30 per account per IST day. Gemini calls have a separate shared allowance.

The normal browser demo runs with Gemini off. To test the optional hosted classifier in the browser with the same disposable synthetic ledger, use the silent environment-key block above and replace the final command with `.venv/wsl/bin/python -m backend.chat_demo --gemini-browser --port 8773`. Open localhost on that port, use the seeded admin and accept the synthetic consent. A prompt such as “What keeps coming out automatically?” exercises the hosted fallback. The key stays in the shell, and only the seeded synthetic account is allowlisted.

| PRD area | Local verification |
|---|---|
| Spending, TC-01–04 | Food totals, Food as a combined top category, exact indexed merchant matching, and no history. TC-03 requires a reliable merchant label. |
| Budget, subscriptions, and goals, TC-06–16 | Calculations, budget pace, missing setup, unused subscriptions, goal ETA and clarification. The exact budget correction exchange is covered through the signed-in chat API with Gemini off. |
| Comparisons and help, TC-17–21 | Same-days periods and missing baseline. Approved Settings and Monthly Audit paths were exercised through chat. |
| Clarification, language, and accuracy, TC-23–25 | Current month default, a ₹6,200 Hinglish fixture and five identical answers on fixed data. Arbitrary paraphrases and full conversational memory are outside this verification. |
| Deferred | TC-05 and TC-22, pending product decisions about pricing and plans. |
| Edge cases | Local tests cover off-topic and sensitive prompts, payment and edit refusals, missing data, quote injection, account isolation, and provider fallback. Browser offline and retry presentation (EC-25 and EC-26) still need a manual UI check. EC-18 refuses disclosure without returning account digits. |

The routing regression suite exercises the literal wording of all 23 in-scope TC cases with Gemini off. Separate fixtures assert amounts and other answer details. The TC-03 API test uses “How much did I spend on Swiggy?” and verifies the current-month default and exclusion of another account's matching rows. Live Gemini and unseen paraphrases still need their own evaluation.

## Done

- Admin-only chat endpoint and capability, with database authorization on every request.
- Keyless fake provider, database-backed usage reservations, and read-only spending, budget, subscription, comparison, and goal answers.
- Admin UI with device consent and retry feedback, plus the existing guest card and non-admin preview.
- The ledger-save fix and the initial admin-only chatbot are merged. The owner completed the initial rollout. The owner confirmed that the old chat revision was unapplied and approved the new order.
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

## Release order used for Stage 1

1. In Neon, verify that the production branch has a restorable backup or restore point. Record the branch, database, and restore time in IST. In Vercel, record the current production deployment and commit so you can roll back to them. Pause if the backup or restore point is unavailable.
2. In WSL, run this block yourself. In Neon, select the production branch and database, turn connection pooling off in the connection dialog, and paste the direct connection URL at the silent prompt. Check that the first output says `0002_ledger_save` before typing `upgrade`. Check that the final output says `0004_chat_keyword_search (head)` before continuing. If either check differs or a command fails, stop and retain the output with credentials removed.

   ```bash
   (
     set +x
     set -e
     cd /mnt/c/Samhita/MoneyWise
     git fetch origin
     git switch chatbot-backend
     git merge --ff-only origin/chatbot-backend
     read -r -s -p 'Production Neon direct URL: ' DATABASE_URL_UNPOOLED
     printf '\n'
     case "$DATABASE_URL_UNPOOLED" in
       postgresql://*|postgres://*|postgresql+psycopg://*) ;;
       *) printf 'Expected a PostgreSQL URL. Stopping.\n'; exit 1 ;;
     esac
     case "${DATABASE_URL_UNPOOLED#*://}" in
       *-pooler.*) printf 'Use the direct Neon URL. Stopping.\n'; exit 1 ;;
     esac
     export DATABASE_URL_UNPOOLED
     .venv/wsl/bin/python -m alembic current
     read -r -p 'If the revision is 0002_ledger_save, type upgrade: ' confirm
     [ "$confirm" = upgrade ] || exit 1
     .venv/wsl/bin/python -m alembic upgrade 0004_chat_keyword_search
     .venv/wsl/bin/python -m alembic current
   )
   ```

3. In Vercel → Project → Settings → Environment Variables, set these for **Production**. Leave the existing pooled database connection in place. Leave `GEMINI_API_KEY` and `GEMINI_FREE_TIER_CONFIRMED` unset in Production, including any shared variables linked to this project.

   ```dotenv
   LLM_PROVIDER=gemini_free
   CHAT_PUBLIC_ENABLED=false
   EMBEDDINGS_ENABLED=false
   GEMINI_PAID_SERVICE_CONFIRMED=false
   ```

4. Merge the `chatbot-backend` → `main` pull request in GitHub. Record the resulting commit on `main`.
5. In Vercel → Deployments, confirm the **Production** deployment is Ready, is serving the production domain, and shows the resulting commit from step 4. Use the production URL for the smoke checks.
6. Sign in on the website with a synthetic admin account. Open **AI Assistant**, check the 18+ box and opt in. Ask “Can I export to Excel?” and check the answer points to Monthly Audit for PDF and PowerPoint. Add a synthetic debit in the current month with note `Merchant: Example Cafe`, leave the app open and online for the index to catch up, then ask “How much did I spend at Example Cafe this month?” Check that the total matches the synthetic entries. Withdraw consent in the assistant and check that chat requires consent again. Repeat on the released APK, then withdraw again. On the website also check that a signed-in non-admin gets the fixed preview reply and a signed-out guest gets the sign-in card.
7. If rollout fails, roll back to the previous successful production deployment in Vercel and check the site serves that deployment. Keep the two additive migrations in place during an app rollback. If there is a database incident requiring a restore, pause writes and review the effects with the team before restoring. A restore to the recorded point can discard later transactions. Keep public access off during rollout and rollback.

The database goes first because the new app reads chat tables when loading eligible accounts. The old app can run with the added tables. The production settings go in before merge so the first new deployment uses admin-only local answers with no Gemini calls.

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

# Flash-Lite skill routing

Set `GEMINI_CHAT_MODEL=gemini-3.5-flash-lite`, `LLM_PROVIDER=gemini_free` and `CHAT_SKILLS_ENABLED=true` for the demo. Follow the Ubuntu evaluation and synthetic-only Vercel setup in [CHATBOT_SKILLS_DESIGN.md](CHATBOT_SKILLS_DESIGN.md). The existing `0006_chat_category_edit` head remains the migration prerequisite for category editing. The owner evaluation defaults to Flash-Lite and stops on provider failure or quota exhaustion.

Local evaluation command in Ubuntu is `.venv/wsl/bin/python -m backend.evaluate_chat_understanding --baseline`. Held-out local intent results were 108/144 before the classifier improvement and 135/144 after. Held-out slot results were 43/100 and 100/100. Flash-Lite accuracy requires a live synthetic run. The previous branch commit was `78e1cac`. Use `git rev-parse --short HEAD` for the current tip. Verification passed with 321 backend tests, two PostgreSQL-only skips, 44 Vitest tests, and a frontend build. Test commands are `.venv/wsl/bin/python -m pytest backend/tests -q` with disposable database URLs, `npm --prefix frontend run test`, and `npm --prefix frontend run build`.

The owner reported ten successful live Flash-Lite calls. The transaction-list expectation counted only the two current-month debits. The seeded all-history list contains five debits. The evaluation now expects all five, and the list falls back to its deterministic handler if the model misroutes an explicit recent-transaction request.
## Text-to-SQL draft

Branch `chatbot-sql-route` starts at the PR #5 merge, `27662d9`. The latest Alembic revision remains `0006_chat_category_edit`. No production migration, role or database changes are included. Workstream B's `demo-production` overlaps configuration, frontend app state and decision notes. Preserve its demo changes if integrating both branches.

The first owner-run SQL evaluation stopped on case 1 with one failed provider call. The response schema now leaves nullable skill names to server validation, the SQL provider call gets up to five seconds within the ten-second deadline, and the evaluator prints a fixed failure category. The cause of the original failure remains unverified. Rerun the synthetic evaluation after pulling this update.

Run `.venv/wsl/bin/python -m pytest backend/tests -q -rs` with disposable database URLs, followed by `npm --prefix frontend run test` and `npm --prefix frontend run build`. The optional PostgreSQL source test and owner-only provider smoke test are in [the SQL design](CHATBOT_SQL_DESIGN.md). Use `git rev-parse --short HEAD` for the current commit.

PR #6 supports `LLM_PROVIDER=hybrid` for synthetic Ollama/Groq routing. Local order is Ollama first. Vercel order is Groq first and a secured HTTPS Ollama endpoint can be configured as the alternate. Both end at the local classifier, and edits keep the existing confirmation path. The shared synthetic query suite and browser demo commands are in [the SQL design](CHATBOT_SQL_DESIGN.md). No migration or production settings change is included.

Local CPU test with `qwen3:1.7b` exposed timeouts and unusable routing proposals. The warmed run had two completed provider calls and stopped with a timeout. The smaller model has not passed the live acceptance check. Groq live comparison still requires the owner's key. The scripted transport, isolation, failover and consent tests are separate from these live checks.

The local demo was verified on port 8778 with the synthetic account. “Sum my debits today” reached the SQL route and the Excel question returned the app help answer. The edit preview was verified without confirming. Full backend run passed 478 tests with three PostgreSQL skips, frontend passed 44 tests and the build, and follow-up SQL/hybrid and category regression suites passed. The demo keeps Ollama on loopback and has no Groq key configured.

The refreshed browser demo is on port 8779. It seeds 60 daily expenses with generic merchants, plus the demo's existing current and prior transactions and goal contributions. Category breakdown and same-days comparison were verified through the running demo. SQL responses now contain the rendered conversational answer only. SQL disclosure, database columns and generic query tables were removed from the API and UI.

The local-only integration branch is `chatbot-integrated-local`, based on the PR #8 merge at `1a32774`. Its latest inherited migration is `0008_bug_reports`. Chat now uses the app's goal card and Health Score calculations, account budget rules, transfer-aware analytics, and the existing Voice Quick-Add modal. Only the exact `moneywise_demo` admin receives an execution trace with provider outcomes and a masked query for completed SQL. The rest of the chat keeps its normal presentation. No production rollout is authorized in this step. The live Ollama and Groq comparison remains a prerequisite for rollout.

The admin trace now shows the income, allocation, net spend, remaining amount and pace inputs for budget answers. Query answers show the validated SQLite statement with values masked. Provider diagnostics distinguish unreachable endpoints, missing Ollama model or endpoint, timeouts, and skipped Groq when no key is configured. An isolated browser fixture verified Ollama connection failure followed by a scripted Groq response and actual SQL execution. Its screenshots represent a controlled test. Live hosted failover requires the owner's free Groq key and a reachable, authenticated Ollama endpoint if that fallback is desired on Vercel. No new migrations are included.
