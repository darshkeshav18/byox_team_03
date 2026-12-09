# Workstream B — Classroom Teacher Demo Script (1-Page Presenter Guide)

Use this sheet while presenting **MoneyWise** on the live Vercel web app (`https://byox-team-03.vercel.app/`) or the Android companion APK.  
**Pre-flight check (2 minutes before class):** Sign in with your demo presenter account. Open **Transactions** (`Ledger` on mobile). Confirm the purple-bordered **Live Classroom Demo Console** card is visible at the top. If you tested earlier, tap **Reset Demo Data** so you start from the clean seeded month.

---

## Presenter Walkthrough (5 Minutes)

### 1. Dashboard Overview (30 sec)
- **Click:** Stay on **Dashboard** first.
- **Show:** `₹60,000` monthly income (+ `₹6,500` bonus), active **50/30/20** allocation bars across Needs, Wants, and Savings, active **Uncategorized Spend Alert**, and recurring subscriptions (`Example Streaming`, `Example Music`) + `Emergency Fund` goal.
- **Say:** *"Every rupee already flows from the bank capture pipeline into the 50/30/20 budget split. Two captured payments still need review, and we're about to watch new payments arrive live without needing a physical SMS on the projector."*

### 2. Automatic Rule Categorization — Known Merchant (45 sec)
- **Click:** **Transactions** (`Ledger`) → tap **`HDFC SMS: Swiggy (Auto Rule)`**.
- **Show:** Toast confirms `Auto-filed (Wants / Food Delivery)`. Scroll to the top of the ledger table: the `₹345` **Swiggy** row is already under **Wants → Food Delivery** with the **`Auto`** pill (`row_version = 1`).
- **Say:** *"This clicked button sent a real HDFC bank SMS format through the production `/api/ingest` pipeline. Because Swiggy matches our high-confidence brand rules at 90%, the app filed it automatically and tagged it `Auto`—zero manual typing."*

### 3. Ambiguous / Run-Together Merchant — Suggested Label + One-Tap Confirm (45 sec)
- **Click:** Tap **`SuperMoney Notification: BLINKITCOMMERCE (Suggested)`**.
- **Show:** Row appears in **Uncategorized** with `Suggested: Groceries (75%)` and the reason text right underneath, **Confirm**, **Change**, and **Remember for future payments** (pre-checked).
- **Click:** Tap **Confirm** on `BLINKITCOMMERCE`.
- **Say:** *"Banks often squash merchant names like `BLINKITCOMMERCE`. Rather than guessing silently below our 85% threshold, MoneyWise flags it as `Suggested: Groceries (75%)`. One tap confirms it through our versioned ledger save (`rowVersion` check) and removes the uncertain state."*

### 4. Unknown Merchant + Teaching Merchant Memory (60 sec)
- **Click:** Tap **`SBI SMS: Campus Cafe (Unknown Merchant)`**.
- **Show:** Saves cleanly as **Uncategorized** (the money is never lost, even when unknown). Notice the raw bank payee includes a unique SBI reference number (`Campus Cafe Refno ...`).
- **Click:** Tap **Edit** (pencil icon) on `Campus Cafe`, pick **Wants → Dining Out**, verify **Remember for future payments** (`campus cafe`) is checked, and click **Save Transaction**.
- **Say:** *"Our backend strips the noisy reference digits so only `campus cafe` becomes the merchant key, saved per user in Postgres."*
- **Click:** Now tap **`SBI SMS: Campus Cafe Repeat (Memory Test)`**.
- **Show:** Toast immediately reports **`Auto-filed (Wants / Dining Out)`** even though the amount (`₹275`) and reference number are completely different!
- **Say:** *"Same merchant, brand-new UPI reference, immediately auto-categorized by this user's own history."*

### 5. Bank Statement CSV Verification & Correction (60 sec)
- **Click:** Tap **Verify CSV** (or **Verify CSV Statement** in the Demo Console) → click **Load Demo Statement CSV**.
- **Show:** The **Preview** dialog shows:
  - **Matched (`Verified`)**: `BigBasket` (`₹1,850`), `Swiggy` (`₹540`), and `Uber India` (`₹420`, **1d posting gap** kept as normal match with both dates shown).
  - **Different (`Approve Correction`)**: `BESCOM Power` shows `Ledger: ₹1,450 → Statement: ₹1,485 (Diff: amount)` matched via shared UPI reference.
  - **Statement-Only (`Add to Ledger`)**: `NAMMA METRO CARD TOPUP` (`₹250`, missing from SMS captures).
  - **Ledger-Only**: `Local Fruit Market (Cash)` (`₹350`, honestly not in bank CSV).
- **Click:** Tap **Approve & Apply**, wait for refresh, show green **`Verified`** and amber **`Corrected`** badges on the rows, then tap **Download Verified CSV** to show the clean export.

### 6. Bonus: Shared Data in Chatbot (30 sec)
- **Click:** Switch to **AI Assistant** tab → ask *"How much did I spend at Example Cafe this month?"* (`₹500`) or *"Show my recurring payments"* (`₹318`).

---

## Recovery If Something Goes Wrong Mid-Demo
- **Accidental edits or messy state:** Click **Reset Demo Data** in the **Live Classroom Demo Console** card; your demo account resets in ~1 second without affecting any other user.
- **Conflict toast (`"Please refresh MoneyWise..."`):** Click reload/pull-to-refresh; optimistic `rowVersion` prevented a stale overwrite.
- **Demo card missing:** Verify Vercel env `DEMO_MODE_ENABLED=true` and `DEMO_ALLOWED_USERNAMES` includes your exact demo username, then sign out and sign back in.
