package com.moneywise.overlay

import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.PixelFormat
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.TextView
import com.moneywise.R
import com.moneywise.api.ApiClient
import com.moneywise.sync.SyncWorker

class OverlayService : Service() {

    private lateinit var windowManager: WindowManager
    private var overlayView: View? = null
    private val dismissHandler = Handler(Looper.getMainLooper())
    private var autoDismissRunnable: Runnable? = null

    companion object {
        private const val EXTRA_CAPTURE_ID = "capture_id"
        private const val EXTRA_AMOUNT = "amount"
        private const val EXTRA_TYPE = "type"

        fun launch(context: Context, captureId: String, amount: Double, type: String) {
            val intent = Intent(context, OverlayService::class.java).apply {
                putExtra(EXTRA_CAPTURE_ID, captureId)
                putExtra(EXTRA_AMOUNT, amount)
                putExtra(EXTRA_TYPE, type)
            }
            context.startService(intent)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val captureId = intent?.getStringExtra(EXTRA_CAPTURE_ID)
        val amount = intent?.getDoubleExtra(EXTRA_AMOUNT, 0.0) ?: 0.0
        val type = intent?.getStringExtra(EXTRA_TYPE) ?: "debit"
        if (!captureId.isNullOrBlank() && amount > 0.0) {
            showOverlay(captureId, amount, type)
        } else {
            stopSelf()
        }
        return START_NOT_STICKY
    }

    private fun showOverlay(captureId: String, amount: Double, type: String) {
        dismissOverlayView()

        windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        val inflater = LayoutInflater.from(this)
        overlayView = inflater.inflate(R.layout.overlay_categorize, null)

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.CENTER }

        val amountDisplay = if (amount % 1.0 == 0.0) amount.toInt().toString() else amount.toString()
        overlayView?.findViewById<TextView>(R.id.tvAmount)?.text =
            "₹$amountDisplay ${if (type == "debit") "spent" else "received"}"

        overlayView?.findViewById<Button>(R.id.btnNeed)?.setOnClickListener {
            saveCategoryAndSync(captureId, "Need")
            dismiss()
        }
        overlayView?.findViewById<Button>(R.id.btnWant)?.setOnClickListener {
            saveCategoryAndSync(captureId, "Want")
            dismiss()
        }
        overlayView?.findViewById<Button>(R.id.btnSavings)?.setOnClickListener {
            saveCategoryAndSync(captureId, "Savings")
            dismiss()
        }

        windowManager.addView(overlayView, params)

        // Auto-dismiss after 5s; backend stores/keeps it as Uncategorized.
        autoDismissRunnable = Runnable {
            dismiss()
        }
        dismissHandler.postDelayed(autoDismissRunnable!!, 5000)
    }

    private fun saveCategoryAndSync(captureId: String, category: String) {
        val appContext = applicationContext
        ApiClient.applyCategoryToCapture(appContext, captureId, category)
        SyncWorker.enqueue(appContext)
    }

    private fun dismissOverlayView() {
        autoDismissRunnable?.let { dismissHandler.removeCallbacks(it) }
        overlayView?.let {
            if (it.isAttachedToWindow) windowManager.removeView(it)
        }
        overlayView = null
    }

    private fun dismiss() {
        dismissOverlayView()
        stopSelf()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        dismissOverlayView()
    }
}
