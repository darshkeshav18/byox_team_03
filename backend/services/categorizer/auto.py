"""When a rule suggestion is sure enough to be applied without asking the user."""

from backend.services.categorizer.rules import Suggestion, categorize_by_rules

# A known brand matched as a whole word scores 0.9. Run-together names (0.75)
# and generic words such as "pharmacy" (0.6) stay below this and are only suggested.
AUTO_APPLY_MIN_CONFIDENCE = 0.85


def confident_category(merchant_text: str | None, user_bucket: str | None = None) -> Suggestion | None:
    """Return the rule suggestion for a debit only when it is confident enough to auto-apply.

    When the user already chose a bucket, the result always stays inside it.
    """
    suggestion = categorize_by_rules(merchant_text, txn_type="debit", user_bucket=user_bucket)
    if suggestion is None or suggestion.confidence < AUTO_APPLY_MIN_CONFIDENCE:
        return None
    return suggestion
