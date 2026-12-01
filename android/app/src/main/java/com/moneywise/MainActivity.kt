package com.moneywise

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.NotificationCompat
import com.moneywise.api.ApiClient
import com.moneywise.permissions.PermissionHelper

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView

    private val dashboardUrl: String = BuildConfig.DASHBOARD_URL

    private val reloadReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            runOnUiThread {
                android.util.Log.d("MainActivity", "Reload broadcast received. Force reloading dashboard WebView.")
                webView.evaluateJavascript("javascript:if (window.forceReloadDashboard) { window.forceReloadDashboard(); }", null)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        webView = WebView(this)
        setContentView(webView)

        val settings = webView.settings
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                return false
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

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(
                reloadReceiver,
                IntentFilter("com.moneywise.ACTION_RELOAD_DASHBOARD"),
                RECEIVER_NOT_EXPORTED,
            )
        } else {
            registerReceiver(reloadReceiver, IntentFilter("com.moneywise.ACTION_RELOAD_DASHBOARD"))
        }
    }

    // JavaScript Interface preserving exact bridge method names and signatures
    class WebAppInterface(private val activity: MainActivity) {

        @JavascriptInterface
        fun onLoginSuccess(token: String) {
            ApiClient.saveJwtToken(activity.applicationContext, token)
            android.util.Log.d("MoneyWiseBridge", "Stored session JWT token from WebView.")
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
                lightColor = android.graphics.Color.RED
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
            val hasReceiveSms = checkSelfPermission(Manifest.permission.RECEIVE_SMS) == PackageManager.PERMISSION_GRANTED
            val hasSendSms = checkSelfPermission(Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED
            if (!hasReceiveSms || !hasSendSms) {
                requestPermissions(
                    arrayOf(Manifest.permission.RECEIVE_SMS, Manifest.permission.READ_SMS, Manifest.permission.SEND_SMS),
                    101,
                )
            }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val hasNotify = checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
            if (!hasNotify) {
                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 102)
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack()
        } else {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        try {
            unregisterReceiver(reloadReceiver)
        } catch (_: Exception) {
        }
        super.onDestroy()
    }
}
