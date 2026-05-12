package com.example.jarvis_mobile

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {

    private val channelName = "friday/notifications"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        // Create the MethodChannel and share it with the notification service
        val channel = MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            channelName,
        )
        FridayNotificationService.methodChannel = channel

        // Handle calls FROM Flutter → Android
        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "isPermissionGranted" -> {
                    result.success(
                        FridayNotificationService.isPermissionGranted(applicationContext)
                    )
                }
                "openPermissionSettings" -> {
                    FridayNotificationService.openPermissionSettings(applicationContext)
                    result.success(null)
                }
                else -> result.notImplemented()
            }
        }
    }
}
