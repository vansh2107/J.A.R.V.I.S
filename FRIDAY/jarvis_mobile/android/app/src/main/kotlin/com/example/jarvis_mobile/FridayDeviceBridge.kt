package com.example.jarvis_mobile

import android.annotation.SuppressLint
import android.app.NotificationManager
import android.bluetooth.BluetoothAdapter
import android.content.Context
import android.content.Intent
import android.location.LocationManager
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.Build
import android.provider.AlarmClock
import android.provider.Settings
import android.view.KeyEvent
/**
 * Native Android controls for FRIDAY. Many connectivity APIs are restricted on
 * modern Android; methods return structured maps so Flutter can surface honest UX.
 */
@Suppress("DEPRECATION")
object FridayDeviceBridge {

    /** Same as [Settings.ACTION_WIFI_TETHER_SETTINGS] — string avoids compile-SDK gaps. */
    private const val ACTION_WIFI_TETHER_SETTINGS = "android.settings.WIFI_TETHER_SETTINGS"

    fun volumeAdjust(ctx: Context, direction: String, steps: Int): Map<String, Any> {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val dir = when (direction.lowercase()) {
            "up" -> AudioManager.ADJUST_RAISE
            "down" -> AudioManager.ADJUST_LOWER
            else -> AudioManager.ADJUST_SAME
        }
        repeat(steps.coerceAtLeast(1)) {
            am.adjustStreamVolume(AudioManager.STREAM_MUSIC, dir, AudioManager.FLAG_SHOW_UI)
        }
        val cur = am.getStreamVolume(AudioManager.STREAM_MUSIC)
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        return mapOf(
            "ok" to true,
            "stream_volume" to cur,
            "stream_max" to max,
            "percent" to if (max > 0) ((cur * 100) / max) else 0,
        )
    }

    fun volumeSetPercent(ctx: Context, percent: Int): Map<String, Any> {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        val idx = ((percent.coerceIn(0, 100) / 100f) * max).toInt().coerceIn(0, max)
        am.setStreamVolume(AudioManager.STREAM_MUSIC, idx, AudioManager.FLAG_SHOW_UI)
        return mapOf("ok" to true, "percent" to percent, "index" to idx, "max" to max)
    }

    fun volumeMute(ctx: Context, mute: Boolean): Map<String, Any> {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            val isMuted = am.isStreamMute(AudioManager.STREAM_MUSIC)
            when {
                mute && !isMuted ->
                    am.adjustStreamVolume(
                        AudioManager.STREAM_MUSIC,
                        AudioManager.ADJUST_TOGGLE_MUTE,
                        AudioManager.FLAG_SHOW_UI,
                    )
                !mute && isMuted ->
                    am.adjustStreamVolume(
                        AudioManager.STREAM_MUSIC,
                        AudioManager.ADJUST_TOGGLE_MUTE,
                        AudioManager.FLAG_SHOW_UI,
                    )
            }
        } else {
            am.adjustStreamVolume(
                AudioManager.STREAM_MUSIC,
                AudioManager.ADJUST_TOGGLE_MUTE,
                AudioManager.FLAG_SHOW_UI,
            )
        }
        return mapOf("ok" to true, "requested_mute" to mute)
    }

    fun brightnessGet(ctx: Context): Map<String, Any> {
        return try {
            val cr = ctx.contentResolver
            val v = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS, -1)
            val mode = Settings.System.getInt(cr, Settings.System.SCREEN_BRIGHTNESS_MODE, 0)
            mapOf(
                "ok" to true,
                "brightness_0_255" to v,
                "percent" to if (v >= 0) ((v * 100) / 255) else -1,
                "auto" to (mode == Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC),
            )
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "read_failed"))
        }
    }

    fun brightnessSetPercent(ctx: Context, percent: Int): Map<String, Any> {
        if (!Settings.System.canWrite(ctx)) {
            return mapOf(
                "ok" to false,
                "needs_write_settings" to true,
                "message" to "WRITE_SETTINGS not granted — opening settings.",
            )
        }
        val v = ((percent.coerceIn(0, 100) * 255) / 100).coerceIn(0, 255)
        return try {
            Settings.System.putInt(ctx.contentResolver, Settings.System.SCREEN_BRIGHTNESS, v)
            Settings.System.putInt(
                ctx.contentResolver,
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL,
            )
            mapOf("ok" to true, "percent" to percent)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "write_failed"))
        }
    }

    fun brightnessSetAuto(ctx: Context, enabled: Boolean): Map<String, Any> {
        if (!Settings.System.canWrite(ctx)) {
            return mapOf(
                "ok" to false,
                "needs_write_settings" to true,
                "message" to "WRITE_SETTINGS not granted — opening settings.",
            )
        }
        val mode = if (enabled) {
            Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC
        } else {
            Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL
        }
        return try {
            Settings.System.putInt(
                ctx.contentResolver,
                Settings.System.SCREEN_BRIGHTNESS_MODE,
                mode,
            )
            mapOf("ok" to true, "auto" to enabled)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "write_failed"))
        }
    }

    fun openWriteSettings(ctx: Context) {
        val intent = Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS).apply {
            data = Uri.parse("package:${ctx.packageName}")
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        ctx.startActivity(intent)
    }

    @SuppressLint("MissingPermission")
    fun wifiSetEnabled(ctx: Context, enabled: Boolean): Map<String, Any> {
        val wm = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val ok = try {
            wm.setWifiEnabled(enabled)
        } catch (e: Exception) {
            false
        }
        return if (ok) {
            mapOf("ok" to true, "wifi_enabled" to wm.isWifiEnabled)
        } else {
            openWifiPanel(ctx)
            mapOf(
                "ok" to false,
                "fallback" to true,
                "message" to "Could not toggle Wi‑Fi programmatically on this device — opened Wi‑Fi panel.",
            )
        }
    }

    fun openWifiPanel(ctx: Context) {
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            Intent(Settings.Panel.ACTION_WIFI)
        } else {
            Intent(Settings.ACTION_WIFI_SETTINGS)
        }.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(intent)
    }

    fun wifiStatus(ctx: Context): Map<String, Any> {
        val wm = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val active = cm.activeNetwork
        val caps = active?.let { cm.getNetworkCapabilities(it) }
        val wifiTransport = caps?.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) == true
        return mapOf(
            "wifi_enabled" to wm.isWifiEnabled,
            "wifi_transport_connected" to wifiTransport,
        )
    }

    @SuppressLint("MissingPermission")
    fun bluetoothSetEnabled(ctx: Context, enabled: Boolean): Map<String, Any> {
        val adapter = BluetoothAdapter.getDefaultAdapter()
            ?: return mapOf("ok" to false, "error" to "no_bluetooth_adapter")
        val ok = try {
            if (enabled) adapter.enable() else adapter.disable()
        } catch (e: Exception) {
            false
        }
        if (ok) {
            return mapOf("ok" to true, "enabled" to adapter.isEnabled)
        }
        // Many OEMs / API levels block programmatic BT toggle for third-party apps.
        val intent = Intent(Settings.ACTION_BLUETOOTH_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            ctx.startActivity(intent)
        } catch (_: Exception) {
        }
        return mapOf(
            "ok" to false,
            "fallback" to true,
            "message" to "Bluetooth could not be toggled from the app — opened Bluetooth settings.",
            "enabled" to adapter.isEnabled,
        )
    }

    fun bluetoothStatus(ctx: Context): Map<String, Any> {
        val adapter = BluetoothAdapter.getDefaultAdapter()
            ?: return mapOf("available" to false)
        return mapOf(
            "available" to true,
            "enabled" to adapter.isEnabled,
        )
    }

    fun hotspotSetEnabled(ctx: Context, @Suppress("UNUSED_PARAMETER") enabled: Boolean): Map<String, Any> {
        openHotspotSettings(ctx)
        return mapOf(
            "ok" to false,
            "fallback" to true,
            "message" to "Standard internet hotspot cannot be started by third‑party apps on modern Android — opened tethering settings.",
        )
    }

    fun openHotspotSettings(ctx: Context) {
        val intent = when {
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.N -> {
                Intent(ACTION_WIFI_TETHER_SETTINGS)
            }
            else -> Intent(Settings.ACTION_WIRELESS_SETTINGS)
        }.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            ctx.startActivity(intent)
        } catch (_: Exception) {
            ctx.startActivity(Intent(Settings.ACTION_WIRELESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }

    fun hotspotStatus(ctx: Context): Map<String, Any> {
        val wifi = wifiStatus(ctx)
        return mapOf(
            "wifi_radio_on" to (wifi["wifi_enabled"] == true),
            "note" to "Tethering active state is not exposed reliably to apps — use settings for definitive hotspot status.",
        )
    }

    fun dispatchMediaKey(ctx: Context, action: String): Map<String, Any> {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val code = when (action.lowercase()) {
            "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            "pause" -> KeyEvent.KEYCODE_MEDIA_PAUSE
            "stop" -> KeyEvent.KEYCODE_MEDIA_STOP
            "next" -> KeyEvent.KEYCODE_MEDIA_NEXT
            "previous" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        val down = KeyEvent(KeyEvent.ACTION_DOWN, code)
        val up = KeyEvent(KeyEvent.ACTION_UP, code)
        // dispatchMediaKeyEvent is void on some SDK stubs; always report ok after dispatch.
        am.dispatchMediaKeyEvent(down)
        am.dispatchMediaKeyEvent(up)
        return mapOf("ok" to true, "keycode" to code)
    }

    fun setAlarm(ctx: Context, hour: Int, minute: Int, message: String): Map<String, Any> {
        fun build(pkg: String?): Intent =
            Intent(AlarmClock.ACTION_SET_ALARM).apply {
                if (pkg != null) {
                    setPackage(pkg)
                }
                putExtra(AlarmClock.EXTRA_HOUR, hour)
                putExtra(AlarmClock.EXTRA_MINUTES, minute)
                putExtra(AlarmClock.EXTRA_MESSAGE, message)
                putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }

        val pkgs = listOf(
            null,
            "com.google.android.deskclock",
            "com.android.deskclock",
            "com.sec.android.app.clockpackage",
        )
        for (pkg in pkgs) {
            try {
                ctx.startActivity(build(pkg))
                return mapOf("ok" to true, "used_package" to (pkg ?: "implicit"))
            } catch (_: Exception) {
            }
        }
        return try {
            ctx.startActivity(
                Intent(AlarmClock.ACTION_SHOW_ALARMS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
            mapOf(
                "ok" to true,
                "message" to "Opened alarms app — set $hour:${minute.toString().padStart(2, '0')} manually.",
            )
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "alarm_intent_failed"))
        }
    }

    fun openClockAlarms(ctx: Context): Map<String, Any> {
        val intent = Intent(AlarmClock.ACTION_SHOW_ALARMS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            ctx.startActivity(intent)
            mapOf("ok" to true, "message" to "Opened Clock alarms — cancel manually if needed.")
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "failed"))
        }
    }

    fun sendSmsIntent(ctx: Context, number: String, body: String): Map<String, Any> {
        val uri = Uri.parse("smsto:${Uri.encode(number)}")
        val intent = Intent(Intent.ACTION_SENDTO, uri).apply {
            putExtra("sms_body", body)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            ctx.startActivity(intent)
            mapOf("ok" to true)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "sms_intent_failed"))
        }
    }

    fun openWhatsApp(ctx: Context, phoneE164Digits: String, text: String): Map<String, Any> {
        val uri = Uri.parse(
            "https://wa.me/$phoneE164Digits?text=${Uri.encode(text)}",
        )
        val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return try {
            ctx.startActivity(intent)
            mapOf("ok" to true)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "whatsapp_failed"))
        }
    }

    fun resolveLaunchableApp(ctx: Context, query: String): Map<String, Any> {
        val pm = ctx.packageManager
        val mainIntent = Intent(Intent.ACTION_MAIN, null).apply {
            addCategory(Intent.CATEGORY_LAUNCHER)
        }
        val apps = pm.queryIntentActivities(mainIntent, 0)
        val q = query.trim().lowercase()
        var best: android.content.pm.ResolveInfo? = null
        var bestScore = 0
        for (ri in apps) {
            val label = ri.loadLabel(pm).toString().lowercase()
            val pkg = ri.activityInfo.packageName.lowercase()
            val score = when {
                label == q || pkg == q -> 100
                label.startsWith(q) -> 80
                pkg.startsWith(q) -> 70
                label.contains(q) -> 60
                pkg.contains(q) -> 50
                else -> 0
            }
            if (score > bestScore) {
                bestScore = score
                best = ri
            }
        }
        return if (best != null && bestScore > 0) {
            mapOf(
                "ok" to true,
                "package" to best.activityInfo.packageName,
                "label" to best.loadLabel(pm).toString(),
                "score" to bestScore,
            )
        } else {
            mapOf("ok" to false)
        }
    }

    fun launchPackage(ctx: Context, packageName: String): Map<String, Any> {
        val pm = ctx.packageManager
        val intent = pm.getLaunchIntentForPackage(packageName)?.apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        } ?: return mapOf("ok" to false, "error" to "no_launch_intent")
        return try {
            ctx.startActivity(intent)
            mapOf("ok" to true)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "launch_failed"))
        }
    }

    fun connectivitySnapshot(ctx: Context): Map<String, Any> {
        val wifi = wifiStatus(ctx)
        val bt = bluetoothStatus(ctx)
        return mapOf(
            "wifi" to wifi,
            "bluetooth" to bt,
        )
    }

    fun toggleInterruptionFilter(ctx: Context): Map<String, Any> {
        val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            if (!nm.isNotificationPolicyAccessGranted) {
                val intent = Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                try {
                    ctx.startActivity(intent)
                } catch (_: Exception) {
                }
                return mapOf(
                    "ok" to false,
                    "needs_policy_access" to true,
                    "message" to "Notification policy access required for Do Not Disturb control.",
                )
            }
            val cur = nm.currentInterruptionFilter
            val next = if (cur == NotificationManager.INTERRUPTION_FILTER_ALL) {
                NotificationManager.INTERRUPTION_FILTER_NONE
            } else {
                NotificationManager.INTERRUPTION_FILTER_ALL
            }
            nm.setInterruptionFilter(next)
            return mapOf("ok" to true, "filter" to next)
        }
        return mapOf("ok" to false, "error" to "requires_api_23")
    }

    fun setInterruptionFilter(ctx: Context, on: Boolean): Map<String, Any> {
        val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            if (!nm.isNotificationPolicyAccessGranted) {
                val intent = Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).apply {
                    putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                try {
                    ctx.startActivity(intent)
                } catch (_: Exception) {
                }
                return mapOf(
                    "ok" to false,
                    "needs_policy_access" to true,
                    "message" to "Notification policy access required for Do Not Disturb control.",
                )
            }
            nm.setInterruptionFilter(
                if (on) {
                    NotificationManager.INTERRUPTION_FILTER_NONE
                } else {
                    NotificationManager.INTERRUPTION_FILTER_ALL
                },
            )
            return mapOf("ok" to true, "dnd_like_filter_active" to on)
        }
        return mapOf("ok" to false, "error" to "requires_api_23")
    }

    fun setTimerSeconds(ctx: Context, seconds: Int): Map<String, Any> {
        val intent = Intent(AlarmClock.ACTION_SET_TIMER).apply {
            putExtra(AlarmClock.EXTRA_LENGTH, seconds.coerceAtLeast(1))
            putExtra(AlarmClock.EXTRA_SKIP_UI, false)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            ctx.startActivity(intent)
            mapOf("ok" to true)
        } catch (e: Exception) {
            mapOf("ok" to false, "error" to (e.message ?: "timer_intent_failed"))
        }
    }

    @SuppressLint("MissingPermission")
    fun lastKnownFineLocation(ctx: Context): Map<String, Any> {
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val providers = listOf(
            LocationManager.GPS_PROVIDER,
            LocationManager.NETWORK_PROVIDER,
            LocationManager.PASSIVE_PROVIDER,
        )
        for (p in providers) {
            try {
                val loc = lm.getLastKnownLocation(p) ?: continue
                return mapOf(
                    "ok" to true,
                    "latitude" to loc.latitude,
                    "longitude" to loc.longitude,
                    "provider" to p,
                )
            } catch (_: SecurityException) {
                return mapOf("ok" to false, "error" to "location_permission_denied")
            } catch (_: Exception) {
                continue
            }
        }
        return mapOf(
            "ok" to false,
            "error" to "no_last_known_location",
        )
    }
}
