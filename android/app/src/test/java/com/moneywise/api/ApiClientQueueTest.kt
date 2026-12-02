package com.moneywise.api

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.BufferedInputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

class ApiClientQueueTest {

    private class InMemoryCaptureStore(initialToken: String?) : CaptureStore {
        private var jwt: String? = initialToken
        private var authReq: Boolean = false
        private var pendingRaw: String = "[]"
        private var historyRaw: String = "[]"
        private var overlayRaw: String? = null

        override fun getJwtToken(): String? = jwt
        override fun saveJwtToken(token: String) {
            jwt = token
            authReq = false
        }

        override fun clearJwtToken() {
            jwt = null
        }

        override fun isAuthRequired(): Boolean = authReq
        override fun setAuthRequired(required: Boolean) {
            authReq = required
        }

        override fun getPendingRaw(): String = pendingRaw
        override fun putPendingRaw(raw: String) {
            pendingRaw = raw
        }

        override fun getHistoryRaw(): String = historyRaw
        override fun putHistoryRaw(raw: String) {
            historyRaw = raw
        }

        override fun getLastOverlayRaw(): String? = overlayRaw
        override fun putLastOverlayRaw(raw: String) {
            overlayRaw = raw
        }
    }

    private fun readHttpRequest(socket: java.net.Socket): Pair<Map<String, String>, String> {
        val input = BufferedInputStream(socket.getInputStream())
        val raw = StringBuilder()
        while (true) {
            val ch = input.read()
            if (ch == -1) break
            raw.append(ch.toChar())
            if (raw.endsWith("\r\n\r\n")) break
        }
        val headers = mutableMapOf<String, String>()
        var contentLength = 0
        for (line in raw.toString().split("\r\n")) {
            val idx = line.indexOf(':')
            if (idx > 0) {
                val key = line.substring(0, idx).trim().lowercase()
                val value = line.substring(idx + 1).trim()
                headers[key] = value
                if (key == "content-length") {
                    contentLength = value.toIntOrNull() ?: 0
                }
            }
        }
        val bodyBytes = ByteArray(contentLength)
        var offset = 0
        while (offset < contentLength) {
            val read = input.read(bodyBytes, offset, contentLength - offset)
            if (read <= 0) break
            offset += read
        }
        return headers to String(bodyBytes, 0, offset, Charsets.UTF_8)
    }

    @Test
    fun expiredJwtPreservesQueuedCaptureTriggersReLoginAndUploadsWithoutDuplicates() {
        val seenCaptureIds = CopyOnWriteArrayList<String>()
        val seenAuthHeaders = CopyOnWriteArrayList<String>()
        val running = AtomicBoolean(true)
        val server = ServerSocket(0, 10, InetAddress.getByName("127.0.0.1"))

        val serverThread = thread(start = true) {
            while (running.get()) {
                try {
                    val client = server.accept()
                    client.use { sock ->
                        val (headers, body) = readHttpRequest(sock)
                        val auth = headers["authorization"] ?: ""
                        seenAuthHeaders.add(auth)

                        val (statusLine, jsonBody) = when (auth) {
                            "Bearer expired.jwt.token" -> "401 Unauthorized" to """{"error":"Token expired"}"""
                            "Bearer fresh.jwt.token" -> {
                                val cid = JSONObject(body).getString("capture_id")
                                val status = if (seenCaptureIds.contains(cid)) "duplicate" else "stored"
                                if (status == "stored") seenCaptureIds.add(cid)
                                "200 OK" to """{"status":"$status","id":"tx-1","action":"needs_categorization"}"""
                            }
                            else -> "403 Forbidden" to """{"error":"Forbidden"}"""
                        }
                        val payloadBytes = jsonBody.toByteArray(Charsets.UTF_8)
                        val response = (
                            "HTTP/1.1 $statusLine\r\n" +
                                "Content-Type: application/json\r\n" +
                                "Content-Length: ${payloadBytes.size}\r\n" +
                                "Connection: close\r\n\r\n"
                            ).toByteArray(Charsets.UTF_8) + payloadBytes
                        sock.getOutputStream().write(response)
                        sock.getOutputStream().flush()
                    }
                } catch (_: Exception) {
                    if (!running.get()) break
                }
            }
        }

        try {
            val endpoint = "http://127.0.0.1:${server.localPort}/api/ingest"
            val store = InMemoryCaptureStore("expired.jwt.token")

            ApiClient.enqueueCaptureWithStore(
                store = store,
                captureId = "cap-offline-401",
                rawText = "HDFC Bank: Sent Rs.450.00 To Swiggy On 01-12-26. Avl Bal Rs.10,000.00",
                sourceType = "sms",
                senderOrPackage = "HDFCBK",
                timestampMs = 1796112000000L,
            )

            // 1. Flush with expired JWT -> 401 -> JWT cleared, re-login flag set, capture STILL queued
            val expiredOutcome = ApiClient.flushQueueWithStore(store, endpoint)
            assertTrue("Expected authRequired=true after 401", expiredOutcome.authRequired)
            assertFalse("Expected retryNeeded=false when auth expired", expiredOutcome.retryNeeded)
            assertEquals(0, expiredOutcome.syncedCount)
            assertNull("Expired JWT must be cleared", store.getJwtToken())
            assertTrue("Re-login prompt flag must be true", store.isAuthRequired())

            val stillQueued = JSONArray(store.getPendingRaw())
            assertEquals("Queued capture must stay in queue across 401", 1, stillQueued.length())
            assertEquals("cap-offline-401", stillQueued.getJSONObject(0).getString("capture_id"))

            // 2. Simulate user re-login via WebAppInterface.onLoginSuccess(newToken)
            store.saveJwtToken("fresh.jwt.token")
            assertFalse("Re-login flag must clear on new login", store.isAuthRequired())

            // 3. Flush after re-login -> uploads queued capture once with original capture_id
            val freshOutcome = ApiClient.flushQueueWithStore(store, endpoint)
            assertFalse(freshOutcome.authRequired)
            assertEquals(1, freshOutcome.syncedCount)
            assertEquals("Queue must be empty after successful sync", 0, JSONArray(store.getPendingRaw()).length())

            // 4. Late category tap reuses identical capture_id -> backend dedupes with zero duplicates
            ApiClient.applyCategoryWithStore(store, "cap-offline-401", "Want")
            val lateCatOutcome = ApiClient.flushQueueWithStore(store, endpoint)
            assertEquals(1, lateCatOutcome.syncedCount)
            assertEquals(listOf("cap-offline-401"), seenCaptureIds)
            assertEquals(
                listOf("Bearer expired.jwt.token", "Bearer fresh.jwt.token", "Bearer fresh.jwt.token"),
                seenAuthHeaders,
            )
        } finally {
            running.set(false)
            server.close()
            serverThread.join(2000)
        }
    }
}
