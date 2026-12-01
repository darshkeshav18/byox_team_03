package com.moneywise.notifications

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import android.util.Log
import com.moneywise.api.ApiClient
import com.moneywise.overlay.OverlayService
import com.moneywise.sync.SyncWorker
import java.util.UUID

class SmsReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        val appContext = context.applicationContext
        if (ApiClient.getJwtToken(appContext).isNullOrBlank()) {
            Log.d("SmsReceiver", "No JWT logged in. Ignoring SMS.")
            return
        }

        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return

        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent)
        for (sms in messages) {
            val sender = sms.displayOriginatingAddress ?: ""
            val messageBody = sms.displayMessageBody ?: ""
            if (!isAllowedBankSender(sender) || messageBody.isBlank()) continue

            val timestampMs = if (sms.timestampMillis > 0L) sms.timestampMillis else System.currentTimeMillis()
            val captureId = UUID.randomUUID().toString()
            val quick = QuickPeek.inspect(messageBody)

            ApiClient.enqueueCapture(
                context = appContext,
                captureId = captureId,
                rawText = messageBody,
                sourceType = "sms",
                senderOrPackage = sender,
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
    }

    private fun isAllowedBankSender(sender: String): Boolean {
        return sender.contains("canbnk", ignoreCase = true) ||
            sender.contains("canara", ignoreCase = true) ||
            sender.contains("hdfcbk", ignoreCase = true) ||
            sender.contains("hdfc", ignoreCase = true) ||
            sender.contains("sbi", ignoreCase = true) ||
            sender.contains("union", ignoreCase = true) ||
            sender.contains("ubin", ignoreCase = true) ||
            sender.contains("ubi", ignoreCase = true)
    }
}
