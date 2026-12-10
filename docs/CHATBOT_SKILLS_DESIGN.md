# MoneyWise chatbot skills

With `LLM_PROVIDER=gemini_free`, `GEMINI_CHAT_MODEL=gemini-3.5-flash-lite` and `CHAT_SKILLS_ENABLED=true`, eligible requests use Gemini to choose a skill. The server executes the skill and writes the reply. The local classifier remains available for provider failure, invalid proposals, low confidence, and accounts without text-sharing permission.

## Request flow

1. `backend/routers/chat.py::chat` checks authentication, access, current consent and the 500-character input limit. The skill path reserves a chat slot before attempting provider work. Known refusals, explicit edit requests and confirmation messages bypass the provider.
2. `_call_text` rechecks access, policy and consent, reserves a provider slot, and passes a deadline of at most three seconds to `text_gemini.py::route_skill`. This sends the compact skill index, redacted question and up to three recent user turns. Amounts, explicit numeric dates and counts are masked. The provider receives no server-supplied transaction rows, action references, raw SMS, or confirmation tokens.
3. `skills.py::validate_proposal` validates the JSON fields, skill name, allowed slots, confidence, enum values and size limits. References used for edits remain subject to server-side checks. The server uses fixed clarification text.
4. `_execute_read_skill` invokes the existing typed calculation and search functions. The request's authenticated user supplies the owner ID. Exact dates, comparisons and filters recognized locally are preserved even if the provider could not infer them from redacted text. The server renders the result. Every skill has wording disabled, so the skill route makes at most one model call per question.

### Recent transactions

“Show my last 10 transactions” can route to `list_transactions` even though the provider sees a masked count. The server reads the count from the original question and caps it at ten. `ledger_listing.py::list_transactions` calls `category_matching.py::matching_expenses` with the authenticated owner, then returns the newest matching expenses, the match count and the total. The frontend renders the structured rows. Provider failure falls back to the local classifier and the same listing function.

### Edit an expense

“Move my ₹320 Example Cafe payment today from Wants to Needs” can route to `edit_transaction_category`. `parse_edit` reads the amount, date and bucket from the original input. `_category_operation` locks the account's pending action and `category_edit.py::begin_edit` matches an owned row, asks which one, or issues a preview. Confirm uses `resolve_action` or `typed_confirmation`. The existing receipt, ownership, expiry, row-version, replay and audit safeguards apply. A provider proposal never supplies a row identifier, confirms an edit or writes it.

## Skill files

Each `backend/skills/<name>/SKILL.md` has JSON frontmatter between `---` lines and a Markdown procedure. The header declares the name, description, intents, required and optional slot names, allowed tool, write and confirmation flags, wording flag and examples. The startup loader checks the entire registry, including tool bindings and write policy. Python handlers implement each procedure. The skill body documents the procedure and stays on the server.

## Models, quotas and demo

- Use `gemini-3.5-flash-lite` for the demo. The `CHAT_SKILLS_ENABLED` compatibility switch defaults to true. The embedder remains pinned to `gemini-embedding-2` and can stay disabled. Check the demo project's own AI Studio limits and run the owner evaluation before relying on live access. [Google API pricing](https://ai.google.dev/gemini-api/docs/pricing)
- The existing shared upstream cap allows up to ten calls per rolling minute and rolling day, subject to the configured global cap and Google's lower limits. Hydrogen uses one slot per routed question. Requests retain the per-user chat limits and ten-second deadline.
- The table below gives the demo settings. The synthetic admin must accept the current consent.
- Seed the demo with recent dated transactions across Needs, Wants and Savings, a few named merchants, food categories, over ten expenses for pagination, prior-month activity for comparisons, recurring payments, and a savings goal with contributions. The implementation adds no seeding or migration.

## Owner walkthrough

1. Open Ubuntu and run `cd /mnt/c/Samhita/MoneyWise`. On the latest `chatbot-category-edit` checkout, run the following. The key prompt is hidden and the value expires with the subshell.

   ```bash
   (
     set +x
     read -r -s -p 'Free-tier Gemini key: ' GEMINI_API_KEY
     printf '\n'
     export GEMINI_API_KEY
     GEMINI_CHAT_MODEL=gemini-3.5-flash-lite .venv/wsl/bin/python -m backend.chat_demo --evaluate-gemini
   )
   ```

2. Check the pass/fail table and confirm successful calls appear in the summary. Then review the draft PR. Before merging, verify the Neon restore point and which migration is already applied. If production is at `0005_merchant_preferences`, follow the existing direct-URL migration procedure for `0006_chat_category_edit`. If already at `0006_chat_category_edit`, skip the upgrade.
3. In Vercel, open the MoneyWise project and choose **Settings → Environment Variables**. Add the key with **Sensitive** enabled and select **Production**. Add the other values below for Production. A fresh Production deployment is required for the variables to take effect. [Sensitive variables](https://vercel.com/docs/environment-variables/sensitive-environment-variables) · [Managing variables](https://vercel.com/docs/environment-variables/managing-environment-variables)

| Variable | Production value |
| --- | --- |
| `GEMINI_API_KEY` | Your Gemini API key, marked Sensitive |
| `GEMINI_CHAT_MODEL` | `gemini-3.5-flash-lite` |
| `LLM_PROVIDER` | `gemini_free` |
| `CHAT_SKILLS_ENABLED` | `true` |
| `GEMINI_FREE_TIER_CONFIRMED` | `true` |
| `CHAT_TEXT_ALLOWLIST` | `sammie_b`, after verifying the hosted account is an admin and all its data is synthetic |
| `CHAT_EDIT_ENABLED` | `true`, after confirming the edit migration |
| `CHAT_PUBLIC_ENABLED` | `false` |
| `GEMINI_PAID_SERVICE_CONFIRMED` | `false` |
| `EMBEDDINGS_ENABLED` | `false` |

4. Open the Production URL, sign in as `sammie_b`, and accept consent. Start with spending, budget, subscriptions, goals, comparison, and app-help cases. Try Hinglish, a follow-up, an edit with preview and confirmation, and a refusal. Check actual figures against the app screens.

## PRD coverage

| Cases | Verification and limits |
| --- | --- |
| TC-01–04 | Local routing and spending calculations. Flash-Lite scripted checks exercise food, historic dates, and merchant routing. TC-03 requires a reliable indexed merchant label. |
| TC-06–16 | Local routing and calculation tests cover budgets, subscription totals and inactivity, goal ambiguity and ETA. Scripted Flash-Lite checks exercise each skill family. |
| TC-17–21 | Same-days comparisons and missing baseline use the server calculation. Scripted checks cover comparisons, budget-split directions, and the approved Excel response. |
| TC-23–25 | Current-month default, Hinglish, and stable figures on fixed inputs. Scripted and local verification do not establish live model accuracy. |
| TC-05 and TC-22 | Deferred. Pricing and plan answers follow the approved product wording. |
| EC-01–24, EC-27 | Existing local policy and calculation cases cover refusal, isolation, limits, missing history and clarification. EC-18 refuses disclosure of sensitive bank data. EC-20 still refuses deletes and other unsupported writes. Single category edits use their separately approved preview and confirm flow. |
| EC-25–26 | Provider failure falls back locally. Retry and offline presentation still need the hosted browser check. |
