package com.moneywise.notifications

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import com.moneywise.api.ApiClient
import com.moneywise.overlay.OverlayService
import com.moneywise.sync.SyncWorker
import java.util.UUID

class NotifListenerService : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val appContext = applicationContext
        if (ApiClient.getJwtToken(appContext).isNullOrBlank()) {
            Log.d("BankNotifListener", "No JWT logged in. Ignoring notification.")
            return
        }

        val pkg = sbn.packageName ?: return
        if (!isAllowedBankPackage(pkg)) return

        val extras = sbn.notification.extras
        val title = extras.getString(Notification.EXTRA_TITLE) ?: ""
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: ""
        val fullText = "$title $text".trim()
        if (fullText.isBlank()) return

        val timestampMs = if (sbn.postTime > 0L) sbn.postTime else System.currentTimeMillis()
        val captureId = UUID.randomUUID().toString()
        val quick = QuickPeek.inspect(fullText)

        ApiClient.enqueueCapture(
            context = appContext,
            captureId = captureId,
            rawText = fullText,
            sourceType = "notification",
            senderOrPackage = pkg,
            timestampMs = timestampMs,
        )
        SyncWorker.enqueue(appContext)

        if (!quick.skip && quick.amount != null && quick.direction == "debit") {
            if (ApiClient.shouldLaunchOverlayForCapture(appContext, quick.amount, quick.direction, timestampMs)) {
                OverlayService.launch(
                    context = appContext,
                    captureId = captureId,
                    amount = quick.amount,
                    type = quick.direction,
                )
            }
        }
    }

    private fun isAllowedBankPackage(pkg: String): Boolean {
        return pkg.equals("com.sbi.SBIFreedomPlus", ignoreCase = true) ||
            pkg.equals("com.snapwork.hdfc", ignoreCase = true) ||
            pkg.equals("com.canarabank.mobility", ignoreCase = true) ||
            pkg.contains("unionbank", ignoreCase = true) ||
            pkg.contains("vyom", ignoreCase = true) ||
            pkg.contains("super.payments", ignoreCase = true) ||
            pkg.contains("super.money", ignoreCase = true) ||
            pkg.contains("supermoney", ignoreCase = true)
    }
}
