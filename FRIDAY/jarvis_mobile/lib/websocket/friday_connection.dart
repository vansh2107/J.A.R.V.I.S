// ignore_for_file: dangling_library_doc_comments
/// friday_connection.dart
/// WebSocket client for the FRIDAY subsystem.
///
/// Responsibilities:
///   • Connect to the desktop JARVIS WebSocket server
///   • Complete the HELLO / WELCOME handshake
///   • Respond to PING with PONG (heartbeat)
///   • Deliver inbound COMMAND messages to registered handlers
///   • Auto-reconnect with exponential back-off on disconnect
///   • Expose connection state as a ValueNotifier for the UI
///
/// Usage:
///   final conn = FridayConnection(host: '192.168.1.x', port: 8765);
///   conn.onCommand = (msg) => CommandHandler.handle(msg, context);
///   conn.connect();

import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/io.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'friday_protocol.dart';

// ── Connection state ──────────────────────────────────────────────────────────

enum FridayConnState {
  disconnected,
  connecting,
  handshaking,
  connected,
  reconnecting,
}

// ── Config ────────────────────────────────────────────────────────────────────

class FridayConfig {
  final String host;
  final int    port;
  final String token;
  final String deviceName;
  final String deviceId;

  const FridayConfig({
    required this.host,
    required this.port,
    required this.token,
    required this.deviceName,
    required this.deviceId,
  });

  String get wsUrl => 'ws://$host:$port/ws';
}

// ── Connection ────────────────────────────────────────────────────────────────

class FridayConnection {
  FridayConnection({required this.config});

  final FridayConfig config;

  // ── Public state ───────────────────────────────────────────────────────────
  final state = ValueNotifier<FridayConnState>(FridayConnState.disconnected);

  /// Called for every inbound COMMAND message.
  // ignore: unintended_html_in_doc_comment
  /// Signature: (Map[String, dynamic] message) -&gt; void
  void Function(Map<String, dynamic>)? onCommand;

  /// Called when connection state changes — useful for logging.
  void Function(FridayConnState)? onStateChange;

  // ── Private ────────────────────────────────────────────────────────────────
  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  Timer? _reconnectTimer;
  int _reconnectAttempt = 0;
  static const int _maxReconnectDelay = 30; // seconds cap
  bool _disposed = false;

  // ── Lifecycle ──────────────────────────────────────────────────────────────

  /// Start connecting. Safe to call multiple times.
  void connect() {
    if (_disposed) return;
    if (state.value == FridayConnState.connected ||
        state.value == FridayConnState.connecting ||
        state.value == FridayConnState.handshaking) {
      return;
    }
    _doConnect();
  }

  /// Permanently close — call on app dispose.
  void dispose() {
    _disposed = true;
    _reconnectTimer?.cancel();
    _sub?.cancel();
    _channel?.sink.close();
    state.dispose();
  }

  // ── Internal connect ───────────────────────────────────────────────────────

  Future<void> _doConnect() async {
    _setState(FridayConnState.connecting);
    debugPrint('[FRIDAY] Connecting to ${config.wsUrl}');

    try {
      _channel = IOWebSocketChannel.connect(
        Uri.parse(config.wsUrl),
        connectTimeout: const Duration(seconds: 10),
      );

      _setState(FridayConnState.handshaking);

      // Send HELLO immediately
      _send(buildHello(
        deviceId:   config.deviceId,
        deviceName: config.deviceName,
        token:      config.token,
      ));
      debugPrint('[FRIDAY] HELLO sent');

      // Subscribe to inbound messages
      _sub = _channel!.stream.listen(
        _onMessage,
        onError: _onError,
        onDone:  _onDone,
        cancelOnError: false,
      );

    } catch (e) {
      debugPrint('[FRIDAY] Connect error: $e');
      _scheduleReconnect();
    }
  }

  // ── Message handling ───────────────────────────────────────────────────────

  void _onMessage(dynamic raw) {
    Map<String, dynamic> msg;
    try {
      msg = jsonDecode(raw as String) as Map<String, dynamic>;
    } catch (e) {
      debugPrint('[FRIDAY] Bad JSON: $e');
      return;
    }

    final type = msg['type'] as String? ?? '';
    final id   = msg['id']   as String? ?? '';
    debugPrint('[FRIDAY] ← $type  id=${id.substring(0, 8)}');

    switch (type) {
      case MsgType.welcome:
        _onWelcome(msg);
        break;
      case MsgType.reject:
        _onReject(msg);
        break;
      case MsgType.ping:
        _onPing(msg);
        break;
      case MsgType.command:
        _onCommandMsg(msg);
        break;
      case MsgType.error:
        debugPrint('[FRIDAY] Server error: ${msg['payload']}');
        break;
      default:
        debugPrint('[FRIDAY] Unhandled type: $type');
    }
  }

  void _onWelcome(Map<String, dynamic> msg) {
    _reconnectAttempt = 0;
    _setState(FridayConnState.connected);
    final payload = msg['payload'] as Map<String, dynamic>? ?? {};
    debugPrint(
      '[FRIDAY] ✓ Connected  server=${payload['server']}  '
      'heartbeat=${payload['heartbeat_interval']}s',
    );
  }

  void _onReject(Map<String, dynamic> msg) {
    final payload = msg['payload'] as Map<String, dynamic>? ?? {};
    final reason  = payload['reason'] as String? ?? 'unknown';
    debugPrint('[FRIDAY] ✗ Rejected: $reason');
    _setState(FridayConnState.disconnected);
    // Don't reconnect on auth failure — token is wrong
  }

  void _onPing(Map<String, dynamic> msg) {
    final pingId = msg['id'] as String? ?? '';
    _send(buildPong(pingId));
    final shortId = pingId.length >= 8 ? pingId.substring(0, 8) : pingId;
    debugPrint('[FRIDAY] PING → PONG  ref=$shortId');
  }

  void _onCommandMsg(Map<String, dynamic> msg) {
    final cmdId   = msg['id'] as String? ?? '';
    final payload = msg['payload'] as Map<String, dynamic>? ?? {};
    final action  = payload['action'] as String? ?? '';
    final shortId = cmdId.length >= 8 ? cmdId.substring(0, 8) : cmdId;
    debugPrint('[FRIDAY] COMMAND  action=$action  id=$shortId');

    // Send ACK immediately
    _send(buildAck(cmdId));
    debugPrint('[FRIDAY] ACK sent  ref=$shortId');

    // Deliver to handler
    onCommand?.call(msg);
  }

  void _onError(Object error) {
    debugPrint('[FRIDAY] Stream error: $error');
    _scheduleReconnect();
  }

  void _onDone() {
    debugPrint('[FRIDAY] Connection closed');
    if (!_disposed) {
      _setState(FridayConnState.disconnected);
      _scheduleReconnect();
    }
  }

  // ── Reconnect ──────────────────────────────────────────────────────────────

  void _scheduleReconnect() {
    if (_disposed) return;
    _sub?.cancel();
    _channel?.sink.close();
    _channel = null;

    _reconnectAttempt++;
    // Exponential back-off: 3s, 6s, 12s … capped at 30s
    final delay = Duration(
      seconds: (_maxReconnectDelay < 3 * (1 << (_reconnectAttempt - 1)))
          ? _maxReconnectDelay
          : 3 * (1 << (_reconnectAttempt - 1)),
    );
    debugPrint('[FRIDAY] Reconnect #$_reconnectAttempt in ${delay.inSeconds}s');
    _setState(FridayConnState.reconnecting);

    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(delay, _doConnect);
  }

  // ── Send helper ────────────────────────────────────────────────────────────

  void _send(Map<String, dynamic> msg) {
    try {
      _channel?.sink.add(jsonEncode(msg));
    } catch (e) {
      debugPrint('[FRIDAY] Send error: $e');
    }
  }

  /// Send a RESULT back to the server for a given command.
  void sendResult({
    required String commandId,
    required String status,
    String message = '',
    Map<String, dynamic>? data,
  }) {
    _send(buildResult(
      commandId: commandId,
      status:    status,
      message:   message,
      data:      data,
    ));
    final shortId = commandId.length >= 8 ? commandId.substring(0, 8) : commandId;
    debugPrint('[FRIDAY] RESULT sent  ref=$shortId  status=$status');
  }

  /// Send a raw JSON string — used by TelemetryService for STATUS messages.
  void sendRaw(String jsonStr) {
    try {
      _channel?.sink.add(jsonStr);
    } catch (e) {
      debugPrint('[FRIDAY] sendRaw error: $e');
    }
  }

  // ── State helper ───────────────────────────────────────────────────────────

  void _setState(FridayConnState s) {
    state.value = s;
    onStateChange?.call(s);
  }
}
