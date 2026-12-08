"""Versioned MoneyWise help approved for keyword retrieval."""

from backend.services.chat.retrieval import keywords

HELP_VERSION = 1
_HELP = (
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
     ("add extra saving", "add money toward", "savings goal", "goal contribution")),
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
    phrase = " " + " ".join(keywords(query[:200])) + " "
    ranked = []
    for slug, title, answer, aliases in _HELP:
        matched = [len(alias.split()) for alias in aliases if f" {alias} " in phrase]
        if matched:
            ranked.append((max(matched), {"id": slug, "title": title, "answer": answer, "version": HELP_VERSION}))
    ranked.sort(key=lambda result: result[0], reverse=True)
    return [entry for _, entry in ranked[:3]]
