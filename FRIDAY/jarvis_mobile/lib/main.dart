// ignore_for_file: dangling_library_doc_comments
/// main.dart — FRIDAY Android app entry point.
///
/// Connects to the JARVIS desktop WebSocket server, handles inbound
/// commands, and shows a live connection status + event log.
///
/// ── Configuration ──────────────────────────────────────────────────────────
/// Change SERVER_HOST to your desktop's local IP address.
/// The token must match FRIDAY_SECRET_TOKEN in your .env file.

import 'package:flutter/material.dart';

import 'services/command_handler.dart';
import 'services/friday_connection.dart';
import 'services/actions/flashlight_service.dart';
import 'services/telemetry_service.dart';
import 'services/notifications/notification_service.dart';
import 'widgets/connection_status.dart';

// ── Server config ─────────────────────────────────────────────────────────────
// TODO: replace with your desktop's local IP (run `ipconfig` on Windows)
const String _serverHost  = '192.168.1.4';   // your desktop Wi-Fi IP
const int    _serverPort  = 8765;
const String _serverToken = 'friday-secret';   // must match FRIDAY_SECRET_TOKEN in .env

void main() {
  runApp(const FridayApp());
}

class FridayApp extends StatelessWidget {
  const FridayApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'FRIDAY',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark().copyWith(
        scaffoldBackgroundColor: Colors.black,
        colorScheme: const ColorScheme.dark(
          primary: Color(0xFF00FF99),
          surface: Color(0xFF0A0A0A),
        ),
      ),
      home: const FridayHome(),
    );
  }
}

// ── Home screen ───────────────────────────────────────────────────────────────

class FridayHome extends StatefulWidget {
  const FridayHome({super.key});

  @override
  State<FridayHome> createState() => _FridayHomeState();
}

class _FridayHomeState extends State<FridayHome> {
  late final FridayConnection    _conn;
  late final TelemetryService    _telemetry;
  late final NotificationService _notifications;
  final List<_LogEntry> _log = [];
  final ScrollController _scrollCtrl = ScrollController();

  @override
  void initState() {
    super.initState();

    _conn = FridayConnection(
      config: FridayConfig(
        host:       _serverHost,
        port:       _serverPort,
        token:      _serverToken,
        deviceName: 'FRIDAY Android',
        deviceId:   'friday-android-01',
      ),
    );

    _telemetry = TelemetryService(
      conn:       _conn,
      deviceName: 'FRIDAY Android',
      appVersion: '1.0.0',
      intervalSecs: 30,
    );

    _notifications = NotificationService(conn: _conn);

    // Wire state-change logging + service lifecycle
    _conn.onStateChange = (s) {
      _addLog(_stateLabel(s), _stateColor(s));
      if (s == FridayConnState.connected) {
        _telemetry.start();
        _addLog('📡 Telemetry started (every 30s)', const Color(0xFF00AAFF));
        _notifications.start();
        _addLog('🔔 Notification forwarding active', const Color(0xFF00AAFF));
      } else if (s == FridayConnState.disconnected ||
                 s == FridayConnState.reconnecting) {
        _telemetry.stop();
        _notifications.stop();
      }
    };

    // Init notification service (checks permission, registers channel)
    _notifications.init().then((_) {
      final granted = _notifications.hasPermission.value;
      _addLog(
        granted
            ? '🔔 Notification access: granted'
            : '⚠ Notification access: not granted — tap to enable',
        granted ? const Color(0xFF00FF99) : const Color(0xFFFFAA00),
      );
    });

    // Wire command handler
    _conn.onCommand = (msg) {
      final payload = msg['payload'] as Map<String, dynamic>? ?? {};
      final action  = payload['action'] as String? ?? '?';
      _addLog('← COMMAND: $action', const Color(0xFF00AAFF));
      CommandHandler.handle(
        msg, _conn, context,
        logCallback: _addLog,
      );
    };

    // Start connecting
    _conn.connect();
  }

  @override
  void dispose() {
    _telemetry.stop();
    _notifications.stop();
    _conn.dispose();
    _scrollCtrl.dispose();
    FlashlightService.instance.dispose();
    super.dispose();
  }

  // ── Log helpers ───────────────────────────────────────────────────────────

  void _addLog(String text, Color color) {
    final now = DateTime.now();
    final ts  = '${now.hour.toString().padLeft(2,'0')}:'
                '${now.minute.toString().padLeft(2,'0')}:'
                '${now.second.toString().padLeft(2,'0')}';
    setState(() {
      _log.add(_LogEntry(ts: ts, text: text, color: color));
      if (_log.length > 100) _log.removeAt(0);
    });
    // Auto-scroll to bottom
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 200),
          curve: Curves.easeOut,
        );
      }
    });
  }

  // ── Build ─────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            _buildHeader(),
            const Divider(color: Color(0xFF1A1A1A), height: 1),
            Expanded(child: _buildLogPanel()),
            _buildFooter(),
          ],
        ),
      ),
    );
  }

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
      child: Row(
        children: [
          // Arc reactor icon
          Container(
            width: 40, height: 40,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: const Color(0xFF00FF99), width: 2),
              boxShadow: [
                BoxShadow(
                  color: const Color(0xFF00FF99).withValues(alpha: 0.3),
                  blurRadius: 12,
                  spreadRadius: 2,
                ),
              ],
            ),
            child: const Icon(Icons.bolt, color: Color(0xFF00FF99), size: 22),
          ),
          const SizedBox(width: 14),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: const [
              Text(
                'F.R.I.D.A.Y',
                style: TextStyle(
                  color: Color(0xFF00FF99),
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 3,
                ),
              ),
              Text(
                'Mobile Execution Unit',
                style: TextStyle(
                  color: Color(0xFF666666),
                  fontSize: 11,
                  letterSpacing: 1,
                ),
              ),
            ],
          ),
          const Spacer(),
          // Live connection badge
          ValueListenableBuilder<FridayConnState>(
            valueListenable: _conn.state,
            builder: (_, s, child) => ConnectionStatusWidget(state: s),
          ),
        ],
      ),
    );
  }

  Widget _buildLogPanel() {
    if (_log.isEmpty) {
      return const Center(
        child: Text(
          'Waiting for events…',
          style: TextStyle(color: Color(0xFF444444), fontSize: 13),
        ),
      );
    }
    return ListView.builder(
      controller: _scrollCtrl,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      itemCount: _log.length,
      itemBuilder: (_, i) {
        final e = _log[i];
        final isPermWarning = e.text.contains('Notification access: not granted');
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: 2),
          child: GestureDetector(
            onTap: isPermWarning
                ? () => _notifications.requestPermission()
                : null,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  e.ts,
                  style: const TextStyle(
                    color: Color(0xFF444444),
                    fontSize: 11,
                    fontFamily: 'monospace',
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    isPermWarning ? '${e.text} (tap)' : e.text,
                    style: TextStyle(
                      color: e.color,
                      fontSize: 12,
                      fontFamily: 'monospace',
                      decoration: isPermWarning
                          ? TextDecoration.underline
                          : TextDecoration.none,
                    ),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildFooter() {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: const BoxDecoration(
        border: Border(top: BorderSide(color: Color(0xFF1A1A1A))),
      ),
      child: Row(
        children: [
          const Icon(Icons.info_outline, color: Color(0xFF444444), size: 14),
          const SizedBox(width: 8),
          Text(
            'Server: $_serverHost:$_serverPort',
            style: const TextStyle(color: Color(0xFF444444), fontSize: 11),
          ),
          const Spacer(),
          // Manual reconnect button
          ValueListenableBuilder<FridayConnState>(
            valueListenable: _conn.state,
            builder: (_, s, child) {
              if (s == FridayConnState.connected) return const SizedBox.shrink();
              return TextButton.icon(
                onPressed: _conn.connect,
                icon: const Icon(Icons.refresh, size: 14),
                label: const Text('Reconnect', style: TextStyle(fontSize: 12)),
                style: TextButton.styleFrom(
                  foregroundColor: const Color(0xFF00FF99),
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  // ── State label / color helpers ───────────────────────────────────────────

  static String _stateLabel(FridayConnState s) => switch (s) {
    FridayConnState.connected    => '✓ Connected to JARVIS',
    FridayConnState.connecting   => '⟳ Connecting…',
    FridayConnState.handshaking  => '⟳ Handshaking…',
    FridayConnState.reconnecting => '⟳ Reconnecting…',
    FridayConnState.disconnected => '✗ Disconnected',
  };

  static Color _stateColor(FridayConnState s) => switch (s) {
    FridayConnState.connected    => const Color(0xFF00FF99),
    FridayConnState.connecting   => const Color(0xFFFFAA00),
    FridayConnState.handshaking  => const Color(0xFFFFAA00),
    FridayConnState.reconnecting => const Color(0xFFFF6644),
    FridayConnState.disconnected => const Color(0xFFFF4444),
  };
}

// ── Log entry model ───────────────────────────────────────────────────────────

class _LogEntry {
  const _LogEntry({required this.ts, required this.text, required this.color});
  final String ts;
  final String text;
  final Color  color;
}
