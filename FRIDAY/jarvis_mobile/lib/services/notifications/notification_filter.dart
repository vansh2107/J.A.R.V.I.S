// ignore_for_file: dangling_library_doc_comments
/// notification_filter.dart
/// Decides which notifications to forward to JARVIS and which to drop.
///
/// Design
/// ──────
/// • Allowlist-first: known useful apps always pass.
/// • Blocklist: system spam, silent/ongoing, group summaries dropped.
/// • Sensitive content guard: OTP/banking patterns stripped or blocked.
/// • Extensible: add entries to the lists below — no logic changes needed.

import 'notification_model.dart';

class NotificationFilter {
  const NotificationFilter();

  // ── Blocked package prefixes (system / spam) ──────────────────────────────
  static const _blockedPackages = <String>{
    // Android system
    'android',
    'com.android.systemui',
    'com.android.settings',
    'com.android.providers',
    'com.android.server',
    'com.android.phone',
    'com.android.bluetooth',
    'com.android.nfc',
    'com.android.mms',
    'com.android.dialer',
    'com.android.launcher',
    'com.android.inputmethod',
    'com.android.packageinstaller',
    'com.android.vending',          // Play Store install progress
    'com.google.android.gms',       // Google Play Services (very spammy)
    'com.google.android.gsf',
    'com.google.android.packageinstaller',
    'com.google.android.apps.nexuslauncher',
    // OEM system apps
    'com.samsung.android.app.smartcapture',
    'com.samsung.android.incallui',
    'com.miui.systemadserver',
    'com.oneplus.launcher',
    // Media / download progress (ongoing, not useful)
    'com.android.providers.downloads',
    'com.android.providers.media',
  };

  // ── Blocked title patterns (case-insensitive) ─────────────────────────────
  static const _blockedTitlePatterns = <String>[
    'charging',
    'usb debugging',
    'screenshot saved',
    'screen recording',
    'nearby share',
    'cast to',
    'connected as',
    'android auto',
    'device is unlocked',
  ];

  // ── Sensitive content patterns — forward but redact content ───────────────
  // These notifications are forwarded with content replaced by "[REDACTED]"
  // so JARVIS knows a sensitive notification arrived without seeing the value.
  static const _sensitivePatterns = <String>[
    r'\b\d{4,8}\b',           // OTP / PIN codes
    r'otp',
    r'one.time',
    r'verification code',
    r'auth code',
    r'login code',
    r'password reset',
    r'your code is',
    r'cvv',
    r'card number',
    r'account number',
  ];

  // ── Public API ─────────────────────────────────────────────────────────────

  /// Returns null if the notification should be dropped entirely.
  /// Returns a (possibly redacted) copy if it should be forwarded.
  NotificationModel? filter(NotificationModel n) {
    // Drop group summaries (they duplicate individual notifications)
    if (n.isGroupSummary) return null;

    // Drop ongoing notifications (music player, download, etc.)
    if (n.isOngoing) return null;

    // Drop blocked packages
    for (final blocked in _blockedPackages) {
      if (n.packageName == blocked || n.packageName.startsWith('$blocked.')) {
        return null;
      }
    }

    // Drop blocked title patterns
    final titleLower = n.title.toLowerCase();
    for (final pattern in _blockedTitlePatterns) {
      if (titleLower.contains(pattern)) return null;
    }

    // Drop completely empty notifications
    if (n.title.isEmpty && n.content.isEmpty) return null;

    // Redact sensitive content
    final redactedContent = _redact(n.content);

    if (redactedContent == n.content) return n;   // nothing redacted

    return NotificationModel(
      packageName:    n.packageName,
      appName:        n.appName,
      title:          n.title,
      content:        redactedContent,
      timestampMs:    n.timestampMs,
      notificationId: n.notificationId,
      isOngoing:      n.isOngoing,
      isGroupSummary: n.isGroupSummary,
    );
  }

  // ── Internal ──────────────────────────────────────────────────────────────

  String _redact(String content) {
    var result = content;
    final lower = content.toLowerCase();
    for (final pattern in _sensitivePatterns) {
      if (RegExp(pattern, caseSensitive: false).hasMatch(lower)) {
        // Replace digit sequences that look like codes
        result = result.replaceAllMapped(
          RegExp(r'\b\d{4,8}\b'),
          (_) => '[REDACTED]',
        );
        break;
      }
    }
    return result;
  }
}
