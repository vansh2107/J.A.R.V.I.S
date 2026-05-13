package com.example.jarvis_mobile

import android.app.Activity
import android.content.Intent
import io.flutter.plugin.common.MethodCall
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    private val notificationChannelName = "friday/notifications"
    private val deviceChannelName = "friday/device"

    private lateinit var screenshotHelper: FridayScreenshotHelper

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        screenshotHelper = FridayScreenshotHelper(this)

        val notifChannel = MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            notificationChannelName,
        )
        FridayNotificationService.methodChannel = notifChannel

        notifChannel.setMethodCallHandler { call, result ->
            when (call.method) {
                "isPermissionGranted" -> {
                    result.success(
                        FridayNotificationService.isPermissionGranted(applicationContext),
                    )
                }
                "openPermissionSettings" -> {
                    FridayNotificationService.openPermissionSettings(applicationContext)
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            deviceChannelName,
        ).setMethodCallHandler { call, result ->
            val appCtx = applicationContext
            val act: Activity = this@MainActivity
            try {
                when (call.method) {
                    "volumeAdjust" -> {
                        val dir = call.argument<String>("direction") ?: "up"
                        val steps = call.intArg("steps", 1)
                        result.success(FridayDeviceBridge.volumeAdjust(appCtx, dir, steps))
                    }
                    "volumeSetPercent" -> {
                        val pct = call.intArg("percent", 50)
                        result.success(FridayDeviceBridge.volumeSetPercent(appCtx, pct))
                    }
                    "volumeMute" -> {
                        val mute = call.argument<Boolean>("mute") ?: true
                        result.success(FridayDeviceBridge.volumeMute(appCtx, mute))
                    }
                    "brightnessGet" ->
                        result.success(FridayDeviceBridge.brightnessGet(appCtx))
                    "brightnessSetPercent" -> {
                        val pct = call.intArg("percent", 50)
                        result.success(FridayDeviceBridge.brightnessSetPercent(appCtx, pct))
                    }
                    "brightnessSetAuto" -> {
                        val on = call.argument<Boolean>("enabled") ?: true
                        result.success(FridayDeviceBridge.brightnessSetAuto(appCtx, on))
                    }
                    "openWriteSettings" -> {
                        FridayDeviceBridge.openWriteSettings(appCtx)
                        result.success(mapOf("ok" to true))
                    }
                    "wifiSetEnabled" -> {
                        val on = call.argument<Boolean>("enabled") ?: true
                        result.success(FridayDeviceBridge.wifiSetEnabled(appCtx, on))
                    }
                    "wifiStatus" ->
                        result.success(FridayDeviceBridge.wifiStatus(appCtx))
                    "openWifiPanel" -> {
                        FridayDeviceBridge.openWifiPanel(appCtx)
                        result.success(mapOf("ok" to true))
                    }
                    "bluetoothSetEnabled" -> {
                        val on = call.argument<Boolean>("enabled") ?: true
                        result.success(FridayDeviceBridge.bluetoothSetEnabled(appCtx, on))
                    }
                    "bluetoothStatus" ->
                        result.success(FridayDeviceBridge.bluetoothStatus(appCtx))
                    "hotspotSetEnabled" -> {
                        val on = call.argument<Boolean>("enabled") ?: true
                        result.success(FridayDeviceBridge.hotspotSetEnabled(appCtx, on))
                    }
                    "hotspotStatus" ->
                        result.success(FridayDeviceBridge.hotspotStatus(appCtx))
                    "openHotspotSettings" -> {
                        FridayDeviceBridge.openHotspotSettings(appCtx)
                        result.success(mapOf("ok" to true))
                    }
                    "dispatchMediaKey" -> {
                        val action = call.argument<String>("action") ?: "play"
                        result.success(FridayDeviceBridge.dispatchMediaKey(appCtx, action))
                    }
                    "setAlarm" -> {
                        val hour = call.intArg("hour", 7)
                        val minute = call.intArg("minute", 0)
                        val msg = call.argument<String>("message") ?: "JARVIS"
                        result.success(FridayDeviceBridge.setAlarm(act, hour, minute, msg))
                    }
                    "openClockAlarms" ->
                        result.success(FridayDeviceBridge.openClockAlarms(act))
                    "sendSmsIntent" -> {
                        val num = call.argument<String>("number") ?: ""
                        val body = call.argument<String>("body") ?: ""
                        result.success(FridayDeviceBridge.sendSmsIntent(act, num, body))
                    }
                    "openWhatsApp" -> {
                        val phone = call.argument<String>("phoneDigits") ?: ""
                        val text = call.argument<String>("text") ?: ""
                        result.success(FridayDeviceBridge.openWhatsApp(act, phone, text))
                    }
                    "resolveLaunchableApp" -> {
                        val q = call.argument<String>("query") ?: ""
                        result.success(FridayDeviceBridge.resolveLaunchableApp(appCtx, q))
                    }
                    "launchPackage" -> {
                        val pkg = call.argument<String>("package") ?: ""
                        result.success(FridayDeviceBridge.launchPackage(act, pkg))
                    }
                    "connectivitySnapshot" ->
                        result.success(FridayDeviceBridge.connectivitySnapshot(appCtx))
                    "setInterruptionFilter" -> {
                        val on = call.argument<Boolean>("on") ?: true
                        result.success(FridayDeviceBridge.setInterruptionFilter(appCtx, on))
                    }
                    "toggleInterruptionFilter" ->
                        result.success(FridayDeviceBridge.toggleInterruptionFilter(appCtx))
                    "setTimerSeconds" -> {
                        val sec = call.intArg("seconds", 60)
                        result.success(FridayDeviceBridge.setTimerSeconds(act, sec))
                    }
                    "lastKnownFineLocation" ->
                        result.success(FridayDeviceBridge.lastKnownFineLocation(appCtx))
                    "captureScreenshot" ->
                        screenshotHelper.requestCapture(result)
                    else -> result.notImplemented()
                }
            } catch (e: Exception) {
                result.error("DEVICE_ERROR", e.message, null)
            }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == FridayScreenshotHelper.REQ_MEDIA_PROJECTION) {
            screenshotHelper.onActivityResult(requestCode, resultCode, data)
        }
    }
}

/** Flutter may send [Int], [Long], or [Double] for numeric method arguments. */
private fun MethodCall.intArg(key: String, default: Int): Int {
    if (!hasArgument(key)) return default
    val raw = argument<Any>(key) ?: return default
    return when (raw) {
        is Int -> raw
        is Long -> raw.toInt()
        is Double -> raw.toInt()
        is Float -> raw.toInt()
        is String -> raw.toIntOrNull() ?: default
        else -> default
    }
}
