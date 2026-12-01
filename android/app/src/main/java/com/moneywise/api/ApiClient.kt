package com.moneywise.api

import android.content.Context
import android.net.Uri
import android.util.Log
import com.moneywise.BuildConfig
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

data class SavingsWarning(
    val triggered: Boolean,
    val phoneNumber: String,
    val remainingBalance: Int,
    val savingsTarget: Int,
    val smsMessage: String,
    val notificationTitle: String,
    val notificationBody: String,
)

data class FlushOutcome(
    val syncedCount: Int,
    val retryNeeded: Boolean,
    val savingsWarnings: List<SavingsWarning>,
)

object ApiClient {
    private const val AUTH_PREFS = "MoneyWisePrefs"
    private const val KEY_JWT = "jwt_token"

    private const val QUEUE_PREFS = "MoneyWiseQueuePrefs"
    private const val KEY_PENDING = "pending_captures"
    private const val KEY_HISTORY = "recent_capture_payloads"
    private const val KEY_LAST_OVERLAY = "last_overlay_peek"

    private val queueLock = Any()

    fun getJwtToken(context: Context): String? {
        val prefs = context.getSharedPreferences(AUTH_PREFS, Context.MODE_PRIVATE)
        val token = prefs.getString(KEY_JWT, null)
        return if (token.isNullOrBlank()) null else token
    }

    fun saveJwtToken(context: Context, token: String) {
        val prefs = context.getSharedPreferences(AUTH_PREFS, Context.MODE_PRIVATE)
        prefs.edit().putString(KEY_JWT, token).apply()
    }

    fun clearJwtToken(context: Context) {
        val prefs = context.getSharedPreferences(AUTH_PREFS, Context.MODE_PRIVATE)
        prefs.edit().remove(KEY_JWT).apply()
    }

    fun deriveApiBaseUrl(): String {
        val explicit = BuildConfig.API_BASE_URL.trim().trimEnd('/')
        if (explicit.isNotEmpty()) return explicit

        val parsed = Uri.parse(BuildConfig.DASHBOARD_URL.trim())
        val scheme = parsed.scheme ?: "https"
        val authority = parsed.encodedAuthority ?: ""
        return if (authority.isNotEmpty()) "$scheme://$authority" else BuildConfig.DASHBOARD_URL.trimEnd('/')
    }

    /**
     * Suppress a duplicate overlay card when SMS + app notification arrive within 5s for the
     * same amount and direction, matching the backend's 5-second dedupe window.
     */
    fun shouldLaunchOverlayForCapture(
        context: Context,
        amount: Double,
        direction: String,
        timestampMs: Long,
    ): Boolean {
        synchronized(queueLock) {
            val prefs = context.getSharedPreferences(QUEUE_PREFS, Context.MODE_PRIVATE)
            val prevRaw = prefs.getString(KEY_LAST_OVERLAY, null)
            if (prevRaw != null) {
                try {
                    val prev = JSONObject(prevRaw)
                    val prevAmt = prev.optDouble("amount", -1.0)
                    val prevDir = prev.optString("direction", "")
                    val prevTs = prev.optLong("timestamp", 0L)
                    if (prevAmt == amount && prevDir == direction && kotlin.math.abs(timestampMs - prevTs) <= 5_000L) {
                        return false
                    }
                } catch (_: Exception) {
                }
            }
            val marker = JSONObject().apply {
                put("amount", amount)
                put("direction", direction)
                put("timestamp", timestampMs)
            }
            prefs.edit().putString(KEY_LAST_OVERLAY, marker.toString()).apply()
            return true
        }
    }

    fun enqueueCapture(
        context: Context,
        captureId: String,
        rawText: String,
        sourceType: String,
        senderOrPackage: String,
        timestampMs: Long,
        category: String? = null,
    ) {
        synchronized(queueLock) {
            val prefs = context.getSharedPreferences(QUEUE_PREFS, Context.MODE_PRIVATE)
            val queue = readArray(prefs.getString(KEY_PENDING, null))
            val history = readArray(prefs.getString(KEY_HISTORY, null))

            val item = JSONObject().apply {
                put("capture_id", captureId)
                put("raw_text", rawText)
                put("source_type", sourceType)
                put("sender_or_package", senderOrPackage)
                put("timestamp", timestampMs)
                if (!category.isNullOrBlank()) put("category", category)
            }

            // Replace existing pending item if same capture_id already queued
            val nextQueue = JSONArray()
            var replaced = false
            for (i in 0 until queue.length()) {
                val existing = queue.getJSONObject(i)
                if (existing.optString("capture_id") == captureId) {
                    nextQueue.put(item)
                    replaced = true
                } else {
                    nextQueue.put(existing)
                }
            }
            if (!replaced) nextQueue.put(item)

            // Keep bounded recent payloads (last 25) so late overlay tap after upload can retry safely
            val nextHistory = JSONArray()
            nextHistory.put(item)
            for (i in 0 until history.length()) {
                if (nextHistory.length() >= 25) break
                val h = history.getJSONObject(i)
                if (h.optString("capture_id") != captureId) nextHistory.put(h)
            }

            prefs.edit()
                .putString(KEY_PENDING, nextQueue.toString())
                .putString(KEY_HISTORY, nextHistory.toString())
                .apply()
        }
    }

    fun applyCategoryToCapture(context: Context, captureId: String, category: String) {
        synchronized(queueLock) {
            val prefs = context.getSharedPreferences(QUEUE_PREFS, Context.MODE_PRIVATE)
            val queue = readArray(prefs.getString(KEY_PENDING, null))
            var foundInQueue = false
            for (i in 0 until queue.length()) {
                val obj = queue.getJSONObject(i)
                if (obj.optString("capture_id") == captureId) {
                    obj.put("category", category)
                    foundInQueue = true
                }
            }
            if (foundInQueue) {
                prefs.edit().putString(KEY_PENDING, queue.toString()).apply()
                return
            }

            // Capture already uploaded before user tapped overlay button: re-enqueue late categorization
            // with the same capture_id; backend /api/ingest safely upgrades Uncategorized -> category.
            val history = readArray(prefs.getString(KEY_HISTORY, null))
            for (i in 0 until history.length()) {
                val h = history.getJSONObject(i)
                if (h.optString("capture_id") == captureId) {
                    h.put("category", category)
                    queue.put(h)
                    prefs.edit().putString(KEY_PENDING, queue.toString()).apply()
                    return
                }
            }
        }
    }

    fun flushQueue(context: Context): FlushOutcome {
        val token = getJwtToken(context)
        if (token.isNullOrBlank()) {
            Log.d("ApiClient", "No JWT present, skipping queue flush.")
            return FlushOutcome(syncedCount = 0, retryNeeded = false, savingsWarnings = emptyList())
        }

        val itemsToSend: List<JSONObject> = synchronized(queueLock) {
            val prefs = context.getSharedPreferences(QUEUE_PREFS, Context.MODE_PRIVATE)
            val arr = readArray(prefs.getString(KEY_PENDING, null))
            (0 until arr.length()).map { JSONObject(arr.getJSONObject(it).toString()) }
        }
        if (itemsToSend.isEmpty()) {
            return FlushOutcome(syncedCount = 0, retryNeeded = false, savingsWarnings = emptyList())
        }

        val endpoint = "${deriveApiBaseUrl()}/api/ingest"
        var syncedCount = 0
        var retryNeeded = false
        val warnings = mutableListOf<SavingsWarning>()
        val completedIds = mutableSetOf<String>()

        for (payload in itemsToSend) {
            val captureId = payload.optString("capture_id")
            var conn: HttpURLConnection? = null
            try {
                conn = (URL(endpoint).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 10_000
                    readTimeout = 15_000
                    setRequestProperty("Content-Type", "application/json")
                    setRequestProperty("Authorization", "Bearer $token")
                    doOutput = true
                }

                OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                    writer.write(payload.toString())
                    writer.flush()
                }

                val code = conn.responseCode
                if (code in 200..299) {
                    val bodyText = BufferedReader(InputStreamReader(conn.inputStream, Charsets.UTF_8)).use {
                        it.readText()
                    }
                    completedIds.add(captureId)
                    syncedCount++

                    val jsonResp = JSONObject(bodyText)
                    val warnObj = jsonResp.optJSONObject("savings_warning")
                    if (warnObj != null && warnObj.optBoolean("triggered", false)) {
                        warnings.add(
                            SavingsWarning(
                                triggered = true,
                                phoneNumber = warnObj.optString("phone_number", ""),
                                remainingBalance = warnObj.optInt("remaining_balance", 0),
                                savingsTarget = warnObj.optInt("savings_target", 0),
                                smsMessage = warnObj.optString("sms_message", ""),
                                notificationTitle = warnObj.optString("notification_title", "MoneyWise Savings Warning"),
                                notificationBody = warnObj.optString("notification_body", ""),
                            )
                        )
                    }
                } else if (code == 401) {
                    Log.w("ApiClient", "Received HTTP 401 from /api/ingest; clearing invalid JWT.")
                    clearJwtToken(context)
                    break
                } else if (code in 400..499) {
                    // Malformed client payload: drop from queue rather than looping infinitely.
                    Log.e("ApiClient", "Rejected capture $captureId with HTTP $code; removing from queue.")
                    completedIds.add(captureId)
                } else {
                    Log.w("ApiClient", "Server error HTTP $code for capture $captureId; will retry.")
                    retryNeeded = true
                }
            } catch (e: Exception) {
                Log.w("ApiClient", "Network error flushing capture $captureId: ${e.message}")
                retryNeeded = true
            } finally {
                conn?.disconnect()
            }
        }

        if (completedIds.isNotEmpty()) {
            synchronized(queueLock) {
                val prefs = context.getSharedPreferences(QUEUE_PREFS, Context.MODE_PRIVATE)
                val current = readArray(prefs.getString(KEY_PENDING, null))
                val remaining = JSONArray()
                for (i in 0 until current.length()) {
                    val obj = current.getJSONObject(i)
                    val cid = obj.optString("capture_id")
                    // Only remove if not updated with a newer late category while in-flight
                    val sentPayload = itemsToSend.firstOrNull { it.optString("capture_id") == cid }
                    val stillUnchanged = sentPayload == null ||
                        obj.optString("category", "") == sentPayload.optString("category", "")
                    if (!completedIds.contains(cid) || !stillUnchanged) {
                        remaining.put(obj)
                    }
                }
                prefs.edit().putString(KEY_PENDING, remaining.toString()).apply()
            }
        }

        return FlushOutcome(syncedCount = syncedCount, retryNeeded = retryNeeded, savingsWarnings = warnings)
    }

    private fun readArray(raw: String?): JSONArray {
        if (raw.isNullOrBlank()) return JSONArray()
        return try {
            JSONArray(raw)
        } catch (_: Exception) {
            JSONArray()
        }
    }
}
