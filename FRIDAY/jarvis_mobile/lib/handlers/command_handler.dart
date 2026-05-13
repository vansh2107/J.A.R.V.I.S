// ignore_for_file: dangling_library_doc_comments
/// Dispatches inbound COMMAND messages from the JARVIS desktop server.

import 'dart:async';
import 'dart:developer' show log;

import 'package:flutter/material.dart';

import '../actions/action_result.dart';
import '../permissions/permission_manager.dart';
import '../services/actions/app_launcher_service.dart';
import '../services/actions/call_service.dart';
import '../services/actions/flashlight_service.dart';
import '../services/native_device_service.dart';
import '../websocket/friday_connection.dart';
import '../websocket/friday_protocol.dart';
import 'package:battery_plus/battery_plus.dart';

typedef LogCallback = void Function(String text, Color color);

class CommandHandler {
  CommandHandler._();

  static void handle(
    Map<String, dynamic> msg,
    FridayConnection conn, {
    LogCallback? logCallback,
  }) {
    final cmdId = msg['id'] as String? ?? '';
    final payload = msg['payload'] as Map<String, dynamic>? ?? {};
    final action = payload['action'] as String? ?? '';
    final params = payload['params'] as Map<String, dynamic>? ?? {};

    log(
      'command action=$action params=$params id=${cmdId.length >= 8 ? cmdId.substring(0, 8) : cmdId}',
      name: 'friday',
    );

    Future.microtask(() async {
      try {
        await _dispatch(
          action: action,
          params: params,
          cmdId: cmdId,
          conn: conn,
          logCallback: logCallback,
        );
      } catch (e, st) {
        log('dispatch failed', error: e, stackTrace: st, name: 'friday');
      }
    });
  }

  static Future<void> _dispatch({
    required String action,
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    if (action == 'test') {
      _handleTest(
        params: params,
        cmdId: cmdId,
        conn: conn,
        logCallback: logCallback,
      );
    } else if (action == 'flashlight_on' ||
        action == 'flashlight_off' ||
        action == 'flashlight_toggle') {
      _handleFlashlight(
        action: action,
        cmdId: cmdId,
        conn: conn,
        logCallback: logCallback,
      );
    } else if (action == 'call') {
      _handleCall(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'open_app') {
      _handleOpenApp(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'battery_status') {
      _handleBatteryStatus(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'sms') {
      await _handleSms(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'whatsapp_contact') {
      await _handleWhatsApp(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'volume_up' || action == 'volume_down') {
      await _handleVolumeDelta(
        action: action,
        params: params,
        cmdId: cmdId,
        conn: conn,
        logCallback: logCallback,
      );
    } else if (action == 'volume_set') {
      await _handleVolumeSet(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'volume_mute') {
      await _handleVolumeMute(mute: true, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'volume_unmute') {
      await _handleVolumeMute(mute: false, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'brightness_set') {
      await _handleBrightnessSet(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'brightness_up' || action == 'brightness_down') {
      await _handleBrightnessDelta(action: action, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'brightness_auto_on' ||
        action == 'brightness_auto_off' ||
        action == 'brightness_auto_toggle') {
      await _handleBrightnessAuto(action: action, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'wifi_on') {
      await _handleWifi(on: true, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'wifi_off') {
      await _handleWifi(on: false, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'wifi_toggle') {
      await _handleWifiToggle(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'wifi_status') {
      await _handleWifiStatus(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'bluetooth_on' || action == 'bluetooth_off') {
      await _handleBluetooth(
        on: action == 'bluetooth_on',
        cmdId: cmdId,
        conn: conn,
        logCallback: logCallback,
      );
    } else if (action == 'bluetooth_toggle') {
      await _handleBluetoothToggle(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'bluetooth_status') {
      await _handleBluetoothStatus(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'hotspot_on' || action == 'hotspot_off') {
      await _handleHotspot(
        on: action == 'hotspot_on',
        cmdId: cmdId,
        conn: conn,
        logCallback: logCallback,
      );
    } else if (action == 'hotspot_toggle') {
      await _handleHotspotToggle(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'hotspot_status') {
      await _handleHotspotStatus(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'dnd_on' || action == 'dnd_off') {
      await _handleDnd(on: action == 'dnd_on', cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'dnd_toggle') {
      await _handleDndToggle(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'screenshot') {
      await _handleScreenshot(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'alarm_set') {
      await _handleAlarmSet(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'alarm_cancel') {
      await _handleAlarmCancel(cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'timer_set') {
      await _handleTimerSet(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'media_play' ||
        action == 'media_pause' ||
        action == 'media_stop' ||
        action == 'media_next' ||
        action == 'media_previous') {
      await _handleMedia(action: action, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else if (action == 'location_share') {
      await _handleLocationShare(params: params, cmdId: cmdId, conn: conn, logCallback: logCallback);
    } else {
      log('unknown action=$action', name: 'friday');
      logCallback?.call('✗ Unknown action: $action', const Color(0xFFFF4444));
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.failed,
        message: 'Unknown action: $action',
      );
    }
  }

  // ── Native result mapping ─────────────────────────────────────────────────

  static (String status, String message) _interpretNative(
    Map<String, dynamic> m, {
    required String successMsg,
  }) {
    if (m['needs_write_settings'] == true) {
      return (
        ResultStatus.denied,
        m['message']?.toString() ?? 'WRITE_SETTINGS permission required for brightness.',
      );
    }
    if (m['needs_policy_access'] == true) {
      return (
        ResultStatus.denied,
        m['message']?.toString() ?? 'Notification policy access required.',
      );
    }
    if (m['fallback'] == true) {
      return (
        ResultStatus.ok,
        m['message']?.toString() ?? successMsg,
      );
    }
    if (m['ok'] == true) {
      return (ResultStatus.ok, successMsg);
    }
    return (
      ResultStatus.failed,
      m['error']?.toString() ?? m['message']?.toString() ?? 'Device bridge error',
    );
  }

  static void _sendNative(
    FridayConnection conn,
    String cmdId,
    Map<String, dynamic> m,
    String okMsg, {
    Map<String, dynamic>? extraData,
    LogCallback? logCallback,
  }) {
    final (st, msg) = _interpretNative(m, successMsg: okMsg);
    logCallback?.call(
      st == ResultStatus.ok ? '✓ $msg' : '✗ $msg',
      Color(st == ResultStatus.ok ? 0xFF00FF99 : 0xFFFF4444),
    );
    conn.sendResult(commandId: cmdId, status: st, message: msg, data: extraData);
  }

  // ── Volume ──────────────────────────────────────────────────────────────

  static Future<void> _handleVolumeDelta({
    required String action,
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final steps = (params['steps'] as num?)?.toInt() ?? 1;
    final dir = action == 'volume_up' ? 'up' : 'down';
    final m = await NativeDeviceService.volumeAdjust(direction: dir, steps: steps);
    _sendNative(conn, cmdId, m, 'Volume adjusted.', logCallback: logCallback);
  }

  static Future<void> _handleVolumeSet({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final level = (params['level'] as num?)?.toInt() ?? 50;
    final m = await NativeDeviceService.volumeSetPercent(level.clamp(0, 100));
    _sendNative(conn, cmdId, m, 'Volume set.', logCallback: logCallback);
  }

  static Future<void> _handleVolumeMute({
    required bool mute,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.volumeMute(mute: mute);
    _sendNative(conn, cmdId, m, mute ? 'Muted.' : 'Unmuted.', logCallback: logCallback);
  }

  // ── Brightness ───────────────────────────────────────────────────────────

  static Future<void> _handleBrightnessSet({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final level = (params['level'] as num?)?.toInt() ?? 80;
    var m = await NativeDeviceService.brightnessSetPercent(level.clamp(0, 100));
    if (m['needs_write_settings'] == true) {
      await NativeDeviceService.openWriteSettings();
    }
    _sendNative(conn, cmdId, m, 'Brightness updated.', logCallback: logCallback);
  }

  static Future<void> _handleBrightnessDelta({
    required String action,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final cur = await NativeDeviceService.brightnessGet();
    final pct = (cur['percent'] as num?)?.toInt() ?? 50;
    final delta = action == 'brightness_up' ? 10 : -10;
    final next = (pct + delta).clamp(0, 100);
    var m = await NativeDeviceService.brightnessSetPercent(next);
    if (m['needs_write_settings'] == true) {
      await NativeDeviceService.openWriteSettings();
    }
    _sendNative(conn, cmdId, m, 'Brightness adjusted.', logCallback: logCallback);
  }

  static Future<void> _handleBrightnessAuto({
    required String action,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    bool enabled;
    if (action == 'brightness_auto_toggle') {
      final cur = await NativeDeviceService.brightnessGet();
      final auto = cur['auto'] == true;
      enabled = !auto;
    } else {
      enabled = action == 'brightness_auto_on';
    }
    var m = await NativeDeviceService.brightnessSetAuto(enabled);
    if (m['needs_write_settings'] == true) {
      await NativeDeviceService.openWriteSettings();
    }
    _sendNative(conn, cmdId, m, 'Adaptive brightness updated.', logCallback: logCallback);
  }

  // ── Wi‑Fi / Bluetooth / Hotspot ─────────────────────────────────────────

  static Future<void> _handleWifi({
    required bool on,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.wifiSetEnabled(on);
    _sendNative(conn, cmdId, m, on ? 'Wi-Fi on.' : 'Wi-Fi off.', logCallback: logCallback);
  }

  static Future<void> _handleWifiToggle({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final st = await NativeDeviceService.wifiStatus();
    final on = st['wifi_enabled'] != true;
    final m = await NativeDeviceService.wifiSetEnabled(on);
    _sendNative(conn, cmdId, m, 'Wi-Fi toggled.', logCallback: logCallback);
  }

  static Future<void> _handleWifiStatus({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.wifiStatus();
    final msg =
        'Wi-Fi radio: ${m['wifi_enabled']}, connected transport: ${m['wifi_transport_connected']}';
    conn.sendResult(
      commandId: cmdId,
      status: ResultStatus.ok,
      message: msg,
      data: m,
    );
    logCallback?.call('✓ $msg', const Color(0xFF00FF99));
  }

  static Future<void> _handleBluetooth({
    required bool on,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    await FridayPermissionManager.bluetoothConnect();
    final m = await NativeDeviceService.bluetoothSetEnabled(on);
    _sendNative(conn, cmdId, m, on ? 'Bluetooth on.' : 'Bluetooth off.', logCallback: logCallback);
  }

  static Future<void> _handleBluetoothToggle({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    await FridayPermissionManager.bluetoothConnect();
    final st = await NativeDeviceService.bluetoothStatus();
    final on = st['enabled'] != true;
    final m = await NativeDeviceService.bluetoothSetEnabled(on);
    _sendNative(conn, cmdId, m, 'Bluetooth toggled.', logCallback: logCallback);
  }

  static Future<void> _handleBluetoothStatus({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.bluetoothStatus();
    final msg = 'Bluetooth enabled: ${m['enabled']}, available: ${m['available']}';
    conn.sendResult(commandId: cmdId, status: ResultStatus.ok, message: msg, data: m);
    logCallback?.call('✓ $msg', const Color(0xFF00FF99));
  }

  static Future<void> _handleHotspot({
    required bool on,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.hotspotSetEnabled(on);
    _sendNative(conn, cmdId, m, 'Hotspot settings opened.', logCallback: logCallback);
  }

  static Future<void> _handleHotspotToggle({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    await NativeDeviceService.openHotspotSettings();
    conn.sendResult(
      commandId: cmdId,
      status: ResultStatus.ok,
      message:
          'Opened tethering settings. Android blocks reliable hotspot toggling for third-party apps.',
    );
    logCallback?.call('✓ Hotspot settings opened', const Color(0xFF00FF99));
  }

  static Future<void> _handleHotspotStatus({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.hotspotStatus();
    final msg = m['note']?.toString() ?? 'Hotspot status is OEM-dependent.';
    conn.sendResult(commandId: cmdId, status: ResultStatus.ok, message: msg, data: m);
    logCallback?.call('✓ $msg', const Color(0xFF00FF99));
  }

  // ── DND ─────────────────────────────────────────────────────────────────

  static Future<void> _handleDnd({
    required bool on,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.setInterruptionFilter(on);
    _sendNative(conn, cmdId, m, 'Do Not Disturb updated.', logCallback: logCallback);
  }

  static Future<void> _handleDndToggle({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.toggleInterruptionFilter();
    _sendNative(conn, cmdId, m, 'Do Not Disturb toggled.', logCallback: logCallback);
  }

  // ── Screenshot ────────────────────────────────────────────────────────────

  static Future<void> _handleScreenshot({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    logCallback?.call('Screenshot: requesting capture…', const Color(0xFFFFAA00));
    final m = await NativeDeviceService.captureScreenshot();
    if (m['path'] != null) {
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.ok,
        message: 'Screenshot saved.',
        data: m,
      );
      logCallback?.call('✓ Screenshot saved', const Color(0xFF00FF99));
      return;
    }
    final (st, msg) = _interpretNative(m, successMsg: 'Screenshot saved.');
    conn.sendResult(commandId: cmdId, status: st, message: msg, data: m);
  }

  // ── Alarm / timer ─────────────────────────────────────────────────────────

  static Future<void> _handleAlarmSet({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final timeRaw = params['time'] as String? ?? '07:00';
    final label = params['label'] as String? ?? 'JARVIS alarm';
    final (hour, minute) = parseAlarmTime(timeRaw);
    final m = await NativeDeviceService.setAlarm(hour: hour, minute: minute, message: label);
    _sendNative(conn, cmdId, m, 'Alarm intent sent.', logCallback: logCallback);
  }

  static Future<void> _handleAlarmCancel({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final m = await NativeDeviceService.openClockAlarms();
    _sendNative(conn, cmdId, m, 'Opened alarms.', logCallback: logCallback);
  }

  static Future<void> _handleTimerSet({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final secs = (params['duration_seconds'] as num?)?.toInt() ?? 300;
    final m = await NativeDeviceService.setTimerSeconds(secs);
    _sendNative(conn, cmdId, m, 'Timer intent sent.', logCallback: logCallback);
  }

  /// Parses common spoken alarm fragments after routing on the desktop.
  static (int hour, int minute) parseAlarmTime(String raw) {
    var s = raw.trim().toLowerCase();
    // Strip leading "at" / "for" from routed fragments like "at 7am"
    s = s.replaceFirst(RegExp(r'^(at|for)\s+'), '');
    // "7:30am" / "7:30 pm" (optional space before am/pm)
    final compact = RegExp(
      r'^(\d{1,2}):(\d{2})\s*(am|pm)\s*$',
      caseSensitive: false,
    ).firstMatch(s);
    if (compact != null) {
      var h = int.parse(compact.group(1)!);
      final mn = int.parse(compact.group(2)!);
      final ap = compact.group(3)!.toLowerCase();
      if (ap == 'pm' && h < 12) {
        h += 12;
      }
      if (ap == 'am' && h == 12) {
        h = 0;
      }
      return (h.clamp(0, 23), mn.clamp(0, 59));
    }
    final colon = RegExp(r'^(\d{1,2}):(\d{2})\s*(am|pm)?\s*$', caseSensitive: false).firstMatch(s);
    if (colon != null) {
      var h = int.parse(colon.group(1)!);
      final mn = int.parse(colon.group(2)!);
      final ap = colon.group(3)?.toLowerCase();
      if (ap == 'pm' && h < 12) {
        h += 12;
      }
      if (ap == 'am' && h == 12) {
        h = 0;
      }
      return (h.clamp(0, 23), mn.clamp(0, 59));
    }
    final ampm = RegExp(r'^(\d{1,2})\s*(am|pm)\s*$', caseSensitive: false).firstMatch(s);
    if (ampm != null) {
      var h = int.parse(ampm.group(1)!);
      final ap = ampm.group(2)!.toLowerCase();
      if (ap == 'pm' && h < 12) {
        h += 12;
      }
      if (ap == 'am' && h == 12) {
        h = 0;
      }
      return (h.clamp(0, 23), 0);
    }
    final digit = RegExp(r'^(\d{1,2})$').firstMatch(s);
    if (digit != null) {
      final h = int.parse(digit.group(1)!);
      return (h.clamp(0, 23), 0);
    }
    return (7, 0);
  }

  // ── Media keys ────────────────────────────────────────────────────────────

  static Future<void> _handleMedia({
    required String action,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final map = {
      'media_play': 'play',
      'media_pause': 'pause',
      'media_stop': 'stop',
      'media_next': 'next',
      'media_previous': 'previous',
    };
    final key = map[action] ?? 'play';
    final m = await NativeDeviceService.dispatchMediaKey(key);
    _sendNative(conn, cmdId, m, 'Media key sent.', logCallback: logCallback);
  }

  // ── Messaging ─────────────────────────────────────────────────────────────

  static Future<void> _handleSms({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final contact = params['contact'] as String? ?? '';
    final body = params['message'] as String? ?? '';
    String? num = await ContactResolver.resolve(contact);
    num ??= contact.replaceAll(RegExp(r'\s'), '');
    await FridayPermissionManager.sms();
    final m = await NativeDeviceService.sendSmsIntent(number: num, body: body);
    _sendNative(conn, cmdId, m, 'SMS composer opened.', logCallback: logCallback);
  }

  static Future<void> _handleWhatsApp({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final contact = params['contact'] as String? ?? '';
    final text = params['message'] as String? ?? '';
    String? num = await ContactResolver.resolve(contact);
    num ??= contact;
    final digits = num.replaceAll(RegExp(r'\D'), '');
    if (digits.isEmpty) {
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.failed,
        message: 'Could not resolve a phone number for WhatsApp.',
      );
      return;
    }
    final m = await NativeDeviceService.openWhatsApp(phoneDigits: digits, text: text);
    _sendNative(conn, cmdId, m, 'WhatsApp opened.', logCallback: logCallback);
  }

  // ── Location share ───────────────────────────────────────────────────────

  static Future<void> _handleLocationShare({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) async {
    final contact = params['contact'] as String? ?? '';
    final granted = await FridayPermissionManager.location();
    if (!granted) {
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.denied,
        message: 'Location permission denied.',
      );
      return;
    }
    final loc = await NativeDeviceService.lastKnownFineLocation();
    if (loc['ok'] != true) {
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.failed,
        message: loc['error']?.toString() ?? 'Location unavailable.',
      );
      return;
    }
    final lat = loc['latitude'];
    final lng = loc['longitude'];
    final url = 'https://maps.google.com/?q=$lat,$lng';
    String? num = await ContactResolver.resolve(contact);
    num ??= contact.replaceAll(RegExp(r'\s'), '');
    final body = 'Here is my location: $url';
    final m = await NativeDeviceService.sendSmsIntent(number: num, body: body);
    _sendNative(conn, cmdId, m, 'SMS with maps link prepared.', logCallback: logCallback);
  }

  // ── Legacy handlers (flashlight, call, app, battery, test) ───────────────

  static void _handleFlashlight({
    required String action,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    logCallback?.call('⚡ $action …', const Color(0xFFFFAA00));
    final service = FlashlightService.instance;
    Future<ActionResult> call;
    switch (action) {
      case 'flashlight_on':
        call = service.turnOn();
      case 'flashlight_off':
        call = service.turnOff();
      case 'flashlight_toggle':
        call = service.toggle();
      default:
        call = service.toggle();
    }
    call.then((result) {
      logCallback?.call(result.message, Color(result.isOk ? 0xFF00FF99 : 0xFFFF4444));
      conn.sendResult(commandId: cmdId, status: result.status, message: result.message);
    }).catchError((Object e) {
      conn.sendResult(commandId: cmdId, status: ResultStatus.failed, message: '$e');
    });
  }

  static void _handleOpenApp({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final appName = params['name'] as String? ?? '';
    AppLauncherService.launch(appName).then((result) {
      logCallback?.call(result.message, Color(result.isOk ? 0xFF00FF99 : 0xFFFF4444));
      conn.sendResult(commandId: cmdId, status: result.status, message: result.message);
    }).catchError((Object e) {
      conn.sendResult(commandId: cmdId, status: ResultStatus.failed, message: '$e');
    });
  }

  static void _handleCall({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final contact = params['contact'] as String? ?? '';
    CallService.call(contact).then((result) {
      conn.sendResult(commandId: cmdId, status: result.status, message: result.message);
    }).catchError((Object e) {
      conn.sendResult(commandId: cmdId, status: ResultStatus.failed, message: '$e');
    });
  }

  static void _handleBatteryStatus({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final battery = Battery();
    Future.wait([battery.batteryLevel, battery.batteryState]).then((results) {
      final pct = results[0] as int;
      final state = results[1] as BatteryState;
      final charging = state == BatteryState.charging || state == BatteryState.full;
      final label = charging ? 'charging' : 'not charging';
      final message = 'Battery is at $pct%, $label';
      conn.sendResult(
        commandId: cmdId,
        status: ResultStatus.ok,
        message: message,
        data: {'battery_pct': pct, 'is_charging': charging},
      );
      logCallback?.call(message, const Color(0xFF00FF99));
    }).catchError((Object e) {
      conn.sendResult(commandId: cmdId, status: ResultStatus.failed, message: '$e');
    });
  }

  static void _handleTest({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final message = params['message'] as String? ?? 'Hello from JARVIS';
    logCallback?.call('TEST: $message', const Color(0xFF00FF99));
    conn.sendResult(
      commandId: cmdId,
      status: ResultStatus.ok,
      message: 'Test received on ${DateTime.now().toIso8601String()}',
    );
  }
}
