package com.moneywise.api

import android.content.Context
import android.content.SharedPreferences
import android.net.Uri
import android.util.Log
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKeys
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
    val authRequired: Boolean = false,
    val savingsWarnings: List<SavingsWarning>,
)

interface CaptureStore {
    fun getJwtToken(): String?
    fun saveJwtToken(token: String)
    fun clearJwtToken()
    fun isAuthRequired(): Boolean
    fun setAuthRequired(required: Boolean)
    fun getPendingRaw(): String?
    fun putPendingRaw(raw: String)
    fun getHistoryRaw(): String?
    fun putHistoryRaw(raw: String)
    fun getLastOverlayRaw(): String?
    fun putLastOverlayRaw(raw: String)
}

private class AndroidCaptureStore(private val context: Context) : CaptureStore {
    private val appContext = context.applicationContext

    private fun encryptedAuthPrefs(): SharedPreferences {
        // Clear any legacy unencrypted JWT token key if present
        val legacyPrefs = appContext.getSharedPreferences("MoneyWisePrefs", Context.MODE_PRIVATE)
        if (legacyPrefs.contains("jwt_token")) {
            legacyPrefs.edit().remove("jwt_token").apply()
        }

        val masterKeyAlias = MasterKeys.getOrCreate(MasterKeys.AES256_GCM_SPEC)
        return EncryptedSharedPreferences.create(
            "MoneyWiseSecureAuthPrefs",
            masterKeyAlias,
            appContext,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    private fun queuePrefs(): SharedPreferences =
        appContext.getSharedPreferences("MoneyWiseQueuePrefs", Context.MODE_PRIVATE)

    override fun getJwtToken(): String? {
        val legacyPrefs = appContext.getSharedPreferences("MoneyWisePrefs", Context.MODE_PRIVATE)
        val legacyToken = legacyPrefs.getString("jwt_token", null)
        val securePrefs = encryptedAuthPrefs()
        if (!legacyToken.isNullOrBlank() && securePrefs.getString("jwt_token", null).isNullOrBlank()) {
            securePrefs.edit().putString("jwt_token", legacyToken).apply()
            legacyPrefs.edit().remove("jwt_token").apply()
        } else if (legacyPrefs.contains("jwt_token")) {
            legacyPrefs.edit().remove("jwt_token").apply()
        }
        val token = securePrefs.getString("jwt_token", null)
        return if (token.isNullOrBlank()) null else token
    }

    override fun saveJwtToken(token: String) {
        encryptedAuthPrefs().edit().putString("jwt_token", token).apply()
        queuePrefs().edit().putBoolean("auth_required", false).apply()
    }

    override fun clearJwtToken() {
        encryptedAuthPrefs().edit().remove("jwt_token").apply()
    }

    override fun isAuthRequired(): Boolean = queuePrefs().getBoolean("auth_required", false)

    override fun setAuthRequired(required: Boolean) {
        queuePrefs().edit().putBoolean("auth_required", required).apply()
    }

    override fun getPendingRaw(): String? = queuePrefs().getString("pending_captures", null)

    override fun putPendingRaw(raw: String) {
        queuePrefs().edit().putString("pending_captures", raw).apply()
    }

    override fun getHistoryRaw(): String? = queuePrefs().getString("recent_capture_payloads", null)

    override fun putHistoryRaw(raw: String) {
        queuePrefs().edit().putString("recent_capture_payloads", raw).apply()
    }

    override fun getLastOverlayRaw(): String? = queuePrefs().getString("last_overlay_peek", null)

    override fun putLastOverlayRaw(raw: String) {
        queuePrefs().edit().putString("last_overlay_peek", raw).apply()
    }
}

object ApiClient {
    private val queueLock = Any()

    fun getJwtToken(context: Context): String? = AndroidCaptureStore(context).getJwtToken()

    fun saveJwtToken(context: Context, token: String) {
        AndroidCaptureStore(context).saveJwtToken(token)
    }

    fun clearJwtToken(context: Context) {
        AndroidCaptureStore(context).clearJwtToken()
    }

    fun isAuthRequired(context: Context): Boolean = AndroidCaptureStore(context).isAuthRequired()

    fun clearAuthRequired(context: Context) {
        AndroidCaptureStore(context).setAuthRequired(false)
    }

    fun hasPendingCaptures(context: Context): Boolean {
        synchronized(queueLock) {
            return readArray(AndroidCaptureStore(context).getPendingRaw()).length() > 0
        }
    }

    fun deriveApiBaseUrl(): String {
        val explicit = BuildConfig.API_BASE_URL.trim().trimEnd('/')
        if (explicit.isNotEmpty()) return explicit

        val parsed = Uri.parse(BuildConfig.DASHBOARD_URL.trim())
        val scheme = parsed.scheme ?: "https"
        val authority = parsed.encodedAuthority ?: ""
        return if (authority.isNotEmpty()) "$scheme://$authority" else BuildConfig.DASHBOARD_URL.trimEnd('/')
    }

    fun shouldLaunchOverlayForCapture(
        context: Context,
        amount: Double,
        direction: String,
        timestampMs: Long,
    ): Boolean = shouldLaunchOverlayWithStore(AndroidCaptureStore(context), amount, direction, timestampMs)

    fun shouldLaunchOverlayWithStore(
        store: CaptureStore,
        amount: Double,
        direction: String,
        timestampMs: Long,
    ): Boolean {
        synchronized(queueLock) {
            val prevRaw = store.getLastOverlayRaw()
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
            store.putLastOverlayRaw(marker.toString())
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
    ) = enqueueCaptureWithStore(
        store = AndroidCaptureStore(context),
        captureId = captureId,
        rawText = rawText,
        sourceType = sourceType,
        senderOrPackage = senderOrPackage,
        timestampMs = timestampMs,
        category = category,
    )

    fun enqueueCaptureWithStore(
        store: CaptureStore,
        captureId: String,
        rawText: String,
        sourceType: String,
        senderOrPackage: String,
        timestampMs: Long,
        category: String? = null,
    ) {
        synchronized(queueLock) {
            val queue = readArray(store.getPendingRaw())
            val history = readArray(store.getHistoryRaw())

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

            store.putPendingRaw(nextQueue.toString())
            store.putHistoryRaw(nextHistory.toString())
        }
    }

    fun applyCategoryToCapture(context: Context, captureId: String, category: String) =
        applyCategoryWithStore(AndroidCaptureStore(context), captureId, category)

    fun applyCategoryWithStore(store: CaptureStore, captureId: String, category: String) {
        synchronized(queueLock) {
            val queue = readArray(store.getPendingRaw())
            var foundInQueue = false
            for (i in 0 until queue.length()) {
                val obj = queue.getJSONObject(i)
                if (obj.optString("capture_id") == captureId) {
                    obj.put("category", category)
                    foundInQueue = true
                }
            }
            if (foundInQueue) {
                store.putPendingRaw(queue.toString())
                return
            }

            // Capture already uploaded before user tapped overlay button: re-enqueue late categorization
            // with the same capture_id; backend /api/ingest safely upgrades Uncategorized -> category.
            val history = readArray(store.getHistoryRaw())
            for (i in 0 until history.length()) {
                val h = history.getJSONObject(i)
                if (h.optString("capture_id") == captureId) {
                    h.put("category", category)
                    queue.put(h)
                    store.putPendingRaw(queue.toString())
                    return
                }
            }
        }
    }

    fun flushQueue(context: Context): FlushOutcome =
        flushQueueWithStore(AndroidCaptureStore(context), "${deriveApiBaseUrl()}/api/ingest")

    fun flushQueueWithStore(store: CaptureStore, endpoint: String): FlushOutcome {
        val token = store.getJwtToken()
        if (token.isNullOrBlank()) {
            val hasPending = synchronized(queueLock) { readArray(store.getPendingRaw()).length() > 0 }
            if (!hasPending) {
                return FlushOutcome(syncedCount = 0, retryNeeded = false, authRequired = false, savingsWarnings = emptyList())
            }
            return FlushOutcome(syncedCount = 0, retryNeeded = false, authRequired = store.isAuthRequired(), savingsWarnings = emptyList())
        }

        val itemsToSend: List<JSONObject> = synchronized(queueLock) {
            val arr = readArray(store.getPendingRaw())
            (0 until arr.length()).map { JSONObject(arr.getJSONObject(it).toString()) }
        }
        if (itemsToSend.isEmpty()) {
            return FlushOutcome(syncedCount = 0, retryNeeded = false, authRequired = false, savingsWarnings = emptyList())
        }

        var syncedCount = 0
        var retryNeeded = false
        var authRequired = false
        val warnings = mutableListOf<SavingsWarning>()
        val completedIds = mutableSetOf<String>()

        for (payload in itemsToSend) {
            val captureId = payload.optString("capture_id")
            var conn: HttpURLConnection? = null
            try {
                conn = (URL(endpoint).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 20_000
                    readTimeout = 30_000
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
                    logWarn("Received HTTP 401 from /api/ingest; preserving queue and requesting re-login.")
                    store.clearJwtToken()
                    store.setAuthRequired(true)
                    authRequired = true
                    break
                } else if (code in 400..499) {
                    // Malformed client payload: drop from queue rather than looping infinitely.
                    logError("Rejected capture $captureId with HTTP $code; removing from queue.")
                    completedIds.add(captureId)
                } else {
                    logWarn("Server error HTTP $code for capture $captureId; will retry.")
                    retryNeeded = true
                }
            } catch (e: Exception) {
                logWarn("Network error flushing capture $captureId: ${e.message}")
                retryNeeded = true
            } finally {
                conn?.disconnect()
            }
        }

        if (completedIds.isNotEmpty()) {
            synchronized(queueLock) {
                val current = readArray(store.getPendingRaw())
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
                store.putPendingRaw(remaining.toString())
            }
        }

        return FlushOutcome(
            syncedCount = syncedCount,
            retryNeeded = retryNeeded,
            authRequired = authRequired,
            savingsWarnings = warnings,
        )
    }

    private fun logWarn(msg: String) {
        try {
            Log.w("ApiClient", msg)
        } catch (_: RuntimeException) {
            // Ignored under pure JVM unit tests without Android Looper/Log stub
        }
    }

    private fun logError(msg: String) {
        try {
            Log.e("ApiClient", msg)
        } catch (_: RuntimeException) {
        }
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
