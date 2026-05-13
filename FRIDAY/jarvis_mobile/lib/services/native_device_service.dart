import 'package:flutter/services.dart';

/// Typed wrapper around the Android `friday/device` [MethodChannel].
///
/// Every method returns a map produced by Kotlin — callers must inspect `ok`,
/// `fallback`, `needs_*` keys and surface honest UX when Android blocks an API.
class NativeDeviceService {
  NativeDeviceService._();

  static const MethodChannel _ch = MethodChannel('friday/device');

  static Future<Map<String, dynamic>> _invoke(
    String method, [
    Map<String, dynamic>? args,
  ]) async {
    try {
      final Object? out = await _ch.invokeMethod<Object?>(method, args);
      if (out is Map) {
        return Map<String, dynamic>.from(
          out.map((k, v) => MapEntry(k.toString(), v)),
        );
      }
      return <String, dynamic>{};
    } on PlatformException catch (e) {
      return <String, dynamic>{
        'ok': false,
        'error': e.message ?? e.code,
      };
    }
  }

  static Future<Map<String, dynamic>> volumeAdjust({
    required String direction,
    int steps = 1,
  }) =>
      _invoke('volumeAdjust', {'direction': direction, 'steps': steps});

  static Future<Map<String, dynamic>> volumeSetPercent(int percent) =>
      _invoke('volumeSetPercent', {'percent': percent});

  static Future<Map<String, dynamic>> volumeMute({required bool mute}) =>
      _invoke('volumeMute', {'mute': mute});

  static Future<Map<String, dynamic>> brightnessGet() =>
      _invoke('brightnessGet');

  static Future<Map<String, dynamic>> brightnessSetPercent(int percent) =>
      _invoke('brightnessSetPercent', {'percent': percent});

  static Future<Map<String, dynamic>> brightnessSetAuto(bool enabled) =>
      _invoke('brightnessSetAuto', {'enabled': enabled});

  static Future<void> openWriteSettings() async {
    await _invoke('openWriteSettings');
  }

  static Future<Map<String, dynamic>> wifiSetEnabled(bool enabled) =>
      _invoke('wifiSetEnabled', {'enabled': enabled});

  static Future<Map<String, dynamic>> wifiStatus() => _invoke('wifiStatus');

  static Future<void> openWifiPanel() async {
    await _invoke('openWifiPanel');
  }

  static Future<Map<String, dynamic>> bluetoothSetEnabled(bool enabled) =>
      _invoke('bluetoothSetEnabled', {'enabled': enabled});

  static Future<Map<String, dynamic>> bluetoothStatus() =>
      _invoke('bluetoothStatus');

  static Future<Map<String, dynamic>> hotspotSetEnabled(bool enabled) =>
      _invoke('hotspotSetEnabled', {'enabled': enabled});

  static Future<Map<String, dynamic>> hotspotStatus() =>
      _invoke('hotspotStatus');

  static Future<void> openHotspotSettings() async {
    await _invoke('openHotspotSettings');
  }

  static Future<Map<String, dynamic>> dispatchMediaKey(String action) =>
      _invoke('dispatchMediaKey', {'action': action});

  static Future<Map<String, dynamic>> setAlarm({
    required int hour,
    required int minute,
    required String message,
  }) =>
      _invoke('setAlarm', {'hour': hour, 'minute': minute, 'message': message});

  static Future<Map<String, dynamic>> openClockAlarms() =>
      _invoke('openClockAlarms');

  static Future<Map<String, dynamic>> setTimerSeconds(int seconds) =>
      _invoke('setTimerSeconds', {'seconds': seconds});

  static Future<Map<String, dynamic>> setInterruptionFilter(bool on) =>
      _invoke('setInterruptionFilter', {'on': on});

  static Future<Map<String, dynamic>> toggleInterruptionFilter() =>
      _invoke('toggleInterruptionFilter');

  static Future<Map<String, dynamic>> sendSmsIntent({
    required String number,
    required String body,
  }) =>
      _invoke('sendSmsIntent', {'number': number, 'body': body});

  static Future<Map<String, dynamic>> openWhatsApp({
    required String phoneDigits,
    required String text,
  }) =>
      _invoke('openWhatsApp', {'phoneDigits': phoneDigits, 'text': text});

  static Future<Map<String, dynamic>> resolveLaunchableApp(String query) =>
      _invoke('resolveLaunchableApp', {'query': query});

  static Future<Map<String, dynamic>> launchPackage(String packageName) =>
      _invoke('launchPackage', {'package': packageName});

  static Future<Map<String, dynamic>> connectivitySnapshot() =>
      _invoke('connectivitySnapshot');

  static Future<Map<String, dynamic>> lastKnownFineLocation() =>
      _invoke('lastKnownFineLocation');

  /// Screen capture — triggers Android MediaProjection consent when required.
  static Future<Map<String, dynamic>> captureScreenshot() =>
      _invoke('captureScreenshot');
}
