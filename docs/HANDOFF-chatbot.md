# MoneyWise chatbot handoff

- Branch: `chatbot-backend`, with `origin/main` integrated at `6c8cf7c`.
- Last implementation commit: `90b25be` (revised free-tier Stage 2b). Run `git rev-parse HEAD` for the current tip.
- Latest Alembic revision: `0003_chat_usage`, after `0002_ledger_save` and `0001_initial`. Check origin again before adding a migration.

## Done

- Admin-only chat endpoint and capability, with database authorization on every request.
- Keyless fake provider, database-backed usage reservations, and read-only spending, budget, subscription, comparison, and goal answers.
- Admin UI with device consent and retry feedback, plus the existing guest card and non-admin preview.
- Stage 1 is merged. The owner confirmed that the old chat revision was unapplied and approved the new order.
- Stage 2a/2b add the public rollout switch, 18+ consent and revocation, atomic usage reservations, and a free Gemini Flash-Lite route that accepts only fixed generic labels. The paid Gemini and embedding adapters and the fakes remain available. Tests use mocked Gemini payloads and isolated SQLite.

## Next

- Fetch and read this handoff and Workstream B's handoff when resuming.
- Paused at the revised Stage 2b checkpoint. Wait for Samhita's approval before starting retrieval. Stop again after 2c, before wiring the final chat flow.
- Stage 2c will add private keyword search, approved help, indexing jobs, derived-record cleanup, and pooled Neon isolation checks. Hosted embeddings and vector search are deferred. Keep `CHAT_PUBLIC_ENABLED` off until launch approval.
- When authorized for a provider smoke test, use synthetic data and a key from a Google project verified as Free Tier with Cloud Billing disabled. Set `LLM_PROVIDER=gemini_free`, `GEMINI_FREE_TIER_CONFIRMED=true`, and `GEMINI_PAID_SERVICE_CONFIRMED=false`. The overall limit defaults to 10 calls per rolling 24 hours and should be checked against the project quota.
- The help drafts below are approved. TC-03 remains open where the ledger lacks reliable merchant evidence. TC-05 and TC-22 are deferred. Audit and investment tools are outside scope.
- The UTC capture date limitation remains tracked in `docs/DECISIONS.md`.
- Deployment and merge are owner actions. Provider evaluation uses synthetic data only.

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
