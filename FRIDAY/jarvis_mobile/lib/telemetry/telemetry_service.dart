// ignore_for_file: dangling_library_doc_comments
/// telemetry_service.dart
/// Periodically collects device telemetry and sends it to the JARVIS
/// desktop server as STATUS messages over the existing WebSocket connection.
///
/// Collected fields
/// ────────────────
///   battery_pct    : int (0-100)
///   is_charging    : bool
///   wifi_ssid      : str  (empty if disconnected)
///   wifi_connected : bool
///   device_name    : str
///   platform       : "android"
///   app_version    : str
///
/// Usage
/// ─────
///   final telemetry = TelemetryService(conn: _conn, deviceName: 'FRIDAY Android');
///   telemetry.start();    // begins periodic push
///   telemetry.stop();     // cancels timer
///   telemetry.sendNow();  // immediate one-shot push

import 'dart:async';
import 'dart:convert';

import 'package:battery_plus/battery_plus.dart';
import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';

import '../services/native_device_service.dart';
import '../websocket/friday_connection.dart';
import '../websocket/friday_protocol.dart';

class TelemetryService {
  TelemetryService({
    required this.conn,
    required this.deviceName,
    this.appVersion    = '1.0.0',
    this.intervalSecs  = 30,
  });

  final FridayConnection conn;
  final String deviceName;
  final String appVersion;
  final int    intervalSecs;

  final _battery      = Battery();
  final _connectivity = Connectivity();

  Timer? _timer;
  bool   _running = false;

  // ── Lifecycle ──────────────────────────────────────────────────────────────

  /// Start periodic telemetry push.
  /// Sends one snapshot immediately, then every [intervalSecs] seconds.
  void start() {
    if (_running) return;
    _running = true;
    debugPrint('[FRIDAY] TelemetryService started  interval=${intervalSecs}s');
    sendNow();   // immediate first push
    _timer = Timer.periodic(Duration(seconds: intervalSecs), (_) => sendNow());
  }

  /// Stop periodic push.
  void stop() {
    _timer?.cancel();
    _timer   = null;
    _running = false;
    debugPrint('[FRIDAY] TelemetryService stopped');
  }

  /// Collect and send one telemetry snapshot immediately.
  Future<void> sendNow() async {
    if (conn.state.value != FridayConnState.connected) return;

    try {
      final payload = await _collect();
      _sendStatus(payload);
      debugPrint(
        '[FRIDAY] Telemetry sent  '
        'battery=${payload['battery_pct']}%  '
        'charging=${payload['is_charging']}  '
        'wifi=${payload['wifi_ssid']}',
      );
    } catch (e) {
      debugPrint('[FRIDAY] Telemetry collection error: $e');
    }
  }

  // ── Collection ─────────────────────────────────────────────────────────────

  Future<Map<String, dynamic>> _collect() async {
    // Battery
    int  batteryPct  = -1;
    bool isCharging  = false;
    try {
      batteryPct = await _battery.batteryLevel;
      final state = await _battery.batteryState;
      isCharging  = state == BatteryState.charging ||
                    state == BatteryState.full;
    } catch (e) {
      debugPrint('[FRIDAY] Battery read error: $e');
    }

    // Connectivity (Flutter)
    String wifiSsid     = '';
    bool   wifiConnected = false;
    try {
      final results = await _connectivity.checkConnectivity();
      wifiConnected = results.contains(ConnectivityResult.wifi);
      wifiSsid = wifiConnected ? 'connected' : '';
    } catch (e) {
      debugPrint('[FRIDAY] Connectivity read error: $e');
    }

    // Native radio details (Wi‑Fi enabled flag, Bluetooth state)
    bool? wifiEnabledNative;
    bool? bluetoothEnabled;
    try {
      final snap = await NativeDeviceService.connectivitySnapshot();
      final wifi = snap['wifi'] as Map<Object?, Object?>?;
      final bt = snap['bluetooth'] as Map<Object?, Object?>?;
      if (wifi != null) {
        wifiEnabledNative = wifi['wifi_enabled'] as bool?;
        final transport = wifi['wifi_transport_connected'] as bool?;
        if (transport != null && wifiConnected != transport) {
          wifiConnected = transport;
        }
      }
      if (bt != null) {
        bluetoothEnabled = bt['enabled'] as bool?;
      }
    } catch (e) {
      debugPrint('[FRIDAY] Native connectivity snapshot error: $e');
    }

    return {
      'battery_pct':            batteryPct,
      'is_charging':            isCharging,
      'wifi_ssid':              wifiSsid,
      'wifi_connected':         wifiConnected,
      'wifi_enabled_native':    wifiEnabledNative,
      'bluetooth_enabled':      bluetoothEnabled,
      'device_name':            deviceName,
      'platform':               'android',
      'app_version':            appVersion,
    };
  }

  // ── Send ───────────────────────────────────────────────────────────────────

  void _sendStatus(Map<String, dynamic> payload) {
    final msg = {
      'type':      MsgType.status,
      'id':        _uuid(),
      'timestamp': _now(),
      'payload':   payload,
    };
    // Access the internal send via the connection's public interface
    // We use the raw sink through a small extension
    conn.sendRaw(jsonEncode(msg));
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

double _now() => DateTime.now().millisecondsSinceEpoch / 1000.0;

int _uuidCounter = 0;
String _uuid() {
  final r = List<int>.generate(16, (_) =>
      (DateTime.now().microsecondsSinceEpoch + _uuidCounter++) & 0xff);
  r[6] = (r[6] & 0x0f) | 0x40;
  r[8] = (r[8] & 0x3f) | 0x80;
  String hex(int b) => b.toRadixString(16).padLeft(2, '0');
  return '${hex(r[0])}${hex(r[1])}${hex(r[2])}${hex(r[3])}-'
         '${hex(r[4])}${hex(r[5])}-'
         '${hex(r[6])}${hex(r[7])}-'
         '${hex(r[8])}${hex(r[9])}-'
         '${hex(r[10])}${hex(r[11])}${hex(r[12])}'
         '${hex(r[13])}${hex(r[14])}${hex(r[15])}';
}
