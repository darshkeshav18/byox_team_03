package com.moneywise.sync

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.moneywise.api.ApiClient
import com.moneywise.api.SavingsWarning
import java.util.concurrent.TimeUnit

class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    companion object {
        private const val WORK_NAME = "moneywise_capture_sync"
        const val ACTION_RELOAD_DASHBOARD = "com.moneywise.ACTION_RELOAD_DASHBOARD"
        const val ACTION_AUTH_EXPIRED = "com.moneywise.ACTION_AUTH_EXPIRED"

        fun enqueue(context: Context) {
            try {
                val constraints = Constraints.Builder()
                    .setRequiredNetworkType(NetworkType.CONNECTED)
                    .build()

                val syncRequest = OneTimeWorkRequestBuilder<SyncWorker>()
                    .setConstraints(constraints)
                    .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 15, TimeUnit.SECONDS)
                    .build()

                WorkManager.getInstance(context.applicationContext)
                    .enqueueUniqueWork(WORK_NAME, ExistingWorkPolicy.APPEND_OR_REPLACE, syncRequest)
            } catch (e: Exception) {
                Log.e("SyncWorker", "Failed to enqueue SyncWorker", e)
            }
        }
    }

    override suspend fun doWork(): Result {
        val appContext = applicationContext
        val outcome = ApiClient.flushQueue(appContext)

        if (outcome.authRequired) {
            notifyAuthExpired(appContext)
            try {
                val intent = Intent(ACTION_AUTH_EXPIRED).apply {
                    setPackage(appContext.packageName)
                }
                appContext.sendBroadcast(intent)
            } catch (e: Exception) {
                Log.e("SyncWorker", "Failed to dispatch ACTION_AUTH_EXPIRED broadcast", e)
            }
            return Result.failure()
        }

        for (warning in outcome.savingsWarnings) {
            dispatchSavingsWarning(appContext, warning)
        }

        if (outcome.syncedCount > 0) {
            try {
                val intent = Intent(ACTION_RELOAD_DASHBOARD).apply {
                    setPackage(appContext.packageName)
                }
                appContext.sendBroadcast(intent)
                Log.d("SyncWorker", "Dispatched ACTION_RELOAD_DASHBOARD after syncing ${outcome.syncedCount} capture(s).")
            } catch (e: Exception) {
                Log.e("SyncWorker", "Failed to dispatch reload broadcast", e)
            }
        }

        return if (outcome.retryNeeded) Result.retry() else Result.success()
    }

    private fun notifyAuthExpired(context: Context) {
        try {
            val channelId = "moneywise_alerts_v3"
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val channel = android.app.NotificationChannel(
                    channelId,
                    "MoneyWise Budget Alerts",
                    android.app.NotificationManager.IMPORTANCE_HIGH,
                )
                nm.createNotificationChannel(channel)
            }
            val builder = NotificationCompat.Builder(context, channelId)
                .setSmallIcon(android.R.drawable.stat_notify_error)
                .setContentTitle("MoneyWise Session Expired")
                .setContentText("Please sign in again to upload your queued transactions.")
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setAutoCancel(true)
            nm.notify(9001, builder.build())
        } catch (e: Exception) {
            Log.e("SyncWorker", "Failed to post auth expired notification", e)
        }
    }

    private fun dispatchSavingsWarning(context: Context, warning: SavingsWarning) {
        if (!warning.triggered) return

        // 1. Dispatch SMS alert if phone number is configured and SEND_SMS permission was granted
        val phone = warning.phoneNumber.trim()
        val hasSendSms = Build.VERSION.SDK_INT < Build.VERSION_CODES.M ||
            context.checkSelfPermission(Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED
        if (phone.isNotEmpty() && warning.smsMessage.isNotBlank() && hasSendSms) {
            try {
                val smsManager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    context.getSystemService(android.telephony.SmsManager::class.java)
                } else {
                    @Suppress("DEPRECATION")
                    android.telephony.SmsManager.getDefault()
                }
                smsManager.sendTextMessage(phone, null, warning.smsMessage, null, null)
                Log.d("SyncWorker", "Dispatched backend-driven savings warning SMS to configured number.")
            } catch (e: Exception) {
                Log.e("SyncWorker", "Failed to send savings warning SMS", e)
            }
        }

        // 2. Also fire native system notification banner from backend savings_warning payload
        try {
            val channelId = "moneywise_alerts_v3"
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val channel = android.app.NotificationChannel(
                    channelId,
                    "MoneyWise Budget Alerts",
                    android.app.NotificationManager.IMPORTANCE_HIGH,
                )
                nm.createNotificationChannel(channel)
            }

            val builder = NotificationCompat.Builder(context, channelId)
                .setSmallIcon(android.R.drawable.stat_notify_error)
                .setContentTitle(warning.notificationTitle)
                .setContentText(warning.notificationBody)
                .setPriority(NotificationCompat.PRIORITY_MAX)
                .setAutoCancel(true)

            nm.notify((System.currentTimeMillis() % 100000).toInt(), builder.build())
        } catch (e: Exception) {
            Log.e("SyncWorker", "Failed to post savings warning notification", e)
        }
    }
}
