"""Automatic transaction categorization (Workstream B).

Step 1 of the funnel only: fixed rules for well-known merchants. No AI and no
database access live here, so these functions are safe to call from anywhere.
"""

from backend.services.categorizer.merchant import normalize_merchant
from backend.services.categorizer.rules import Suggestion, categorize_by_rules

__all__ = ["Suggestion", "categorize_by_rules", "normalize_merchant"]
