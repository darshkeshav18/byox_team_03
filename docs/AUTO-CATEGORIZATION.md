# Automated Categorization — How It Works

**Workstream B · Owner: Toshimah · Status: live on `main` (December 2026)**

This document explains the automated categorization feature of MoneyWise from start to finish:
what it does, how each part works, which files hold the code, the edge cases we handle, and what is
still open. It is written so that a teammate who has never seen this code can understand it.

Related documents: `docs/DECISIONS.md` (sections 18–29 record every decision and why),
`docs/HANDOFF-categorization.md` (current status and next steps).

---

## 1. The problem we solved

MoneyWise captures a payment when the bank sends an SMS or a notification to the user's phone.
Before this work, every captured payment was saved as **Uncategorized**, and the user had to sort
each one by hand into a bucket (Needs / Wants / Savings) and a category (Groceries, Transport, ...).

**Goal:** when the app can be sure where a payment belongs, file it automatically. When it is not
sure, offer a suggestion. When it has no idea, leave the payment Uncategorized and let the user
decide. The user can always change the result, and the app can learn from that change.

---

## 2. Words used in this document

| Word | Meaning |
|---|---|
| **Capture** | A payment the phone app read from a bank SMS or notification and sent to the server. |
| **Bucket** | The top level of the 50/30/20 budget: `Needs`, `Wants` or `Savings`. |
| **Category** | The level inside a bucket, e.g. `Groceries` (in Needs) or `Food Delivery` (in Wants). |
| **Uncategorized** | A payment with no bucket and category yet. |
| **Payee / merchant** | Who the money went to, as written in the bank message ("Swiggy", "Campus Cafe"). |
| **Rule** | A fixed keyword we wrote by hand that maps a known merchant to a category. |
| **Confidence** | A number from 0 to 1 that says how sure a rule is. |
| **Suggestion** | A category the app proposes but does not save until the user confirms. |
| **Auto tag** | The small "AUTO" label on a payment the app categorized by itself. |
| **Merchant memory** | The user's own saved choice: "always file this merchant under this category". |
| **Merchant identity** | The cleaned-up merchant name used to recognise the same merchant again. |
| **Ledger** | The table of all the user's transactions (the Transactions tab). |
| **`row_version`** | A counter on each ledger row. It is 1 when the row is created and goes up on every edit. |
| **Migration** | A script that changes the structure of the real database (adds a table, for example). |

---

## 3. What we used

- **Backend:** Python, FastAPI (web server), SQLAlchemy (database access), Alembic (migrations).
- **Frontend:** React with Vite; tests with Vitest.
- **Phone app:** a small Kotlin Android app that reads bank messages and shows the website inside
  a window (a WebView). It contains none of the categorization logic.
- **Database:** Neon Postgres on the live site; a local SQLite file during development.
- **No AI and no outside service.** All categorization is done by fixed rules and by the user's own
  saved choices. Nothing about a payment leaves our server. This was a deliberate choice: it is
  free, instant, predictable, private, and easy to test.

---

## 4. The big picture

When a payment is captured, the server decides its category in this order. The first step that
gives an answer wins.

```
Bank SMS / notification
        |
        v
Phone app sends the raw message to  POST /api/ingest
        |
        v
Server parses the message  ->  amount, debit/credit, payee
        |
        v
1. Did the user tap a bucket in the phone popup?   -> keep that bucket
2. Has the user asked us to remember this merchant? -> use the remembered category
3. Does a confident rule match the merchant?        -> use the rule's category   (AUTO)
4. Otherwise                                        -> save as Uncategorized
        |
        v
Payment is saved in the ledger (always, whatever happened above)
        |
        v
Website shows: AUTO tag, or a "Suggested" badge, or plain Uncategorized
```

Money coming in (a credit) is not categorized by this feature; it is filed as
`Savings / Other Income` as before.

---

## 5. How each part works

### 5.1 Cleaning the merchant name

File: `backend/services/categorizer/merchant.py` — function `normalize_merchant()`.

Banks write the same merchant in many ways. Before comparing, we clean the text:

- make it lowercase;
- replace everything that is not a letter or digit with a space;
- drop company words that say nothing about who the merchant is
  (`pvt`, `private`, `ltd`, `limited`, `llp`, `inc`, `www`, `com`);
- for a UPI ID such as `zomato.payu@hdfcbank`, keep only the part before the `@`.

Examples: `SWIGGY*Order` → `swiggy order`; `Zepto Marketplace Pvt. Ltd.` → `zepto marketplace`.

### 5.2 The rules

File: `backend/services/categorizer/rules.py` — function `categorize_by_rules()`.

A rule is a keyword mapped to a bucket and a category. There are about 100 keywords, grouped like
this:

| Bucket → Category | Example keywords |
|---|---|
| Wants → Food Delivery | swiggy, zomato |
| Wants → Dining Out | dominos, kfc, starbucks |
| Needs → Groceries | bigbasket, blinkit, zepto, swiggy instamart, dmart |
| Wants → OTT Subscriptions | netflix, hotstar, spotify |
| Wants → Shopping | amazon, flipkart, myntra |
| Wants → Entertainment | bookmyshow, pvr, inox |
| Needs → Transport | uber, ola, rapido, irctc, fastag |
| Needs → Utilities | bescom, airtel, jio |
| Needs → Medical | apollo pharmacy, pharmeasy, 1mg |
| Needs → Rent, Needs → EMI | nobroker, bajaj finance |
| Savings → Stocks / Mutual Funds | zerodha, upstox, kuvera |

How a keyword is matched:

1. **Whole words only.** `ola` matches "Ola Cabs" but not "Cola". This avoids wrong matches.
2. **Longest keyword wins.** "Swiggy Instamart" matches both `swiggy` (Food Delivery) and
   `swiggy instamart` (Groceries). The longer, more specific one is used.
3. **Run-together names.** Banks often send `BLINKITCOMMERCE` as one word. If a name *starts with*
   a brand keyword of 5 letters or more, it still matches, but with lower confidence.
4. **Generic words** such as `pharmacy`, `hospital`, `rent` match with low confidence, and never in
   the run-together way (so "hospitality" is not treated as Medical).

Each match has a **confidence**:

| Kind of match | Confidence | What happens |
|---|---|---|
| Known brand, whole word (`Swiggy`) | 0.90 | Applied automatically |
| Known brand, run together (`BLINKITCOMMERCE`) | 0.75 | Shown as a suggestion only |
| Generic word (`pharmacy`) | 0.60 | Shown as a suggestion only |

### 5.3 The "sure enough" line

File: `backend/services/categorizer/auto.py` — `AUTO_APPLY_MIN_CONFIDENCE = 0.85`,
function `confident_category()`.

Only matches at 0.85 or above are applied without asking. In practice that means only exact,
whole-word brand names. Everything less sure is offered to the user as a suggestion instead.
We chose to be strict here because a wrong automatic category is worse than no category: the user
may never notice it, and their budget numbers would be silently wrong.

### 5.4 Saving the payment (capture)

File: `backend/routers/ingest.py` — route `POST /api/ingest`.

For a new payment that is money going out, the server works through the order in section 4:

- **User tapped a bucket in the phone popup:** the bucket is kept. A remembered choice or a
  confident rule may only fill in the *category inside that bucket*. A rule pointing at a different
  bucket is ignored. The user's tap always wins.
- **No tap:** the remembered category is used if there is one; otherwise a confident rule;
  otherwise the payment is saved as Uncategorized.

**The safety promise:** categorization is an extra. If anything in it fails, the error is caught and
the payment is saved exactly as it would have been before this feature existed. A capture is never
lost or slowed down because of categorization. Only the *type* of the error is logged, never the
message text.

**A tap that arrives late.** The phone may send the payment first and the user's popup tap a moment
later. The late tap is applied when the row is still Uncategorized, or when nobody has touched the
row since the server categorized it (`row_version` is still 1) and the tapped bucket is different.
A row the user already edited is never changed by a late tap.

### 5.5 Suggestions

File: `backend/routers/categorization.py` — route `GET /api/categorization/suggestions`.

This route is read-only. It works everything out again on each call and saves nothing. For the
signed-in user it returns three lists:

- `suggestions` — a proposed bucket and category for rows that still have no real category
  (Uncategorized, or the catch-all "Other Needs / Other Wants / Other Savings").
- `autoCategorized` — rows that should show the AUTO tag.
- `rememberable` — rows whose merchant can be identified, so "Remember" can be offered on them.

On the website a suggestion appears as a **"Suggested: <category>"** badge with **Confirm** and
**Change**. Nothing is saved until the user taps Confirm. The save then goes through the normal
ledger save that Samhita built (section 7), like any other edit.

If the user already chose a bucket, a suggestion from another bucket is never shown.

### 5.6 The AUTO tag

We do not store *how* a row got its category. Instead the server works it out. A row is "Auto" when
all of these are true:

- it is a captured payment (it has a stored bank message);
- nobody has changed it since it was stored (`row_version` is 1);
- its current bucket and category are exactly what the app would pick for it today
  (the remembered choice, or else the confident rule).

As soon as the user saves any change to the row — even just confirming a suggestion — the tag goes
away for good. This means the tag never claims "the app did this" about something the user decided.

### 5.7 "Remember for future payments" (merchant memory)

Files: `backend/services/merchant_memory.py`, `backend/services/categorizer/identity.py`,
route `POST /api/categorization/remember`, table `merchant_preferences`.

When the user changes a category, a checkbox **"Remember this category for future payments to
<merchant>"** is shown, ticked by default. If it stays ticked:

1. The category is first saved on the payment in the normal way.
2. Then the browser asks the server to remember it. The server reads the merchant from the stored
   bank message (not from the note, which the user can edit) and saves one row:
   *this user + this merchant identity → bucket and category*.
3. The next captured payment to the same merchant is filed that way automatically (step 2 in
   section 4), and older uncategorized payments to it get a suggestion marked as coming from the
   user's own history.

Important properties:

- **Per user.** One user's remembered choices never affect another user.
- **Never rewrites the past.** Remembering does not change any existing payment. Older payments
  only get a suggestion.
- **Comes before the rules.** If the user says Swiggy is "Dining Out" for them, that beats our rule.
- **Safe to repeat.** Remembering the same merchant twice updates the one row; it cannot create
  duplicates (the database enforces one row per user and merchant).

### 5.8 Merchant identity

File: `backend/services/categorizer/identity.py` — function `merchant_identity()`.

To recognise "the same merchant", we build a key from the payee text:

1. remove accents (`Café` → `Cafe`);
2. remove the bank's reference number (`Campus Cafe Refno 111122223333` → `Campus Cafe`);
3. clean the name as in 5.1;
4. drop any stand-alone number of 6 or more digits.

Two payments are the same merchant only when their keys are **exactly equal**. We do not use
"looks similar" matching, because filing a payment under the wrong merchant's category is worse
than not recognising it.

Some names get **no identity** and so cannot be remembered:

- names shorter than 3 characters;
- names that are only digits (a phone or account number);
- names made only of generic words, such as "Mart", "Medical Store" or "Cafe". Remembering "Mart"
  would wrongly match every other shop with "mart" in its name.

---

## 6. What the user sees

| Situation | On the Transactions screen |
|---|---|
| Known brand (Swiggy, Uber, Netflix) | Categorized, with the **AUTO** tag |
| Merchant the user asked us to remember | Categorized with their category, with the **AUTO** tag |
| Run-together or generic name (BLINKITCOMMERCE) | Uncategorized, with a **Suggested** badge and Confirm / Change |
| Unknown merchant or a person | Uncategorized, no suggestion |
| User edits a category on a captured payment | **Remember for future payments** checkbox |
| Payment typed in by hand (Log Transaction) | Whatever the user chose; no AUTO tag, no Remember |

Frontend files: `frontend/src/components/ExpensesTab.jsx` (badge, Confirm / Change, AUTO tag,
Remember checkbox), `frontend/src/components/ExpenseModal.jsx` (Remember checkbox in the edit
window), `frontend/src/lib/categorizationApi.js` (all calls to the server for this feature).

---

## 7. Working with the shared ledger

Samhita (Workstream A) built the ledger save: every row has a `ledger_id` and a `row_version`, and
the browser sends its changes as a list. If two edits clash, the older one is refused (error 409).

Our rule: **every category change made from the website goes through that same save.** We never
write a category in a side door. That is why confirming a suggestion and editing a category behave
exactly like any other edit, and why two devices cannot silently overwrite each other.

We changed shared files only by small additions that were agreed first (one new model in
`backend/models.py`, one handler in `App.jsx`).

---

## 8. Edge cases and how they are handled

| Edge case | What happens | Why |
|---|---|---|
| "Swiggy Instamart" matches two rules | Groceries (the longer keyword) | Most specific rule wins |
| "Cola" contains "ola" | No match | Whole words only |
| "Hospitality Services" | No match | Generic words never match as a prefix |
| `BLINKITCOMMERCE` (run together) | Suggestion only, not automatic | Less certain, so the user confirms |
| User taps "Wants" but the rule says "Needs" | Stays in Wants | The user's choice is never overridden |
| Popup tap arrives after the payment was saved | Applied only if the row is untouched | Never undo something the user edited |
| The phone sends the same capture twice | Stored once | `capture_id` check (existing behaviour, kept) |
| Bank SMS and bank notification for one payment | Stored once | Same amount within 5 seconds (existing behaviour, kept) |
| The categorizer throws an error | Payment saved as before | Capture must never fail because of categorization |
| `merchant_preferences` table does not exist yet | Capture still works; Remember answers "not available" (503) | Feature degrades safely before the migration is run |
| Bank adds a different reference number each time | Same merchant is still recognised | Reference numbers are removed from the identity |
| Payee is "Mart" or "Medical Store" | Cannot be remembered | Too generic; would match unrelated shops |
| Payee is only a number | Cannot be remembered | A number is not a merchant name |
| User confirms a suggestion | AUTO tag does not appear | The user decided it, not the app |
| User remembers a category, then changes their mind | The saved choice is updated, not duplicated | One row per user and merchant |
| Money coming in (credit) | Not categorized by this feature | Filed as Savings / Other Income as before |
| Payment typed in by hand | No auto-category, no Remember | There is no bank message to read the merchant from |
| Signed out, offline, or the suggestions call fails | The ledger works normally, just without badges | Suggestions are an optional extra |

---

## 9. Privacy and safety

- The raw bank message (`raw_text`) is stored on the server and is **never sent to the browser**.
  The server reads the merchant from it and returns only the cleaned-up merchant name.
- Logs record only the type of an error, never message text, names or amounts.
- No payment data is sent to any outside service. There is no AI call in this feature.
- `backend/services/categorizer/redact.py` can remove account numbers, balances, phone numbers and
  reference numbers from a message. It is ready for the day an AI step is added, and must run
  before any text leaves our system.
- Tests use invented messages only. Real statements and real SMS are never committed.

---

## 10. Where the code lives

| File | What it does |
|---|---|
| `backend/services/categorizer/merchant.py` | Cleans a merchant name |
| `backend/services/categorizer/rules.py` | The keyword rules and their confidence |
| `backend/services/categorizer/auto.py` | The 0.85 line for applying a rule automatically |
| `backend/services/categorizer/identity.py` | The merchant identity used for remembering |
| `backend/services/categorizer/redact.py` | Removes sensitive details from a message |
| `backend/services/merchant_memory.py` | Reads and saves remembered categories |
| `backend/routers/ingest.py` | Capture: applies the order in section 4 |
| `backend/routers/categorization.py` | `GET /suggestions` and `POST /remember` |
| `backend/models.py` | `MerchantPreference` (table `merchant_preferences`) |
| `backend/alembic/versions/0005_merchant_preferences.py` | Migration that creates the table |
| `frontend/src/lib/categorizationApi.js` | Browser-side calls and helper checks |
| `frontend/src/components/ExpensesTab.jsx` | Badge, Confirm / Change, AUTO tag, Remember |
| `frontend/src/components/ExpenseModal.jsx` | Remember checkbox in the edit window |

---

## 11. How it is tested

Automated tests (all must pass before anything is merged):

| Test file | What it checks |
|---|---|
| `backend/tests/test_ingest_auto_categorization.py` | Capture order, taps, late taps, errors never break capture |
| `backend/tests/test_auto_categorization_end_to_end.py` | A capture from message to ledger to edit |
| `backend/tests/test_merchant_memory.py` | Remembering, identity, reference numbers, per-user separation, the migration |
| `backend/tests/test_categorization_suggestions.py` | Suggestions, the AUTO list, nothing sensitive returned |
| `backend/tests/test_categorizer_rules.py` | The keyword rules: whole words, longest match, run-together names |
| `frontend/src/lib/__tests__/categorizationApi.test.js`, `categorizationFlow.test.js` | Browser-side helpers and the confirm flow |

Current result: backend 205 passed (2 skipped), frontend 42 passed, production build passes.

Commands:

```
python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run build
```

Manual check: a test account on the live site was given ten invented bank messages. Swiggy, Zomato,
Swiggy Instamart, Netflix and Uber were filed automatically; BLINKITCOMMERCE got a Groceries
suggestion; unknown shops stayed Uncategorized.

---

## 12. A bug we found and fixed

After the first merge, a check on the live site showed that SBI messages look like
`trf to NAME Refno 123456789012`. The reference number was being treated as part of the merchant
name. Because it is different on every payment, a remembered merchant would never have matched the
next payment. Our first tests missed this because their invented messages had no reference number.

Fix: the merchant identity now removes reference numbers (section 5.8), and tests were added with
realistic references. Recorded in `docs/DECISIONS.md`, section 29.

Lesson: test data should look like real bank messages, not simplified ones.

---

## 13. Known limits and what is still open

- **Migration 0005 has not been run on the live database yet.** Until it is, "Remember" is
  inactive on the live site (everything else works). It must be run by the project owner:
  `python -m alembic upgrade head` with the direct database URL set as `DATABASE_URL_UNPOOLED`.
- **Only known brands are automatic.** A payment to a person or a small local shop stays
  Uncategorized until the user categorizes it (and, if they choose, remembers it).
- **The rule list is hand-written.** A new brand needs a new keyword in `rules.py`.
- **Exact-match identity.** "Campus Cafe" and "Campus Cafe Koramangala" are treated as different
  merchants. This is deliberate (section 5.8) but means some repeats are not recognised.
- **No screen to view or delete remembered merchants** yet. A choice can only be changed by
  remembering a new category for the same merchant.
- **"Uncategorized" is not an option in the ledger's category filter** (this was already the case
  before this work).
- **The Remember checkbox is not in the Uncategorized popup**, only in the ledger and edit window.
- **Bank statement import and verification** (the second half of Workstream B) is not built; the
  upload window says "coming soon".
- **Not yet tested with a real bank message on a real phone.** The server and website are verified;
  the phone noticing a notification is the existing capture path and was not changed.
