# MoneyWise chatbot flow

## Plain-language summary

This guide describes the chatbot on `main` at `f0ed080` and the additions in [draft PR #5](https://github.com/darshkeshav18/byox_team_03/pull/5) at `78beaab`. Sections marked **After PR #5** describe the proposed merged behavior. A source-code mode can exist without being enabled in a deployment.

MoneyWise checks who is signed in and whether they can use chat. Guests see a sign-in card. Signed-in non-admins see a fixed preview when public chat is off. Eligible accounts must accept consent before the server answers. The server uses the authenticated account to select records. It calculates the figures and controls which actions can run.

The normal local demo needs no Google key. The label-only Free Gemini path can send a fixed task label to Google to ask whether clarification is needed. The guarded text path can send a redacted question and recent turns to classify unfamiliar wording, then send approved formats and limited context to choose wording. MoneyWise supplies the figures. The legacy paid adapter asks Gemini to select a read-only tool and then writes its own answer. The fake provider supports tests without network calls.

**After PR #5**, more requests are understood locally, including some typos and short follow-ups. A ledger list includes at most ten expenses and the total across all matches. Lists stay on MoneyWise. A category edit also stays local. It shows the exact expense and the proposed change before the user confirms. The server checks the row again, saves the bucket and audit record together, and refreshes the ledger and budget. An expired or changed preview needs a fresh confirmation.

```mermaid
flowchart TD
    A[Chat message] --> B{Signed in and eligible}
    B -->|Guest| C[Sign-in card]
    B -->|Ineligible account| D[Fixed preview]
    B -->|Eligible| E[Check access and consent on server]
    E --> F{Intent and provider mode}
    F -->|Ledger list after PR 5| G[Read owned expenses and total locally]
    F -->|Edit after PR 5| H[Match owned expense and show preview]
    H --> I{Confirm current preview}
    I -->|Valid| J[Versioned write and audit, then refresh]
    I -->|Stale or expired| K[Show fresh preview]
    F -->|Read question| L[Local rules or approved Gemini path]
    L --> M[Run owned read-only tool]
    M --> N[MoneyWise answer or verified template]
```

## Shared entry, access, and consent

The traces name application functions in execution order. Framework internals, SQLAlchemy primitives, and React rendering internals are omitted. A nested call is listed at the point its caller invokes it.

1. **Account load.** [`frontend/src/App.jsx`](../frontend/src/App.jsx) `refreshFromBackend()` → [`frontend/src/lib/api.js`](../frontend/src/lib/api.js) `fetchUserData()` → `requestJson()` → `GET /api/user/data`. [`backend/security.py`](../backend/security.py) `get_current_user()` → `decode_token()` → `_resolve_user_from_payload()` checks the token and reads the current user. [`backend/routers/user_data.py`](../backend/routers/user_data.py) `get_user_data()` calls [`backend/services/chat_access.py`](../backend/services/chat_access.py) `can_use_chat()`, `consent_matches_mode()`, `uses_free_routing()`, and `chat_text_mode()` to populate the chat capability and eligible consent state. The frontend checks `hasChatCapability()` and the saved browser receipt in [`frontend/src/lib/chatClient.js`](../frontend/src/lib/chatClient.js).
2. **Consent.** [`frontend/src/components/ChatTab.jsx`](../frontend/src/components/ChatTab.jsx) shows the mode disclosure and 18+ checkbox. `App.jsx:handleChatConsent()` → `api.js:updateChatConsent()` → `requestJson()` → `PUT /api/chat/consent`. Authentication runs first, then [`backend/routers/chat.py`](../backend/routers/chat.py) `require_chat_access()` → `can_use_chat()` → `grant_consent()`. It checks the adult and acceptance flags, confirms the requested text mode, calls `consent_prefix()`, takes an owner lock through `retrieval.py:lock_search_owner()`, and stores or reuses the account receipt. The browser saves the returned receipt for that account. Withdrawal uses the same client handler and a DELETE request. `revoke_consent()` authenticates the owner, locks and deletes consent, and database cascades remove derived search documents and progress. The client clears local consent and chat messages. A provider request already sent cannot be recalled.
3. **Send.** `ChatTab.jsx:submitMessage()` → `chatClient.js:validateChatInput()` → `App.jsx:handleSendChatMessage()`. For a signed-in ineligible user, this calls `chatClient.js:sendChatMessage()` and displays the fixed preview without a chat API call. For an eligible user, the handler checks local consent, online status, and whether a send is already running. It calls `redactChatText()` on the message and up to six recent turns → `api.js:requestChat()` → `requestJson()` → `POST /api/chat` with a bearer token and the consent receipt. **After PR #5**, only the latest preview reference and clarification context are sent as separate fields. The client keeps locally marked turns and structured transaction rows out of ordinary history.
4. **Server gate.** [`backend/database.py`](../backend/database.py) `get_db()` supplies the session. `security.py:get_current_user()` → `decode_token()` → `_resolve_user_from_payload()` → `chat.py:require_chat_access()` → `chat_access.py:can_use_chat()`. The server derives the owner from the token and checks the current admin flag or `CHAT_PUBLIC_ENABLED`. `chat.py:chat()` gets settings, checks the stored receipt with `consent_matches_mode()`, enforces 500 characters, handles empty input, and resolves today in IST. It starts a 10-second reply deadline.
5. **Limits.** For ordinary requests, mode selection precedes [`backend/services/chat/usage.py`](../backend/services/chat/usage.py) `reserve_slot()`. Reservations are serialized, recheck consent, and enforce defaults of 30 requests per rolling minute and 30 per IST day per account. Fake and legacy paid also use the overall chat cap, default 10 per IST day. Calls under `gemini_free` share a hosted-call ceiling of up to 10 per rolling day and 10 per rolling minute. Paid paths also reserve estimated cost. Empty input and local refusals can return before a reservation. Category actions and lists have their own placement in the sequence below.
6. **Return.** `chat.py:chat()` records ordinary usage status, tools and available usage counts, then returns `reply` and `toolsUsed`. Ordinary replies are capped at 600 characters. `requestJson()` returns the JSON to `handleSendChatMessage()`, which checks the chat session before appending the assistant message. `ChatTab()` renders it. Access or consent failures refresh account state, and timeouts or service failures show the retry state.

## Mode traces

Start each example at step 4 above. Paths shown are the successful ones unless a fallback is named. **After PR #5**, `chat()` first invokes `normalization.py:normalize()` and `classification.py:classify()`; a local list, edit, confirmation or refusal can return before model selection.

### Local-only under `LLM_PROVIDER=gemini_free`

**Question** “How much did I spend on food today?”

1. `chat.py:chat()` → `chat_access.py:uses_free_routing()` → `usage.py:reserve_slot()` → `chat_access.py:chat_text_mode()`. No usable text mode is configured.
2. [`backend/services/chat/chat_logic.py`](../backend/services/chat/chat_logic.py) `redact()` → [`backend/services/chat/demo.py`](../backend/services/chat/demo.py) `demo_reply()`. It uses [`backend/services/chat/intents.py`](../backend/services/chat/intents.py) `normalize_question()`, `budget_intent()`, and `spending_followup()` where applicable, and returns a typed spending request for Food and today. `chat.py:_route_free_chat()` → [`backend/services/chat/llm/free_gemini.py`](../backend/services/chat/llm/free_gemini.py) `generic_task()` finds no applicable hosted label. Even for a label-eligible question, `get_free_router()` returns no adapter without a key and the Free confirmation.
3. `chat()` resolves the allowlisted handler → `user_data.py:get_user_data()` → `serialize_transaction()` for owned rows → `chat_logic.py:spending_answer()` → `date_range()`, `spending()`, and `rupees()`. The calculation uses the authenticated profile and ledger slice and produces a date-bounded total. The server records usage and returns it. **Google receives nothing. MoneyWise writes the answer.**

For an exact merchant question, the free path uses `retrieval.py:merchant_spending()` → `keywords()` → `_current_documents()`, which joins current ledger rows by owner, stable ID, row version and consent. It totals all current exact indexed matches. For app help, `help_content.py:search_help()` → `retrieval.py:keywords()` matches the approved catalog.

### Label-only Free Gemini under `gemini_free`

**Question** “Am I on track this month?”

1. `chat()` → `uses_free_routing()` → `reserve_slot()` → `chat_text_mode()` returns no text mode for this account → `redact()` → `demo_reply()` → `intents.py:budget_intent()` produces a budget pace request.
2. `chat.py:_route_free_chat()` → `free_gemini.py:generic_task()` → `get_free_router()`. This requires a key, `GEMINI_FREE_TIER_CONFIRMED=true`, and paid confirmation off. The router reserves a hosted slot and rechecks consent → `FreeGeminiRouter.should_clarify()` → [`backend/services/chat/gemini_http.py`](../backend/services/chat/gemini_http.py) `gemini_post()`. Google receives the fixed instruction, `budget_pace`, and a response schema permitting that value or `clarify`. The key is sent as an authentication header. No question, history, figures, or rows are included.
3. `should_clarify()` parses and validates the enum. `clarify` selects a server-written prompt. Otherwise `chat()` calls `get_user_data()` → `serialize_transaction()` → `chat_logic.py:budget_answer()` → [`backend/services/budget_503020.py`](../backend/services/budget_503020.py) `compute_dashboard_summary()`. Quota or transport failure falls back to the local answer. **MoneyWise writes the final text.**

### Guarded text under `gemini_free`

**Question** “What keeps coming out automatically?”

1. `chat()` → `uses_free_routing()` → normal `reserve_slot()` → `chat_text_mode()`. Synthetic mode needs the key, Free confirmation, paid confirmation off, and an exact allowlisted username. Paid guarded mode needs the key, paid confirmation, and paid-mode consent. It does not require the synthetic allowlist. `redact()` → `demo_reply()` returns unknown for this example, so the hosted classifier can run. For a locally recognized tool, skip the classifier request.
2. `chat.py:_call_text()` rechecks account access and text mode → `usage.py:reserve_slot()` for the hosted call → rechecks account and receipt → [`backend/services/chat/llm/text_gemini.py`](../backend/services/chat/llm/text_gemini.py) `route_question()` → `outbound_text()` → `chat_logic.py:redact()` → `_request()` → `gemini_post()`. Google receives the redacted question, up to six redacted shortened history turns with roles, fixed routing instructions, and JSON generation settings. No ledger results are attached. `route_question()` validates the returned JSON and allowed arguments. In this example an accepted subscriptions intent returns a read request.
3. `chat()` resolves the allowed tool → `get_user_data()` → `serialize_transaction()` → `chat_logic.py:subscription_answer()` → [`backend/services/subscriptions.py`](../backend/services/subscriptions.py) `merge_subscriptions()` → `rupees()`. It produces an authoritative server answer.
4. For an eligible short answer, `chat()` → `text_gemini.py:wording_formats()` → `chat.py:_call_text()` with the same checks and a separate hosted reservation → `word_answer()` → `outbound_text()` → `redact()` → `_request()` → `gemini_post()`. Google receives the redacted question, tool name, approved formats with placeholders, and an empty snippet list for this example. Approved help or merchant questions can attach at most three approved help answers or redacted merchant labels. Computed finance results and complete ledger rows are absent.
5. `text_gemini.py:verified_reply()` accepts an exact approved format and substitutes the server result. Any other wording falls back to the server answer. **Gemini selects a format. MoneyWise supplies the final facts and text.** Redaction is pattern-based and cannot identify every personal detail someone types.

### Legacy paid `LLM_PROVIDER=gemini`

**Question** “How much did I spend on food today?”

1. `chat()` → `uses_free_routing()` → [`backend/services/chat/llm/factory.py`](../backend/services/chat/llm/factory.py) `get_provider()` requires a key and paid confirmation, and constructs [`backend/services/chat/llm/gemini.py`](../backend/services/chat/llm/gemini.py) `GeminiProvider`. `reserve_slot()` applies the overall and spend limits. `redact()` prepares the current user text and prior turns.
2. `GeminiProvider.complete()` builds function declarations and bounds the serialized request before `gemini_post()`. Google receives redacted role/text history, a fixed instruction including the current IST date, read-only function declarations, and generation settings. It returns candidate parts and usage metadata. The adapter extracts the proposed calls and their arguments. It sends no function result back to Google.
3. `chat()` takes the first tool call, checks the allowlisted name and argument object, converts spending dates, then invokes `get_user_data()` → `serialize_transaction()` → `spending_answer()` → `date_range()`, `spending()`, and `rupees()`. A missing usable tool produces a generic local reply or an error, depending on the failure. **MoneyWise writes the answer. Gemini prose is discarded.** The legacy adapter does not run the merchant keyword tool.

### Fake and unconfigured modes

- **Fake example** “How much did I spend on food today?” `chat()` → `uses_free_routing()` → `factory.py:get_provider()` → [`backend/services/chat/llm/fake.py`](../backend/services/chat/llm/fake.py) `FakeProvider` → `reserve_slot()` → `redact()` → `FakeProvider.complete()`. It takes a scripted response if supplied, otherwise calls the callback to `demo_reply()` on the latest message. For the spending call, `chat()` → `get_user_data()` → `serialize_transaction()` → `spending_answer()` → `date_range()`, `spending()`, and `rupees()`. **Google receives nothing.** The fixture can supply test text, or the server tool writes the answer.
- **Blank or unknown provider** `chat()` → `uses_free_routing()` → `get_provider()` returns no adapter. Ordinary chat returns HTTP 503 after access and consent. **Google receives nothing.** After PR #5, provider-independent local branches can run before this selection.

## Keyword index maintenance

After consent in the free-routing mode, `App.jsx` starts [`frontend/src/lib/chatIndex.js`](../frontend/src/lib/chatIndex.js) `startChatIndexCatchUp()` → `api.js:requestChatIndexBatch()` → `requestJson()` → `POST /api/chat/search/index`. The backend calls `index_search_documents()` → `_require_search_consent()` → `reconcile_batch()` → `lock_search_owner()` → `search_text()` → `_clean_note()` and `keywords()`. It indexes a batch of eligible owner records and tracks progress. Separate reads go through `get_search_results()` → `_require_search_consent()` → `search_help()` or `search_ledger()` → `_current_documents()`. Consent and row-version matching govern eligibility. The keyword index runs locally and has no embedding dependency.

## After PR #5

### Improved classification and ledger listing

**Question** “get me todays ledger”

1. `chat()` → [`backend/services/chat/normalization.py`](../backend/services/chat/normalization.py) `normalize()` → [`backend/services/chat/classification.py`](../backend/services/chat/classification.py) `classify()` → `normalize()`. The high-precision ledger rule returns list intent. For other wording, the classifier can call `demo_reply()` → `demo_intent()`, then compare character trigrams via `_vector()` → `_grams()` if rules have no answer. A strong, distinct result can route a supported read. `fallback()` offers likely intents or asks for a useful clue when local understanding fails. Similarity alone cannot initiate an edit.
2. With editing enabled, a topic switch first calls `_category_lock()` → `lock_search_owner()`, rechecks account/consent, and calls `category_edit.py:clear_pending()`. `chat()` then calls `reserve_slot()` → [`backend/services/chat/ledger_listing.py`](../backend/services/chat/ledger_listing.py) `list_transactions()` → `list_filters()` → `normalize()` → [`backend/services/chat/category_matching.py`](../backend/services/chat/category_matching.py) `date_range_for()` and `normalization.py:bucket()` / `fuzzy_choice()` as applicable. These produce the period and any bucket, category, or merchant filter.
3. `list_transactions()` calls `matching_expenses()`, using the authenticated owner and debit-only filters. `merchant_label()` uses the cleaned web note or [`backend/services/merchant_memory.py`](../backend/services/merchant_memory.py) `captured_payee()` and the merchant identity helper. It counts and sums the complete match set, retains ten newest rows, and calls `date_range()` and `rupees()` for the summary. `App.jsx` preserves the returned structured rows for `ChatTab()` to render locally. **Google receives nothing. MoneyWise writes the summary and supplies the rows.** The client excludes local turns from later history, and `chat()` filters list-summary turns before preparing hosted history.

### Confirmed category edit

**Question** “Move my ₹320 Example Cafe payment today from Wants to Needs,” then **Confirm change**.

1. After the shared security checks, `chat()` → `normalize()` → `classify()` and the local edit detector. It requires `CHAT_EDIT_ENABLED=true` on top of normal chat eligibility. `category_matching.py:parse_edit()` → `normalize()` → `bucket()` / `fuzzy_choice()` → `date_range_for()` extracts the merchant, amount, date, source and target. It refuses unsupported operations, cross-account wording and known injection patterns. Amount/merchant/date clues remain local.
2. `chat.py:_category_operation()` → `reserve_slot()` → `_category_lock()` → `lock_search_owner()`, with fresh owner, flag and consent checks. [`backend/services/chat/category_edit.py`](../backend/services/chat/category_edit.py) `begin_edit()` → `clear_pending()` → `category_matching.py:search_my_transactions()` → `matching_expenses()` → `merchant_label()`. The query uses the authenticated owner, so client context cannot authorize a row. A unique expense calls `_preview()` → `_offer()` → `_receipt_hash()`. The offer stores its ID, owner, receipt binding, ledger ID, version, before/after bucket and subcategory, and about five minutes of validity. An already-matching bucket returns a no-op. Multiple matches return up to five choices and require selection.
3. `ChatTab.jsx:CategoryEditCard()` displays the server preview. **Confirm change** calls `App.jsx:handleChatCategoryAction()` → `api.js:requestChatCategoryAction()` → `requestJson()` → `PATCH /api/transactions/{ledger_id}/category`. The JSON carries action ID, operation, and current receipt. After authentication and `require_chat_access()`, `chat.py:update_chat_category()` → `_category_operation()` → `reserve_slot()` → `_category_lock()` → `resolve_action()` rechecks the owner, receipt, action, row eligibility and version. Typed **yes** instead uses `POST /api/chat` → `_category_operation()` → `typed_confirmation()` → `resolve_action()` and requires the single pending preview and its ID.
4. `resolve_action()` returns the stored success on replay. Cancel clears the open offers. A stale or expired offer creates a new preview and requires another confirmation. A valid confirm calls `user_data.py:apply_versioned_ledger_fields()` with only bucket and subcategory. The ORM updates the version, and `_category_operation()` commits the ledger change and applied audit row together. `_success()` supplies server response text. The frontend displays success only after the reply and calls `refreshFromBackend()`. The old index version becomes ineligible until reconciliation catches up. Merchant memory and Android capture behavior stay as they were. **Google receives nothing.**
5. A bucket/date-only reply uses bounded `editContext` as an untrusted parsing hint. For “the second one” or “change it back”, `_category_operation()` checks the last server usage marker before `select_candidate()` or `preview_reference()`. Those functions verify the owner-bound action and, for a reference, the current ledger version. Selection and reversal still return a preview. An unrelated accepted chat turn clears pending offers.

## Model IDs and configuration

| Use | Current model ID | How to change it |
|---|---|---|
| Label-only router, guarded classifier/wording, and legacy paid adapter | `gemini-3.5-flash-lite` | On current `main`, edit `CHAT_MODEL` in `llm/gemini.py`. After PR #5, use the server-side `GEMINI_CHAT_MODEL` setting. Startup currently allowlists only this ID. A new ID needs a reviewed allowlist change and API tests |
| Dormant embedding adapter | `gemini-embedding-2` | On current `main`, edit `EMBEDDING_MODEL` in `embeddings.py`. After PR #5, use `GEMINI_EMBEDDING_MODEL`. Startup currently allowlists only this ID. `embeddings.py:get_embedder()` → `GeminiEmbedder.embed()` → `embedding_requests()` → `gemini_post()` would send redacted document/query text for 1,536-dimensional vectors if invoked. No chat path invokes it |
| Fake or local-only chat | None | Provider selection, key and consent flags decide which path is enabled |

Keep `GEMINI_API_KEY` server-side. `LLM_PROVIDER` selects a mode, and Free and paid confirmations plus consent control which hosted path can run. `gemini_http.py:gemini_post()` uses the Gemini Developer API with the key in the authentication header and redirects disabled. After PR #5, the adapters use uppercase REST thinking values and the transport distinguishes safe error categories.
# Gemini 3.5 Flash-Lite skill routing

With `GEMINI_CHAT_MODEL=gemini-3.5-flash-lite`, `LLM_PROVIDER=gemini_free`, and `CHAT_SKILLS_ENABLED=true`, the guarded text route attempts one skill proposal for eligible questions. It sends a skill index and redacted user text only. The server validates the proposal and renders the reply. Local classification handles failed or ineligible calls. Explicit category previews and confirmations run on the server. Earlier traces in this guide describe the compatibility paths. [Skill flow and configuration](CHATBOT_SKILLS_DESIGN.md)
## Optional analytical SQL route

Eligible synthetic accounts can enable `CHAT_SQL_ENABLED` for open-ended queries. The model picks a route, and a proposed SELECT is parsed and executed over a bounded, owner-only in-memory snapshot. The server turns the result into a conversational answer with formatted figures. Skill and edit handling stay available. [Detailed flow](CHATBOT_SQL_DESIGN.md)
