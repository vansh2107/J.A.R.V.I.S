// ignore_for_file: dangling_library_doc_comments
/// notification_service.dart
/// Flutter bridge between the Kotlin NotificationListenerService and
/// the JARVIS WebSocket connection.
///
/// Responsibilities
/// ────────────────
/// • Receive raw notification JSON from Kotlin via MethodChannel
/// • Parse into NotificationModel
/// • Run through NotificationFilter (drop spam / redact sensitive)
/// • Serialise and send to desktop via conn.sendRaw()
/// • Check / request notification access permission
/// • Expose permission state as ValueNotifier for the UI
///
/// Usage
/// ─────
///   final svc = NotificationService(conn: _conn);
///   await svc.init();          // check permission, set up channel
///   svc.start();               // begin forwarding
///   svc.stop();                // pause forwarding (channel stays open)

import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../websocket/friday_connection.dart';
import '../websocket/friday_protocol.dart';
import 'notification_filter.dart';
import 'notification_model.dart';

class NotificationService {
  NotificationService({required this.conn});

  final FridayConnection conn;

  static const _channel = MethodChannel('friday/notifications');
  static const _filter  = NotificationFilter();

  // ── Public state ───────────────────────────────────────────────────────────
  final hasPermission = ValueNotifier<bool>(false);

  bool _active = false;
  int  _sentCount   = 0;
  int  _droppedCount = 0;

  // ── Lifecycle ──────────────────────────────────────────────────────────────

  /// Check permission and register the MethodChannel handler.
  /// Call once after the widget tree is ready.
  Future<void> init() async {
    await _checkPermission();
    _channel.setMethodCallHandler(_onMethodCall);
    debugPrint('[FRIDAY] NotificationService initialised  '
        'permission=${hasPermission.value}');
  }

  /// Start forwarding notifications to JARVIS.
  void start() {
    _active = true;
    debugPrint('[FRIDAY] NotificationService started');
  }

  /// Pause forwarding (channel stays registered).
  void stop() {
    _active = false;
    debugPrint('[FRIDAY] NotificationService stopped  '
        'sent=$_sentCount  dropped=$_droppedCount');
  }

  // ── Permission ─────────────────────────────────────────────────────────────

  Future<void> _checkPermission() async {
    try {
      final granted = await _channel.invokeMethod<bool>('isPermissionGranted') ?? false;
      hasPermission.value = granted;
    } catch (e) {
      debugPrint('[FRIDAY] Permission check error: $e');
      hasPermission.value = false;
    }
  }

  /// Open the system Notification Access settings screen.
  /// Call this when the user taps "Grant Permission" in the UI.
  Future<void> requestPermission() async {
    try {
      await _channel.invokeMethod('openPermissionSettings');
      // Re-check after returning from settings (user may have granted it)
      await Future.delayed(const Duration(seconds: 1));
      await _checkPermission();
    } catch (e) {
      debugPrint('[FRIDAY] openPermissionSettings error: $e');
    }
  }

  // ── MethodChannel handler ─────────────────────────────────────────────────

  Future<dynamic> _onMethodCall(MethodCall call) async {
    if (call.method != 'onNotification') return;
    if (!_active) return;
    if (conn.state.value != FridayConnState.connected) return;

    final raw = call.arguments as String?;
    if (raw == null || raw.isEmpty) return;

    NotificationModel notif;
    try {
      final json = jsonDecode(raw) as Map<String, dynamic>;
      notif = NotificationModel.fromJson(json);
    } catch (e) {
      debugPrint('[FRIDAY] Notification parse error: $e');
      return;
    }

    // Filter
    final filtered = _filter.filter(notif);
    if (filtered == null) {
      _droppedCount++;
      debugPrint('[FRIDAY] Notification dropped  app=${notif.appName}  '
          'title="${notif.title}"');
      return;
    }

    // Send
    _sendNotification(filtered);
    _sentCount++;
    debugPrint('[FRIDAY] Notification forwarded  app=${filtered.appName}  '
        'title="${filtered.title}"  '
        'content="${filtered.content.length > 50 ? "${filtered.content.substring(0, 50)}…" : filtered.content}"');
  }

  // ── WebSocket send ────────────────────────────────────────────────────────

  void _sendNotification(NotificationModel n) {
    final msg = {
      'type':      MsgType.notification,
      'id':        _uuid(),
      'timestamp': _now(),
      'payload':   n.toJson(),
    };
    conn.sendRaw(jsonEncode(msg));
  }

  // ── Stats ─────────────────────────────────────────────────────────────────

  Map<String, int> get stats => {
    'sent':    _sentCount,
    'dropped': _droppedCount,
  };
}

// ── Helpers ───────────────────────────────────────────────────────────────────

double _now() => DateTime.now().millisecondsSinceEpoch / 1000.0;

int _nc = 0;
String _uuid() {
  final r = List<int>.generate(16, (_) =>
      (DateTime.now().microsecondsSinceEpoch + _nc++) & 0xff);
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
