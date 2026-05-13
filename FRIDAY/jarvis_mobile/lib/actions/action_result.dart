// Shared command result envelope for FRIDAY device actions.

class ActionResult {
  const ActionResult({required this.status, required this.message});

  /// JARVIS protocol alignment: ok | failed | denied
  final String status;
  final String message;

  bool get isOk => status == 'ok';
  bool get isFailed => status == 'failed';
  bool get isDenied => status == 'denied';

  static ActionResult ok(String message) => ActionResult(status: 'ok', message: message);
  static ActionResult failed(String message) =>
      ActionResult(status: 'failed', message: message);
  static ActionResult denied(String message) =>
      ActionResult(status: 'denied', message: message);

  @override
  String toString() => 'ActionResult($status: $message)';
}
