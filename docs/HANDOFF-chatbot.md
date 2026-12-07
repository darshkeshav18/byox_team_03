# MoneyWise chatbot handoff

- Branch: `chatbot-backend`, based on `origin/main` at `3914e8d`.
- Last implementation commit: `0df8fde` (admin UI). The handoff commit is the branch tip after this update. Run `git rev-parse HEAD` for its exact SHA.
- Latest Alembic revision: `0002_chat_usage` on this branch, based on `0001_initial`. Check origin again before adding a migration.

## Done

- Admin-only chat endpoint and capability, with database authorization on every request.
- Keyless fake provider, database-backed usage reservations, and read-only spending, budget, subscription, comparison, and goal answers.
- Admin UI with device consent and retry feedback, plus the existing guest card and non-admin preview.

## Next

- Fetch and read this handoff and Workstream B's handoff when resuming.
- Stage 1 is ready for owner review on `ledger-save-fix` at `5986533`. Baseline-to-`0002_ledger_save` upgrade, downgrade, and schema parity passed on isolated SQLite. Pytest passed 38 tests, Vitest passed 21, and the frontend build passed. Stage 2 waits for Samhita to confirm Stage 1 is on main.
- Assume `0002_chat_usage` is unapplied until Samhita confirms. Once she approves the head order, the planned chain is `0001_initial` → `0002_ledger_save` → `0003_chat_usage`. No chatbot migration changes have been made.
- Stage 2 targets Gemini and hybrid retrieval with explicit consent and the owner-controlled public rollout gate. Stop for review after 2b (usage and provider), before retrieval. Stop again after 2c (retrieval), before wiring the final chat flow.
- The help drafts below are approved. TC-03 remains open where the ledger lacks reliable merchant evidence. TC-05 and TC-22 are deferred. Audit and investment tools are outside scope.
- The browser-save fix awaits merge. The UTC capture date limitation remains tracked in `docs/DECISIONS.md`.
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
