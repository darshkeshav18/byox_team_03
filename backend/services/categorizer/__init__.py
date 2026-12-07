"""Automatic transaction categorization (Workstream B).

Step 1 of the funnel only: fixed rules for well-known merchants, plus the
redaction step that must run before any text is sent to an AI provider.
No AI and no database access live here, so these functions are safe to call
from anywhere.
"""

from backend.services.categorizer.merchant import normalize_merchant
from backend.services.categorizer.rules import Suggestion, categorize_by_rules
from backend.services.categorizer.redact import redact_capture_text  # noqa: I001 (must follow merchant)

__all__ = ["Suggestion", "categorize_by_rules", "normalize_merchant", "redact_capture_text"]
