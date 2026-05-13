// ignore_for_file: dangling_library_doc_comments
/// connection_status.dart
/// Small status indicator that reflects the WebSocket connection state.

import 'package:flutter/material.dart';
import '../websocket/friday_connection.dart';

class ConnectionStatusWidget extends StatelessWidget {
  const ConnectionStatusWidget({super.key, required this.state});

  final FridayConnState state;

  @override
  Widget build(BuildContext context) {
    final (label, color, icon) = switch (state) {
      FridayConnState.connected     => ('CONNECTED',    const Color(0xFF00FF99), Icons.wifi),
      FridayConnState.connecting    => ('CONNECTING…',  const Color(0xFFFFAA00), Icons.wifi_find),
      FridayConnState.handshaking   => ('HANDSHAKING…', const Color(0xFFFFAA00), Icons.handshake),
      FridayConnState.reconnecting  => ('RECONNECTING…',const Color(0xFFFF6644), Icons.wifi_off),
      FridayConnState.disconnected  => ('OFFLINE',      const Color(0xFFFF4444), Icons.wifi_off),
    };

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        border: Border.all(color: color.withValues(alpha: 0.6)),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Pulsing dot for non-connected states
          if (state != FridayConnState.connected)
            _PulsingDot(color: color)
          else
            Icon(icon, color: color, size: 14),
          const SizedBox(width: 8),
          Text(
            label,
            style: TextStyle(
              color: color,
              fontSize: 12,
              fontWeight: FontWeight.w700,
              letterSpacing: 1.2,
            ),
          ),
        ],
      ),
    );
  }
}

class _PulsingDot extends StatefulWidget {
  const _PulsingDot({required this.color});
  final Color color;

  @override
  State<_PulsingDot> createState() => _PulsingDotState();
}

class _PulsingDotState extends State<_PulsingDot>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _anim;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat(reverse: true);
    _anim = Tween<double>(begin: 0.3, end: 1.0).animate(_ctrl);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return FadeTransition(
      opacity: _anim,
      child: Container(
        width: 8,
        height: 8,
        decoration: BoxDecoration(
          color: widget.color,
          shape: BoxShape.circle,
        ),
      ),
    );
  }
}
