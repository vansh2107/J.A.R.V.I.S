package com.example.jarvis_mobile

import android.app.Notification
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import org.json.JSONObject

/**
 * FridayNotificationService
 * ─────────────────────────
 * Android NotificationListenerService that captures all status bar
 * notifications and forwards them to Flutter via a MethodChannel.
 *
 * Permission required (manual — user must grant in Settings):
 *   Settings → Apps → Special app access → Notification access → FRIDAY
 *
 * Channel: "friday/notifications"
 * Method:  "onNotification"
 * Payload: JSON string with fields:
 *   package_name, app_name, title, content, timestamp_ms, notification_id
 */
class FridayNotificationService : NotificationListenerService() {

    companion object {
        private const val TAG          = "FridayNotifService"
        private const val CHANNEL_NAME = "friday/notifications"

        // Shared reference so MainActivity can reach the channel
        var methodChannel: MethodChannel? = null

        /**
         * Check whether notification access has been granted.
         * Call this from Flutter via MethodChannel before starting the service.
         */
        fun isPermissionGranted(context: Context): Boolean {
            val flat = android.provider.Settings.Secure.getString(
                context.contentResolver,
                "enabled_notification_listeners"
            ) ?: return false
            val cn = ComponentName(context, FridayNotificationService::class.java)
            return flat.contains(cn.flattenToString())
        }

        /**
         * Open the system Notification Access settings screen.
         */
        fun openPermissionSettings(context: Context) {
            val intent = Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
        }
    }

    // ── Service lifecycle ─────────────────────────────────────────────────────

    override fun onListenerConnected() {
        super.onListenerConnected()
        Log.i(TAG, "NotificationListenerService connected")
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        Log.w(TAG, "NotificationListenerService disconnected")
    }

    // ── Notification callbacks ────────────────────────────────────────────────

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        sbn ?: return
        val json = buildPayload(sbn) ?: return
        Log.d(TAG, "Notification posted: ${sbn.packageName}")
        sendToFlutter(json)
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification?) {
        // Not forwarded — we only care about new notifications
    }

    // ── Payload builder ───────────────────────────────────────────────────────

    private fun buildPayload(sbn: StatusBarNotification): String? {
        return try {
            val extras: Bundle = sbn.notification.extras ?: return null

            val title   = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()   ?: ""
            val content = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()    ?: ""
            val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString() ?: ""

            // Use bigText if available (richer content), fall back to content
            val body = bigText.ifEmpty { content }

            // Skip completely empty notifications
            if (title.isEmpty() && body.isEmpty()) return null

            // Resolve human-readable app name
            val appName = try {
                val pm = applicationContext.packageManager
                pm.getApplicationLabel(
                    pm.getApplicationInfo(sbn.packageName, 0)
                ).toString()
            } catch (e: Exception) {
                sbn.packageName
            }

            JSONObject().apply {
                put("package_name",     sbn.packageName)
                put("app_name",         appName)
                put("title",            title)
                put("content",          body)
                put("timestamp_ms",     sbn.postTime)
                put("notification_id",  sbn.id)
                put("is_ongoing",       (sbn.notification.flags and Notification.FLAG_ONGOING_EVENT) != 0)
                put("is_group_summary", (sbn.notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0)
            }.toString()

        } catch (e: Exception) {
            Log.e(TAG, "Failed to build notification payload: ${e.message}")
            null
        }
    }

    // ── Flutter bridge ────────────────────────────────────────────────────────

    private fun sendToFlutter(jsonPayload: String) {
        val channel = methodChannel ?: return
        // Must run on main thread for MethodChannel
        android.os.Handler(android.os.Looper.getMainLooper()).post {
            try {
                channel.invokeMethod("onNotification", jsonPayload)
            } catch (e: Exception) {
                Log.e(TAG, "Failed to invoke Flutter method: ${e.message}")
            }
        }
    }
}
