package com.moneywise

import android.Manifest
import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.speech.RecognizerIntent
import android.view.Gravity
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.NotificationCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.moneywise.api.ApiClient
import com.moneywise.permissions.PermissionHelper
import com.moneywise.sync.SyncWorker
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var loadingOverlay: LinearLayout
    private lateinit var errorOverlay: LinearLayout
    private lateinit var errorMessageView: TextView
    private var authPromptShowing = false
    private var pendingAudioPermissionRequest: PermissionRequest? = null

    private val recordAudioPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        val req = pendingAudioPermissionRequest
        pendingAudioPermissionRequest = null
        if (req != null) {
            if (granted) {
                req.grant(req.resources)
            } else {
                req.deny()
            }
        }
    }

    private val speechLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        val matches = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
        val transcript = matches?.firstOrNull()?.trim().orEmpty()
        val errorMsg = when {
            result.resultCode == Activity.RESULT_OK && transcript.isNotEmpty() -> ""
            result.resultCode == Activity.RESULT_CANCELED && transcript.isEmpty() -> ""
            else -> "Could not capture speech. Tap Tap to Speak again or type below."
        }
        deliverNativeSpeechResult(transcript, errorMsg)
    }

    private val dashboardUrl: String = BuildConfig.DASHBOARD_URL

    private val syncEventsReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            when (intent?.action) {
                SyncWorker.ACTION_RELOAD_DASHBOARD -> runOnUiThread {
                    android.util.Log.d("MainActivity", "Reload broadcast received. Force reloading dashboard WebView.")
                    webView.evaluateJavascript("javascript:if (window.forceReloadDashboard) { window.forceReloadDashboard(); }", null)
                }
                SyncWorker.ACTION_AUTH_EXPIRED -> runOnUiThread {
                    promptReLoginIfRequired()
                }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        window.statusBarColor = Color.parseColor("#F1F5F9")
        window.navigationBarColor = Color.parseColor("#F1F5F9")

        val rootLayout = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#F1F5F9"))
        }

        WindowInsetsControllerCompat(window, rootLayout).apply {
            isAppearanceLightStatusBars = true
            isAppearanceLightNavigationBars = true
        }

        ViewCompat.setOnApplyWindowInsetsListener(rootLayout) { v, windowInsets ->
            val insets = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime(),
            )
            v.setPadding(insets.left, insets.top, insets.right, insets.bottom)
            WindowInsetsCompat.CONSUMED
        }

        webView = WebView(this)
        rootLayout.addView(
            webView,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT,
            ),
        )

        loadingOverlay = buildLoadingOverlay()
        errorOverlay = buildErrorOverlay()
        rootLayout.addView(loadingOverlay)
        rootLayout.addView(errorOverlay)
        setContentView(rootLayout)

        val settings = webView.settings
        // Use the page's device-width viewport and keep pinch zoom available.
        settings.useWideViewPort = true
        settings.textZoom = 100
        settings.setBuiltInZoomControls(true)
        settings.displayZoomControls = false
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.mixedContentMode = if (BuildConfig.DEBUG) {
            WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        } else {
            WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                return false
            }

            override fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) {
                super.onPageStarted(view, url, favicon)
                errorOverlay.visibility = View.GONE
                loadingOverlay.visibility = View.VISIBLE
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                loadingOverlay.visibility = View.GONE
            }

            override fun onReceivedError(
                view: WebView?,
                request: WebResourceRequest?,
                error: WebResourceError?,
            ) {
                super.onReceivedError(view, request, error)
                if (request?.isForMainFrame == true) {
                    loadingOverlay.visibility = View.GONE
                    val desc = error?.description?.toString()?.takeIf { it.isNotBlank() } ?: "Server may still be starting up"
                    errorMessageView.text = "Unable to connect to MoneyWise ($desc).\nPlease check your internet connection and tap Retry."
                    errorOverlay.visibility = View.VISIBLE
                }
            }
        }

        // Enable WebView audio capture permissions for voice features
        webView.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest?) {
                if (request == null) return
                val wantsAudio = request.resources?.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE) == true
                if (!wantsAudio) {
                    request.deny()
                    return
                }
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M ||
                    checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                ) {
                    runOnUiThread { request.grant(request.resources) }
                } else {
                    pendingAudioPermissionRequest?.deny()
                    pendingAudioPermissionRequest = request
                    recordAudioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                }
            }
        }

        // Enable report downloads (?dl_token=... absolute URLs)
        webView.setDownloadListener { url, userAgent, contentDisposition, mimetype, _ ->
            try {
                val request = android.app.DownloadManager.Request(android.net.Uri.parse(url)).apply {
                    setMimeType(mimetype)
                    addRequestHeader("User-Agent", userAgent)
                    setDescription("Downloading MoneyWise Report...")
                    val fileName = android.webkit.URLUtil.guessFileName(url, contentDisposition, mimetype)
                    setTitle(fileName)
                    setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, fileName)
                }
                val dm = getSystemService(DOWNLOAD_SERVICE) as android.app.DownloadManager
                dm.enqueue(request)
                android.widget.Toast.makeText(applicationContext, "Downloading report...", android.widget.Toast.LENGTH_LONG).show()
            } catch (e: Exception) {
                android.util.Log.e("MainActivity", "Failed to download file", e)
                android.widget.Toast.makeText(applicationContext, "Download failed: ${e.message}", android.widget.Toast.LENGTH_LONG).show()
            }
        }

        webView.addJavascriptInterface(WebAppInterface(this), "AndroidBridge")
        webView.loadUrl(dashboardUrl)

        requestAppPermissions()

        val filter = IntentFilter().apply {
            addAction(SyncWorker.ACTION_RELOAD_DASHBOARD)
            addAction(SyncWorker.ACTION_AUTH_EXPIRED)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(syncEventsReceiver, filter, RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(syncEventsReceiver, filter)
        }

        onBackPressedDispatcher.addCallback(
            this,
            object : OnBackPressedCallback(true) {
                override fun handleOnBackPressed() {
                    if (webView.canGoBack()) {
                        webView.goBack()
                    } else {
                        finish()
                    }
                }
            },
        )
    }

    override fun onResume() {
        super.onResume()
        promptReLoginIfRequired()
    }

    private fun buildLoadingOverlay(): LinearLayout {
        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#0B0F19"))
            setPadding(48, 48, 48, 48)
            addView(ProgressBar(this@MainActivity))
            addView(
                TextView(this@MainActivity).apply {
                    text = "Connecting to MoneyWise...\nFirst launch may take a few seconds if the server is waking up."
                    setTextColor(Color.parseColor("#E5E7EB"))
                    textSize = 15f
                    gravity = Gravity.CENTER
                    setPadding(0, 32, 0, 0)
                },
            )
        }
    }

    private fun buildErrorOverlay(): LinearLayout {
        errorMessageView = TextView(this).apply {
            text = "Unable to connect to MoneyWise. Please try again."
            setTextColor(Color.parseColor("#D1D5DB"))
            textSize = 15f
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 36)
        }
        val retryBtn = Button(this).apply {
            text = "Retry Connection"
            setOnClickListener {
                errorOverlay.visibility = View.GONE
                loadingOverlay.visibility = View.VISIBLE
                webView.loadUrl(dashboardUrl)
            }
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#0B0F19"))
            setPadding(56, 56, 56, 56)
            visibility = View.GONE
            addView(
                TextView(this@MainActivity).apply {
                    text = "Connection Timed Out"
                    setTextColor(Color.WHITE)
                    textSize = 20f
                    gravity = Gravity.CENTER
                    setPadding(0, 0, 0, 16)
                },
            )
            addView(errorMessageView)
            addView(retryBtn)
        }
    }

    private fun promptReLoginIfRequired() {
        if (authPromptShowing || !ApiClient.isAuthRequired(this)) return
        authPromptShowing = true
        AlertDialog.Builder(this)
            .setTitle("Session Expired")
            .setMessage(
                "Your MoneyWise login expired while syncing captures. Offline captures are safely queued and will upload automatically once you sign in again.",
            )
            .setCancelable(false)
            .setPositiveButton("Sign In") { _, _ ->
                ApiClient.clearAuthRequired(this)
                authPromptShowing = false
                webView.evaluateJavascript(
                    "window.localStorage.removeItem('mw_token'); window.localStorage.removeItem('mw_user');",
                ) {
                    webView.loadUrl(dashboardUrl)
                }
            }
            .show()
    }

    // JavaScript Interface preserving exact bridge method names and signatures
    class WebAppInterface(private val activity: MainActivity) {

        @JavascriptInterface
        fun onLoginSuccess(token: String) {
            val appCtx = activity.applicationContext
            ApiClient.saveJwtToken(appCtx, token)
            android.util.Log.d("MoneyWiseBridge", "Stored session JWT securely from WebView.")
            if (ApiClient.hasPendingCaptures(appCtx)) {
                SyncWorker.enqueue(appCtx)
            }
        }

        @JavascriptInterface
        fun onLogout() {
            ApiClient.clearJwtToken(activity.applicationContext)
            android.util.Log.d("MoneyWiseBridge", "User logged out. Cleared stored JWT token.")
        }

        @JavascriptInterface
        fun updateSavingsThreshold(income: Int, savingsTarget: Int, phoneNumber: String) {
            val prefs = activity.getSharedPreferences("MoneyWisePrefs", Context.MODE_PRIVATE)
            prefs.edit()
                .putInt("income", income)
                .putInt("savingsTarget", savingsTarget)
                .putString("phoneNumber", phoneNumber)
                .apply()
            android.util.Log.d(
                "MoneyWiseBridge",
                "Synced threshold metadata: Income=$income, Target=$savingsTarget, Phone=$phoneNumber",
            )
        }

        @JavascriptInterface
        fun triggerSystemNotification(title: String, message: String) {
            activity.runOnUiThread {
                activity.sendSystemNotification(title, message)
            }
        }

        @JavascriptInterface
        fun startVoiceRecognition(lang: String) {
            activity.launchNativeSpeechInput(lang)
        }
    }

    private fun deliverNativeSpeechResult(transcript: String, error: String) {
        val safeTranscript = JSONObject.quote(transcript)
        val safeError = JSONObject.quote(error)
        runOnUiThread {
            webView.evaluateJavascript(
                "if (window.__moneywiseOnNativeSpeech) { window.__moneywiseOnNativeSpeech($safeTranscript, $safeError); }",
                null,
            )
        }
    }

    fun launchNativeSpeechInput(lang: String) {
        runOnUiThread {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
                checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED
            ) {
                requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 103)
                deliverNativeSpeechResult(
                    "",
                    "Please allow Microphone permission in the Android prompt, then tap Tap to Speak again.",
                )
                return@runOnUiThread
            }
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang.ifBlank { "en-IN" })
                putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak expense, e.g. spent 250 on lunch")
            }
            try {
                speechLauncher.launch(intent)
            } catch (e: Exception) {
                android.util.Log.e("MainActivity", "Speech recognizer launch failed", e)
                deliverNativeSpeechResult(
                    "",
                    "Android voice input service is unavailable on this device. Type your phrase or tap a sample below.",
                )
            }
        }
    }

    fun sendSystemNotification(title: String, message: String) {
        val channelId = "moneywise_alerts_v3"
        val notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = android.app.NotificationChannel(
                channelId,
                "MoneyWise Budget Alerts",
                android.app.NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                description = "Critical alerts when user exceeds set budget thresholds"
                enableLights(true)
                lightColor = Color.RED
                enableVibration(true)
                vibrationPattern = longArrayOf(100, 200, 300, 400, 500, 400, 300, 200, 400)
            }
            notificationManager.createNotificationChannel(channel)
        }

        val builder = NotificationCompat.Builder(this, channelId)
            .setSmallIcon(android.R.drawable.stat_notify_error)
            .setContentTitle(title)
            .setContentText(message)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setVibrate(longArrayOf(100, 200, 300, 400, 500, 400, 300, 200, 400))
            .setSound(android.provider.Settings.System.DEFAULT_NOTIFICATION_URI)
            .setAutoCancel(true)
            .setDefaults(NotificationCompat.DEFAULT_ALL)

        try {
            val notificationId = (System.currentTimeMillis() % 100000).toInt()
            notificationManager.notify(notificationId, builder.build())
        } catch (e: Exception) {
            android.util.Log.e("MainActivity", "Failed to trigger system notification", e)
        }
    }

    private fun requestAppPermissions() {
        if (!PermissionHelper.isNotificationServiceEnabled(this)) {
            PermissionHelper.requestNotificationAccess(this)
        }
        if (!PermissionHelper.hasOverlayPermission(this)) {
            PermissionHelper.requestOverlayPermission(this)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            val needed = mutableListOf<String>()
            if (checkSelfPermission(Manifest.permission.RECEIVE_SMS) != PackageManager.PERMISSION_GRANTED ||
                checkSelfPermission(Manifest.permission.SEND_SMS) != PackageManager.PERMISSION_GRANTED
            ) {
                needed.add(Manifest.permission.RECEIVE_SMS)
                needed.add(Manifest.permission.READ_SMS)
                needed.add(Manifest.permission.SEND_SMS)
            }
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                needed.add(Manifest.permission.RECORD_AUDIO)
            }
            if (needed.isNotEmpty()) {
                requestPermissions(needed.toTypedArray(), 101)
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val hasNotify = checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
            if (!hasNotify) {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 102)
            }
        }
    }

    override fun onDestroy() {
        try {
            unregisterReceiver(syncEventsReceiver)
        } catch (_: Exception) {
        }
        super.onDestroy()
    }
}
