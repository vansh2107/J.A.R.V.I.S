// ignore_for_file: dangling_library_doc_comments
/// command_handler.dart
/// Dispatches inbound COMMAND messages from the JARVIS desktop server.
///
/// Architecture
/// ────────────
/// • Single entry point: CommandHandler.handle()
/// • Each action group has a dedicated handler method.
/// • Real actions delegate to service classes in services/actions/.
/// • Stubs send ok immediately so the desktop never times out.
///
/// Adding a new real action
/// ────────────────────────
///   1. Create services/actions/[name]_service.dart
///   2. Add a case in _dispatch() calling the new service
///   3. Remove the action from the stubs list
///   Done.

import 'package:flutter/material.dart';

import 'actions/app_launcher_service.dart';
import 'actions/call_service.dart';
import 'actions/flashlight_service.dart';
import 'friday_connection.dart';
import 'friday_protocol.dart';
import 'package:battery_plus/battery_plus.dart';

// ── Log callback type ─────────────────────────────────────────────────────────
// Allows actions to write status lines to the UI log panel in main.dart.
typedef LogCallback = void Function(String text, Color color);

class CommandHandler {
  /// Entry point — call this from FridayConnection.onCommand.
  ///
  /// [msg]         : full inbound COMMAND message map
  /// [conn]        : connection reference (used to send RESULT back)
  /// [context]     : BuildContext for snackbars / dialogs
  /// [logCallback] : optional — writes a line to the UI event log
  static void handle(
    Map<String, dynamic> msg,
    FridayConnection conn,
    BuildContext context, {
    LogCallback? logCallback,
  }) {
    final cmdId   = msg['id']     as String? ?? '';
    final payload = msg['payload'] as Map<String, dynamic>? ?? {};
    final action  = payload['action'] as String? ?? '';
    final params  = payload['params']  as Map<String, dynamic>? ?? {};

    debugPrint('[FRIDAY] Handling  action=$action  params=$params  id=${cmdId.length >= 8 ? cmdId.substring(0, 8) : cmdId}');

    _dispatch(
      action:      action,
      params:      params,
      cmdId:       cmdId,
      conn:        conn,
      context:     context,
      logCallback: logCallback,
    );
  }

  // ── Dispatcher ────────────────────────────────────────────────────────────

  static void _dispatch({
    required String action,
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    required BuildContext context,
    LogCallback? logCallback,
  }) {
    switch (action) {

      // ── Connectivity test ─────────────────────────────────────────────────
      case 'test':
        _handleTest(
          params: params, cmdId: cmdId,
          conn: conn, context: context, logCallback: logCallback,
        );

      // ── Flashlight ────────────────────────────────────────────────────────
      case 'flashlight_on':
      case 'flashlight_off':
      case 'flashlight_toggle':
        _handleFlashlight(
          action: action, cmdId: cmdId,
          conn: conn, logCallback: logCallback,
        );

      // ── Phone call ────────────────────────────────────────────────────────
      case 'call':
        _handleCall(
          params: params, cmdId: cmdId,
          conn: conn, logCallback: logCallback,
        );

      // ── App launcher ──────────────────────────────────────────────────────
      case 'open_app':
        _handleOpenApp(
          params: params, cmdId: cmdId,
          conn: conn, logCallback: logCallback,
        );

      // ── Battery status (on-demand query) ──────────────────────────────────
      // Desktop can also request battery on-demand via command.
      // Normally battery is pushed via telemetry, but this handles
      // explicit "battery_status" commands from JARVIS.
      case 'battery_status':
        _handleBatteryStatus(
          cmdId: cmdId, conn: conn, logCallback: logCallback,
        );

      // ── Stubs — real implementation coming in future sessions ─────────────
      case 'sms':
      case 'volume_up':
      case 'volume_down':
      case 'volume_mute':
      case 'volume_unmute':
      case 'brightness_set':
      case 'brightness_up':
      case 'brightness_down':
      case 'wifi_on':
      case 'wifi_off':
      case 'wifi_toggle':
      case 'bluetooth_on':
      case 'bluetooth_off':
      case 'bluetooth_toggle':
      case 'hotspot_on':
      case 'hotspot_off':
      case 'hotspot_toggle':
      case 'dnd_on':
      case 'dnd_off':
      case 'dnd_toggle':
      case 'screenshot':
      case 'alarm_set':
      case 'timer_set':
      case 'location_share':
      case 'media_play':
      case 'media_pause':
      case 'media_next':
      case 'media_previous':
        debugPrint('[FRIDAY] Stub  action=$action');
        logCallback?.call('⚙ $action → stub (not yet implemented)', const Color(0xFF888888));
        conn.sendResult(
          commandId: cmdId,
          status:    ResultStatus.ok,
          message:   '$action stub — not yet implemented',
        );

      default:
        debugPrint('[FRIDAY] Unknown action: $action');
        logCallback?.call('✗ Unknown action: $action', const Color(0xFFFF4444));
        conn.sendResult(
          commandId: cmdId,
          status:    ResultStatus.failed,
          message:   'Unknown action: $action',
        );
    }
  }

  // ── Flashlight handler ────────────────────────────────────────────────────

  static void _handleFlashlight({
    required String action,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    debugPrint('[FRIDAY] Flashlight action=$action');
    logCallback?.call('⚡ $action → executing…', const Color(0xFFFFAA00));

    final service = FlashlightService.instance;

    Future<ActionResult> call;
    switch (action) {
      case 'flashlight_on':     call = service.turnOn();
      case 'flashlight_off':    call = service.turnOff();
      case 'flashlight_toggle': call = service.toggle();
      default:                  call = service.toggle();
    }

    call.then((result) {
      debugPrint('[FRIDAY] Flashlight result: $result');

      // UI log
      final (logText, logColor) = switch (result.status) {
        'ok'     => ('✓ $action → ${result.message}', const Color(0xFF00FF99)),
        'denied' => ('⚠ $action → ${result.message}', const Color(0xFFFFAA00)),
        _        => ('✗ $action → ${result.message}', const Color(0xFFFF4444)),
      };
      logCallback?.call(logText, logColor);

      // Send RESULT back to JARVIS desktop
      conn.sendResult(
        commandId: cmdId,
        status:    result.status,
        message:   result.message,
      );
    }).catchError((Object e) {
      debugPrint('[FRIDAY] Flashlight unexpected error: $e');
      logCallback?.call('✗ $action → error: $e', const Color(0xFFFF4444));
      conn.sendResult(
        commandId: cmdId,
        status:    ResultStatus.failed,
        message:   'Unexpected error: $e',
      );
    });
  }

  // ── App launcher handler ─────────────────────────────────────────────────

  static void _handleOpenApp({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final appName = params['name'] as String? ?? '';
    debugPrint('[FRIDAY] OpenApp  name="$appName"');
    logCallback?.call('📱 open_app → $appName…', const Color(0xFFFFAA00));

    AppLauncherService.launch(appName).then((result) {
      debugPrint('[FRIDAY] OpenApp result: $result');

      final (logText, logColor) = switch (result.status) {
        'ok'  => ('✓ open_app → ${result.message}', const Color(0xFF00FF99)),
        _     => ('✗ open_app → ${result.message}', const Color(0xFFFF4444)),
      };
      logCallback?.call(logText, logColor);

      conn.sendResult(
        commandId: cmdId,
        status:    result.status,
        message:   result.message,
      );
    }).catchError((Object e) {
      debugPrint('[FRIDAY] OpenApp unexpected error: $e');
      logCallback?.call('✗ open_app → error: $e', const Color(0xFFFF4444));
      conn.sendResult(
        commandId: cmdId,
        status:    ResultStatus.failed,
        message:   'Unexpected error: $e',
      );
    });
  }

  // ── Call handler ─────────────────────────────────────────────────────────

  static void _handleCall({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    final contact = params['contact'] as String? ?? '';
    debugPrint('[FRIDAY] Call  contact="$contact"');
    logCallback?.call('📞 call → $contact…', const Color(0xFFFFAA00));

    CallService.call(contact).then((result) {
      debugPrint('[FRIDAY] Call result: $result');

      final (logText, logColor) = switch (result.status) {
        'ok'     => ('✓ call → ${result.message}', const Color(0xFF00FF99)),
        'denied' => ('⚠ call → ${result.message}', const Color(0xFFFFAA00)),
        _        => ('✗ call → ${result.message}', const Color(0xFFFF4444)),
      };
      logCallback?.call(logText, logColor);

      conn.sendResult(
        commandId: cmdId,
        status:    result.status,
        message:   result.message,
      );
    }).catchError((Object e) {
      debugPrint('[FRIDAY] Call unexpected error: $e');
      logCallback?.call('✗ call → error: $e', const Color(0xFFFF4444));
      conn.sendResult(
        commandId: cmdId,
        status:    ResultStatus.failed,
        message:   'Unexpected error: $e',
      );
    });
  }

  // ── Battery status handler ────────────────────────────────────────────────

  static void _handleBatteryStatus({
    required String cmdId,
    required FridayConnection conn,
    LogCallback? logCallback,
  }) {
    debugPrint('[FRIDAY] Battery status on-demand query');
    logCallback?.call('🔋 battery_status → reading…', const Color(0xFFFFAA00));

    final battery = Battery();

    Future.wait([
      battery.batteryLevel,
      battery.batteryState,
    ]).then((results) {
      final pct      = results[0] as int;
      final state    = results[1] as BatteryState;
      final charging = state == BatteryState.charging || state == BatteryState.full;
      final label    = charging ? 'charging' : 'not charging';
      final message  = 'Battery is at $pct%, $label';

      debugPrint('[FRIDAY] Battery: $message');
      logCallback?.call('✓ $message', const Color(0xFF00FF99));

      conn.sendResult(
        commandId: cmdId,
        status:    ResultStatus.ok,
        message:   message,
        data: {
          'battery_pct': pct,
          'is_charging': charging,
        },
      );
    }).catchError((Object e) {
      debugPrint('[FRIDAY] Battery read error: $e');
      logCallback?.call('✗ battery_status → error: $e', const Color(0xFFFF4444));
      conn.sendResult(
        commandId: cmdId,
        status:    ResultStatus.failed,
        message:   'Battery read error: $e',
      );
    });
  }

  // ── Test handler ──────────────────────────────────────────────────────────

  static void _handleTest({
    required Map<String, dynamic> params,
    required String cmdId,
    required FridayConnection conn,
    required BuildContext context,
    LogCallback? logCallback,
  }) {
    final message = params['message'] as String? ?? 'Hello from JARVIS';
    debugPrint('[FRIDAY] ★ TEST  message="$message"');
    logCallback?.call('★ TEST: $message', const Color(0xFF00FF99));

    // Snackbar
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Row(
              children: [
                const Icon(Icons.check_circle, color: Colors.black),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    message,
                    style: const TextStyle(
                      color: Colors.black,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
            backgroundColor: const Color(0xFF00FF99),
            duration: const Duration(seconds: 4),
            behavior: SnackBarBehavior.floating,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(10),
            ),
          ),
        );
      }
    });

    conn.sendResult(
      commandId: cmdId,
      status:    ResultStatus.ok,
      message:   'Test received on ${DateTime.now().toIso8601String()}',
    );
  }
}
