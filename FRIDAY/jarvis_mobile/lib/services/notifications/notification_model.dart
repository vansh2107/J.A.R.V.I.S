// ignore_for_file: dangling_library_doc_comments
/// notification_model.dart
/// Structured data model for a captured Android notification.
///
/// Mirrors the desktop NotificationRecord in notification_store.py.
/// Both sides must stay in sync.

class NotificationModel {
  const NotificationModel({
    required this.packageName,
    required this.appName,
    required this.title,
    required this.content,
    required this.timestampMs,
    required this.notificationId,
    this.isOngoing      = false,
    this.isGroupSummary = false,
  });

  final String packageName;
  final String appName;
  final String title;
  final String content;
  final int    timestampMs;      // Unix epoch milliseconds
  final int    notificationId;
  final bool   isOngoing;        // e.g. music player, download progress
  final bool   isGroupSummary;   // group header — usually redundant

  /// Parse from the JSON string sent by FridayNotificationService.kt
  factory NotificationModel.fromJson(Map<String, dynamic> json) {
    return NotificationModel(
      packageName:     json['package_name']     as String? ?? '',
      appName:         json['app_name']         as String? ?? '',
      title:           json['title']            as String? ?? '',
      content:         json['content']          as String? ?? '',
      timestampMs:     json['timestamp_ms']     as int?    ?? 0,
      notificationId:  json['notification_id']  as int?    ?? 0,
      isOngoing:       json['is_ongoing']       as bool?   ?? false,
      isGroupSummary:  json['is_group_summary'] as bool?   ?? false,
    );
  }

  /// Serialise to the WebSocket payload sent to the desktop.
  Map<String, dynamic> toJson() => {
    'package_name':     packageName,
    'app_name':         appName,
    'title':            title,
    'content':          content,
    'timestamp_ms':     timestampMs,
    'notification_id':  notificationId,
    'is_ongoing':       isOngoing,
    'is_group_summary': isGroupSummary,
  };

  @override
  String toString() =>
      'Notification[$appName] "$title" — '
      '${content.length > 60 ? "${content.substring(0, 60)}…" : content}';
}
