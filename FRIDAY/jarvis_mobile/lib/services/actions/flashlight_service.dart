// ignore_for_file: dangling_library_doc_comments
/// flashlight_service.dart
/// Owns all torch/flashlight hardware logic for the FRIDAY app.
///
/// Architecture
/// ────────────
/// • Singleton — one CameraController shared across all calls.
/// • Permission-first — requests CAMERA permission before any hardware access.
/// • Graceful degradation — unsupported devices return ActionResult.denied.
/// • All public methods are async and return ActionResult.
///
/// Usage
/// ─────
///   final result = await FlashlightService.instance.turnOn();
///   // result.status  → "ok" | "failed" | "denied"
///   // result.message → human-readable description

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:permission_handler/permission_handler.dart';

// ── ActionResult ──────────────────────────────────────────────────────────────

class ActionResult {
  const ActionResult({required this.status, required this.message});

  final String status;   // "ok" | "failed" | "denied"
  final String message;

  bool get isOk     => status == 'ok';
  bool get isFailed => status == 'failed';
  bool get isDenied => status == 'denied';

  static ActionResult ok(String message)     => ActionResult(status: 'ok',     message: message);
  static ActionResult failed(String message) => ActionResult(status: 'failed', message: message);
  static ActionResult denied(String message) => ActionResult(status: 'denied', message: message);

  @override
  String toString() => 'ActionResult($status: $message)';
}

// ── FlashlightService ─────────────────────────────────────────────────────────

class FlashlightService {
  FlashlightService._();
  static final FlashlightService instance = FlashlightService._();

  CameraController? _controller;
  bool _initialized = false;
  bool _torchOn     = false;

  // ── Public API ─────────────────────────────────────────────────────────────

  Future<ActionResult> turnOn()  => _setTorch(true);
  Future<ActionResult> turnOff() => _setTorch(false);

  Future<ActionResult> toggle() async {
    final result = await _ensureReady();
    if (!result.isOk) return result;
    return _setTorch(!_torchOn);
  }

  /// Release camera resources. Call on app dispose.
  Future<void> dispose() async {
    await _controller?.dispose();
    _controller   = null;
    _initialized  = false;
    _torchOn      = false;
  }

  // ── Core logic ─────────────────────────────────────────────────────────────

  Future<ActionResult> _setTorch(bool on) async {
    final ready = await _ensureReady();
    if (!ready.isOk) return ready;

    try {
      await _controller!.setFlashMode(
        on ? FlashMode.torch : FlashMode.off,
      );
      _torchOn = on;
      final label = on ? 'on' : 'off';
      debugPrint('[FRIDAY] Flashlight $label');
      return ActionResult.ok('Flashlight $label');
    } catch (e) {
      debugPrint('[FRIDAY] Flashlight error: $e');
      return ActionResult.failed('Flashlight error: $e');
    }
  }

  // ── Initialisation ─────────────────────────────────────────────────────────

  Future<ActionResult> _ensureReady() async {
    if (_initialized && _controller != null) return ActionResult.ok('ready');

    // 1. Permission check
    final permResult = await _checkPermission();
    if (!permResult.isOk) return permResult;

    // 2. Find back camera (torch is always on the back camera)
    final cameras = await availableCameras();
    final back = cameras.where(
      (c) => c.lensDirection == CameraLensDirection.back,
    ).toList();

    if (back.isEmpty) {
      debugPrint('[FRIDAY] No back camera found — flashlight not supported');
      return ActionResult.denied('This device has no back camera or flashlight.');
    }

    // 3. Initialise controller at lowest resolution (we only need the torch)
    try {
      _controller = CameraController(
        back.first,
        ResolutionPreset.low,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.jpeg,
      );
      await _controller!.initialize();
      _initialized = true;
      debugPrint('[FRIDAY] CameraController initialized for torch');
      return ActionResult.ok('ready');
    } catch (e) {
      debugPrint('[FRIDAY] CameraController init failed: $e');
      _controller  = null;
      _initialized = false;
      return ActionResult.failed('Camera init failed: $e');
    }
  }

  Future<ActionResult> _checkPermission() async {
    var status = await Permission.camera.status;

    if (status.isGranted) return ActionResult.ok('permission granted');

    if (status.isDenied) {
      debugPrint('[FRIDAY] Requesting CAMERA permission…');
      status = await Permission.camera.request();
    }

    if (status.isGranted)          return ActionResult.ok('permission granted');
    if (status.isPermanentlyDenied) {
      debugPrint('[FRIDAY] CAMERA permission permanently denied');
      return ActionResult.denied(
        'Camera permission permanently denied. '
        'Please enable it in Settings → Apps → FRIDAY → Permissions.',
      );
    }

    debugPrint('[FRIDAY] CAMERA permission denied');
    return ActionResult.denied('Camera permission denied.');
  }
}
