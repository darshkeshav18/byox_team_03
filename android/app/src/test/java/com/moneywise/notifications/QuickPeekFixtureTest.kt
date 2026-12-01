package com.moneywise.notifications

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class QuickPeekFixtureTest {

    private fun loadFixturesJson(): JSONObject {
        val candidates = listOf(
            File("../../shared/fixtures/bank_parser_fixtures.json"),
            File("../shared/fixtures/bank_parser_fixtures.json"),
            File("shared/fixtures/bank_parser_fixtures.json"),
        )
        val file = candidates.firstOrNull { it.exists() }
            ?: error("Could not locate shared/fixtures/bank_parser_fixtures.json from ${File(".").absolutePath}")
        return JSONObject(file.readText(Charsets.UTF_8))
    }

    @Test
    fun matchesAllQuickPeekCasesInSharedFixtures() {
        val root = loadFixturesJson()
        val cases = root.getJSONArray("cases")
        var checked = 0

        for (i in 0 until cases.length()) {
            val item = cases.getJSONObject(i)
            val suites = item.getJSONArray("suites")
            val hasQuickPeek = (0 until suites.length()).any { suites.getString(it) == "quickpeek" }
            if (!hasQuickPeek) continue

            val id = item.getString("id")
            val rawText = item.getString("raw_text")
            val expected = item.getJSONObject("quickpeek")
            val expectedSkip = expected.getBoolean("skip")
            val expectedAmount = if (expected.isNull("amount")) null else expected.getDouble("amount")
            val expectedDirection = if (expected.isNull("direction")) null else expected.getString("direction")

            val actual = QuickPeek.inspect(rawText)
            assertEquals("Fixture '$id': skip mismatch", expectedSkip, actual.skip)
            if (expectedAmount == null) {
                assertNull("Fixture '$id': expected null amount", actual.amount)
            } else {
                assertNotNull("Fixture '$id': expected non-null amount", actual.amount)
                assertEquals("Fixture '$id': amount mismatch", expectedAmount, actual.amount!!, 0.001)
            }
            assertEquals("Fixture '$id': direction mismatch", expectedDirection, actual.direction)
            checked++
        }

        assertTrue("Expected at least 18 shared quickpeek fixture cases, got $checked", checked >= 18)
    }
}
