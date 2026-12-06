# MoneyWise chatbot handoff

- Branch: `chatbot-backend`, based on `origin/main` at `3914e8d`.
- Last implementation commit: `0df8fde` (admin UI). The handoff commit is the branch tip after this update. Run `git rev-parse HEAD` for its exact SHA.
- Latest Alembic revision: `0002_chat_usage` on this branch, based on `0001_initial`. Check origin again before adding a migration.

## Done

- Admin-only chat endpoint and capability, with database authorization on every request.
- Keyless fake provider, database-backed usage reservations, and read-only spending, budget, subscription, comparison, and goal answers.
- Admin UI with device consent and retry feedback, plus the existing guest card and non-admin preview.

## Next

- Fetch and read this handoff when resuming. Review the help entries below before enabling them. Then run a local admin browser demo with synthetic data and `LLM_PROVIDER=fake`.
- Keep the full help responses pending review. TC-03 is open because ledger rows lack a reliable merchant field. TC-05 and TC-22 are deferred. Audit and investment tools are outside the demo.
- UTC capture dates and destructive browser ledger saves remain as tracked limitations in `docs/DECISIONS.md`. The browser-save fix is the next separate task when requested.
- Deployment and merge require Samhita's approval. A real provider and key are outside this branch's demo scope.

## Verification commands

Run from the repository root. The pytest migration test creates its own temporary SQLite database. There is no need to run Alembic against a real database.

```text
python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run build
```

For this Windows machine, the Python suite ran through Ubuntu WSL because Windows Application Control blocked native dependencies. The local WSL virtual environment is under the ignored `.venv/wsl` directory. Use `npm.cmd` in PowerShell if its execution policy blocks `npm.ps1`.

## Help draft for approval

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
