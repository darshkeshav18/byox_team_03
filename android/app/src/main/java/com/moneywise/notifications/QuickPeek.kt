package com.moneywise.notifications

/**
 * Minimal on-device extractor used strictly to drive the instant offline overlay:
 * - Applies non-transaction / auto-skip patterns (OTPs, promos, declines, refunds, cashback, interest, reversal)
 * - Extracts only amount and debit/credit direction
 * - Full bank parsing, normalization, and deduplication happen on the FastAPI backend (/api/ingest).
 */
data class QuickPeekResult(
    val skip: Boolean,
    val amount: Double?,
    val direction: String?,
)

object QuickPeek {

    private val autoSkipPatterns = listOf(
        "interest",
        "refund",
        "reversal",
        "cashback",
    )

    private val nonTransactionPatterns = listOf(
        Regex("""\botp\b""", RegexOption.IGNORE_CASE),
        Regex("""\bone[- ]?time\s+password\b""", RegexOption.IGNORE_CASE),
        Regex("""\bdo\s+not\s+share\b""", RegexOption.IGNORE_CASE),
        Regex("""\bpromo\s*code\b""", RegexOption.IGNORE_CASE),
        Regex("""\boff\s+up\s+to\b""", RegexOption.IGNORE_CASE),
        Regex("""\bfailed\b""", RegexOption.IGNORE_CASE),
        Regex("""\bdeclined\b""", RegexOption.IGNORE_CASE),
    )

    private val trailingBalanceClauseRegex = Regex(
        """(?:\b(?:total\s+)?(?:avail(?:able)?|avl)\.?\s*bal(?:ance)?|\bbal(?:ance)?\s+(?:is\s+)?(?:rs\.?:?|inr|₹)).*$""",
        RegexOption.IGNORE_CASE,
    )

    private val debitRegex = Regex(
        """(?:\b(?:debited|debit|sent|paid)\b|\bdr\.?(?=\s|$))""",
        RegexOption.IGNORE_CASE,
    )

    private val creditRegex = Regex(
        """(?:\b(?:credited|credit|received|deposited)\b|\bcr\.?(?=\s|$))""",
        RegexOption.IGNORE_CASE,
    )

    private val currencyAmountRegex = Regex(
        """(?:₹|rs\.?:?|inr)\s?([0-9,]+(?:\.[0-9]{1,2})?)""",
        RegexOption.IGNORE_CASE,
    )

    private val byAmountRegex = Regex(
        """(?:debited|credited)\s+by\s+(?:₹|rs\.?:?|inr)?\s?([0-9,]+(?:\.[0-9]{1,2})?)""",
        RegexOption.IGNORE_CASE,
    )

    fun inspect(rawText: String): QuickPeekResult {
        val clean = rawText.replace(Regex("""\s+"""), " ").trim()
        if (clean.isEmpty()) {
            return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        if (autoSkipPatterns.any { clean.contains(it, ignoreCase = true) }) {
            return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        if (nonTransactionPatterns.any { it.containsMatchIn(clean) }) {
            return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        // Strip trailing "Avl Bal ..." / "Bal INR ..." so account balance is never mistaken for transaction amount.
        val body = trailingBalanceClauseRegex.replace(clean, "").trim()
        if (body.isEmpty()) {
            return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        val hasDebit = debitRegex.containsMatchIn(body)
        val hasCredit = creditRegex.containsMatchIn(body)
        val direction = when {
            hasDebit && !hasCredit -> "debit"
            hasCredit && !hasDebit -> "credit"
            else -> return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        val amountStr = currencyAmountRegex.find(body)?.groupValues?.get(1)
            ?: byAmountRegex.find(body)?.groupValues?.get(1)
            ?: return QuickPeekResult(skip = true, amount = null, direction = null)

        val amount = amountStr.replace(",", "").toDoubleOrNull()
            ?: return QuickPeekResult(skip = true, amount = null, direction = null)

        if (amount <= 0.0) {
            return QuickPeekResult(skip = true, amount = null, direction = null)
        }

        // Credits never fire the categorization overlay popup (skip = true), while debits pop up immediately.
        val shouldSkipOverlay = direction == "credit"
        return QuickPeekResult(
            skip = shouldSkipOverlay,
            amount = amount,
            direction = direction,
        )
    }
}
