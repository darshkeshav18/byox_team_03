"""Versioned MoneyWise help approved for keyword retrieval."""

import re

from backend.services.chat.retrieval import keywords

HELP_VERSION = 2
_HELP = (
    ("create_goal", "Create a savings goal",
     "Open Savings Goals → Create Savings Goal. Enter a name, target amount, and Linked Savings Allocation Percentage, then select Create Goal.",
     ("add saving goal", "add savings goal", "create saving goal", "create savings goal", "new saving goal", "new savings goal")),
    ("log_transaction", "Log a transaction",
     "Open Transactions → Log Transaction. Enter the amount and review the account, category, and date, then select Save Entry.",
     ("log transaction", "add transaction", "record expense", "add expense", "log spend", "record transaction")),
    ("edit_transaction", "Edit a transaction",
     "Open Transactions, find the row, and select Edit transaction. Update the details and select Save Changes.",
     ("edit transaction", "change transaction category", "edit expense", "edit ledger entry")),
    ("voice_add", "Log an expense by voice",
     "Open Transactions → Voice Add. Speak or type the expense, then review the details before saving.",
     ("voice add", "voice quick add", "log expense by voice", "add expense by voice")),
    ("filter_transactions", "Filter transactions",
     "Open Transactions and use the filters above the ledger to narrow the list by transaction type, account, budget bucket, or category.",
     ("filter transaction", "filter transactions", "filter ledger")),
    ("track_subscription", "Track a subscription",
     "Open Subscriptions → Track Subscription. Enter the service, monthly cost, and billing day, then select Track Subscription.",
     ("add subscription", "new subscription", "track subscription", "set up subscription")),
    ("log_investment", "Log an investment",
     "Open Investments → Log Investment Asset. Fill in the asset details and amount, then submit the form.",
     ("add investment", "log investment", "log investment asset", "record investment")),
    ("add_account", "Add a bank account",
     "Open Accounts → Add Account. Fill in the account details and save.",
     ("add account", "add bank account", "add another bank account", "new bank account", "add credit card")),
    ("health_score", "Find your Financial Health Score",
     "Open Dashboard to see your Financial Health Score. Open Spend Analytics → Financial Health Score for the trend and breakdown.",
     ("health score", "financial health score", "health trend")),
    ("spend_analytics", "Find spending charts",
     "Open Spend Analytics in the sidebar to see spending charts and category breakdowns.",
     ("spend analytics", "spending charts", "spending breakdown", "spending analytics", "category breakdown")),
    ("theme", "Switch light or dark mode",
     "Select the sun or moon button at the bottom of the sidebar to change the theme.",
     ("light mode", "dark mode", "change theme", "switch theme")),
    ("walkthrough", "Enable walkthrough tooltips",
     "Open Settings → Onboarding Walkthrough Tooltips and turn on the switch.",
     ("onboarding", "walkthrough", "tooltips")),
    ("notifications", "Manage notifications",
     "Open Settings → Notifications & Database Controls. Use Mid-Month Overspend Alert or Subscription Reminders to change the corresponding alert.",
     ("notifications", "notification", "overspend alert", "subscription reminders")),
    ("bug_report", "Report a bug",
     "Select Report a Bug in the sidebar or on Dashboard. Describe the issue and submit the report.",
     ("report bug", "report issue", "bug report", "report problem")),
    ("chat_consent", "Manage AI Assistant consent",
     "Open AI Assistant. Use Withdraw AI consent below the conversation to remove consent on this device.",
     ("withdraw ai consent", "withdraw consent", "disable ai assistant", "chat consent")),
    ("budget_split", "Change your budget split",
     "Open Settings → Modify Budget Parameters. Adjust Needs, Wants, and Savings, then select Save Split Allocations.",
     ("budget split", "split allocation", "budget parameters", "50 30 20")),
    ("balance", "See your available balance",
     "Open Dashboard → Available Balance. Tap the eye icon on the card to show or hide the amount.",
     ("available balance", "hide balance", "show balance")),
    ("uncategorized", "Categorize a captured payment",
     "Open Dashboard → Uncategorized Spend when the alert appears. Select the transaction and assign its category.",
     ("categorize", "categorise", "uncategorized", "uncategorised", "assign category", "captured payment")),
    ("goal_contribution", "Add money toward a savings goal",
     "Open Savings Goals, find the goal, and select Add Extra Saving. Enter the amount and confirm.",
     ("add extra saving", "add money toward", "extra contribution", "goal contribution")),
    ("subscription_use", "Mark a subscription as used",
     "Open Subscriptions, find the subscription, and select Mark Used Today.",
     ("mark used", "subscription as used", "log subscription", "mark a subscription")),
    ("excel", "Excel export availability",
     "Excel export isn't available. Open Monthly Audit for PDF and PowerPoint reports.",
     ("excel", "spreadsheet")),
    ("reports", "Download your reports",
     "Open Monthly Audit, then choose Export PDF or Export PPTX for PowerPoint.",
     ("monthly audit", "report", "reports", "pdf", "powerpoint", "pptx")),
    ("plans", "MoneyWise plans",
     "Plans and pricing aren't final yet.",
     ("pricing", "upgrade", "plans", "pro")),
)


def search_help(query: str) -> list[dict]:
    phrase = " " + " ".join(word for word in keywords(query[:200]) if word not in {"a", "an", "the"}) + " "
    ranked = []
    for slug, title, answer, aliases in _HELP:
        matched = [len(alias.split()) for alias in aliases if f" {alias} " in phrase]
        if matched:
            ranked.append((max(matched), {"id": slug, "title": title, "answer": answer, "version": HELP_VERSION}))
    ranked.sort(key=lambda result: result[0], reverse=True)
    return [entry for _, entry in ranked[:3]]

_NAVIGATION = (
    (("dashboard", "overview"), "Open Dashboard in the sidebar for balances, your budget overview, and quick actions."),
    (("transactions", "transaction", "ledger"), "Open Transactions in the sidebar to view and manage your ledger."),
    (("accounts", "bank account", "credit card"), "Open Accounts in the sidebar to view linked bank accounts and cards."),
    (("subscription", "subscriptions", "subcriptions"), "Open Subscriptions in the sidebar to view your tracked subscriptions."),
    (("savings goal", "saving goal", "goals"), "Open Savings Goals in the sidebar to review your goals and progress."),
    (("investments", "investment", "portfolio"), "Open Investments in the sidebar to view Asset Portfolio Holdings."),
    (("monthly audit", "audit"), "Open Monthly Audit in the sidebar to review your monthly report."),
    (("ai assistant", "chatbot", "chat"), "Open AI Assistant in the sidebar. Sign in and grant consent to start chatting."),
    (("settings", "preferences"), "Open Settings in the sidebar to manage your budget and app preferences."),
)


def navigation_help(query: str) -> str | None:
    """Resolve explicit UI questions before routing financial questions to tools."""
    if not re.match(r"^(?:how (?:do|can|should) i|where (?:do|can|should) i|where (?:is|are)|which (?:tab|screen|button))\b", query):
        return None
    # Let questions about the user's amounts, history, and remaining budgets use finance tools.
    if re.search(r"\b(?:how much|last month|this month|did i spend|can i afford|on track)\b", query):
        return None
    matches = search_help(query)
    if matches:
        return matches[0]["answer"]
    if re.match(r"^(?:where|which|how (?:do|can) i (?:open|find|view|see|get to))\b", query):
        phrase = " " + " ".join(keywords(query)) + " "
        for aliases, answer in _NAVIGATION:
            if any(f" {alias} " in phrase for alias in aliases):
                return answer
    return None
