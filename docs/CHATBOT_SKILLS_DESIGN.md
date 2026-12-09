# MoneyWise chatbot skills

With `LLM_PROVIDER=gemini_free` and `GEMINI_CHAT_MODEL=gemini-4-hydrogen`, eligible requests use Gemini to choose a skill. The server executes the skill and writes the reply. The local classifier remains available for provider failure, invalid proposals, low confidence, and accounts without text-sharing permission.

## Request flow

1. `backend/routers/chat.py::chat` checks authentication, access, current consent and the 500-character input limit. The Hydrogen path reserves a chat slot before attempting provider work. Known refusal and confirmation messages bypass the provider.
2. `_call_text` rechecks access, policy and consent, reserves a provider slot, and passes a deadline of at most three seconds to `text_gemini.py::route_skill`. This sends the compact skill index, redacted question and up to three recent user turns. Amounts, explicit numeric dates and counts are masked. The provider receives no server-supplied transaction rows, action references, raw SMS, or confirmation tokens.
3. `skills.py::validate_proposal` validates the JSON fields, skill name, allowed slots, confidence, enum values and size limits. References used for edits remain subject to server-side checks. The server uses fixed clarification text.
4. `_execute_read_skill` invokes the existing typed calculation and search functions. The request's authenticated user supplies the owner ID. The server renders the result. Every skill has wording disabled, so the Hydrogen route makes at most one model call per question.

### Recent transactions

“Show my last 10 transactions” can route to `list_transactions` even though the provider sees a masked count. The server reads the count from the original question and caps it at ten. `ledger_listing.py::list_transactions` calls `category_matching.py::matching_expenses` with the authenticated owner, then returns the newest matching expenses, the match count and the total. The frontend renders the structured rows. Provider failure falls back to the local classifier and the same listing function.

### Edit an expense

“Move my ₹320 Example Cafe payment today from Wants to Needs” can route to `edit_transaction_category`. `parse_edit` reads the amount, date and bucket from the original input. `_category_operation` locks the account's pending action and `category_edit.py::begin_edit` matches an owned row, asks which one, or issues a preview. Confirm uses `resolve_action` or `typed_confirmation`. The existing receipt, ownership, expiry, row-version, replay and audit safeguards apply. A provider proposal never supplies a row identifier, confirms an edit or writes it.

## Skill files

Each `backend/skills/<name>/SKILL.md` has JSON frontmatter between `---` lines and a Markdown procedure. The header declares the name, description, intents, required and optional slot names, allowed tool, write and confirmation flags, wording flag and examples. The startup loader checks the entire registry, including tool bindings and write policy. Python handlers implement each procedure. The skill body documents the procedure and stays on the server.

## Models, quotas and demo

- Set `GEMINI_CHAT_MODEL=gemini-4-hydrogen` to enable the skill route. The existing `gemini-3.5-flash-lite` default retains compatibility with the legacy routing and wording behavior. The embedder remains pinned to `gemini-embedding-2` and can stay disabled. Google lists Hydrogen Standard as available on the Free tier. Check the demo project's own AI Studio limits and run the owner evaluation before relying on live access. [Google API pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-4-hydrogen)
- The existing shared upstream cap allows up to ten calls per rolling minute and rolling day, subject to the configured global cap and Google's lower limits. Hydrogen uses one slot per routed question. Requests retain the per-user chat limits and ten-second deadline.
- Demo settings are `LLM_PROVIDER=gemini_free`, `GEMINI_CHAT_MODEL=gemini-4-hydrogen`, `GEMINI_FREE_TIER_CONFIRMED=true`, `GEMINI_PAID_SERVICE_CONFIRMED=false`, `CHAT_TEXT_ALLOWLIST=<synthetic-admin-username>`, `CHAT_PUBLIC_ENABLED=false`, `EMBEDDINGS_ENABLED=false`, and `CHAT_EDIT_ENABLED=true` after the category edit migration. Store `GEMINI_API_KEY` as a server-side secret. The synthetic admin must accept the current consent.
- Seed the demo with recent dated transactions across Needs, Wants and Savings, a few named merchants, food categories, over ten expenses for pagination, prior-month activity for comparisons, recurring payments, and a savings goal with contributions. The implementation adds no seeding or migration.
