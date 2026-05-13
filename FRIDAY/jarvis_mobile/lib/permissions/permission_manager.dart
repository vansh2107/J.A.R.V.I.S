import 'package:permission_handler/permission_handler.dart';

/// Centralized runtime permission requests for FRIDAY device actions.
class FridayPermissionManager {
  FridayPermissionManager._();

  static Future<bool> bluetoothConnect() async {
    final s = await Permission.bluetoothConnect.request();
    return s.isGranted;
  }

  static Future<bool> location() async {
    final s = await Permission.locationWhenInUse.request();
    return s.isGranted;
  }

  static Future<bool> sms() async {
    final s = await Permission.sms.request();
    return s.isGranted;
  }
}
