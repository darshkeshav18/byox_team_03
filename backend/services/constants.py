"""Canonical MoneyWise constants shared across backend validation, reports, and frontend."""

CATEGORIES_MAPPING: dict[str, list[str]] = {
    "Needs": ["Rent", "Groceries", "EMI", "Utilities", "Transport", "Medical", "Other Needs"],
    "Wants": ["Food Delivery", "OTT Subscriptions", "Shopping", "Dining Out", "Entertainment", "Other Wants"],
    "Savings": ["Emergency Fund", "Mutual Funds", "Stocks", "Gold", "PPF", "Other Savings"],
}

INVESTMENT_ASSET_TYPES: list[str] = [
    "Mutual Funds",
    "Stocks",
    "Fixed Deposits",
    "Gold",
    "PPF / EPF",
    "Real Estate",
    "Cryptocurrencies",
    "Others",
]

BUDGET_WARNING_THRESHOLDS: list[int] = [30, 50, 70, 80, 90, 95, 100]
