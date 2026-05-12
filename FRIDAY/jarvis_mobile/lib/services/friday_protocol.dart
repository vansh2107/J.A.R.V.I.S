// ignore_for_file: dangling_library_doc_comments
/// friday_protocol.dart
/// Mirrors the Python protocol.py message schema exactly.
/// Both sides must stay in sync — any change here needs a matching
/// change in FRIDAY/friday_core/protocol.py.

// ── Message types ─────────────────────────────────────────────────────────────

class MsgType {
  static const hello        = 'hello';
  static const welcome      = 'welcome';
  static const reject       = 'reject';
  static const ping         = 'ping';
  static const pong         = 'pong';
  static const command      = 'command';
  static const ack          = 'ack';
  static const result       = 'result';
  static const deviceInfo   = 'device_info';
  static const status       = 'status';
  static const notification = 'notification';   // client → server
  static const error        = 'error';
}

// ── Result status ─────────────────────────────────────────────────────────────

class ResultStatus {
  static const ok      = 'ok';
  static const failed  = 'failed';
  static const timeout = 'timeout';
  static const denied  = 'denied';
}

// ── Message builder helpers ───────────────────────────────────────────────────

Map<String, dynamic> buildHello({
  required String deviceId,
  required String deviceName,
  required String token,
  String platform    = 'android',
  String appVersion  = '1.0.0',
}) {
  return {
    'type':      MsgType.hello,
    'id':        _uuid(),
    'timestamp': _now(),
    'payload': {
      'token':       token,
      'device_id':   deviceId,
      'device_name': deviceName,
      'platform':    platform,
      'app_version': appVersion,
      'metadata':    {},
    },
  };
}

Map<String, dynamic> buildPong(String pingId) {
  return {
    'type':      MsgType.pong,
    'id':        _uuid(),
    'timestamp': _now(),
    'payload':   {'ref_id': pingId},
  };
}

Map<String, dynamic> buildAck(String commandId) {
  return {
    'type':      MsgType.ack,
    'id':        _uuid(),
    'timestamp': _now(),
    'payload':   {'ref_id': commandId},
  };
}

Map<String, dynamic> buildResult({
  required String commandId,
  required String status,
  String message = '',
  Map<String, dynamic>? data,
}) {
  return {
    'type':      MsgType.result,
    'id':        _uuid(),
    'timestamp': _now(),
    'payload': {
      'ref_id':  commandId,
      'status':  status,
      'message': message,
      if (data != null) ...data,
    },
  };
}

// ── Helpers ───────────────────────────────────────────────────────────────────

double _now() =>
    DateTime.now().millisecondsSinceEpoch / 1000.0;

String _uuid() {
  // Simple UUID v4 — no external dependency needed
  final r = List<int>.generate(16, (_) =>
      (DateTime.now().microsecondsSinceEpoch + _counter++) & 0xff);
  r[6] = (r[6] & 0x0f) | 0x40;
  r[8] = (r[8] & 0x3f) | 0x80;
  String hex(int b) => b.toRadixString(16).padLeft(2, '0');
  return '${hex(r[0])}${hex(r[1])}${hex(r[2])}${hex(r[3])}-'
         '${hex(r[4])}${hex(r[5])}-'
         '${hex(r[6])}${hex(r[7])}-'
         '${hex(r[8])}${hex(r[9])}-'
         '${hex(r[10])}${hex(r[11])}${hex(r[12])}${hex(r[13])}${hex(r[14])}${hex(r[15])}';
}

int _counter = 0;
