// ignore_for_file: dangling_library_doc_comments
/// app_launcher_service.dart
/// Launches Android apps by name or package ID for the FRIDAY subsystem.
///
/// Architecture
/// ────────────
/// • AppAliasMap   — maps human names → package IDs (e.g. "whatsapp" → "com.whatsapp")
/// • AppResolver   — resolves a query string to a package ID using the alias map,
///                   then falls back to fuzzy installed-app search
/// • AppLauncher   — launches a resolved package via android_intent_plus
///
/// All three are separate classes so each can be replaced independently.
/// AppAliasMap in particular is designed to be extended — just add entries.
///
/// Usage
/// ─────
///   final result = await AppLauncherService.launch('whatsapp');
///   // result.status  → "ok" | "failed"
///   // result.message → human-readable description

import 'package:android_intent_plus/android_intent.dart';
import 'package:android_intent_plus/flag.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../../actions/action_result.dart';
import '../native_device_service.dart';

// ── App alias map ─────────────────────────────────────────────────────────────

class AppAliasMap {
  /// Maps common spoken names / aliases → Android package IDs.
  ///
  /// Keys are lowercase. Multiple aliases can map to the same package.
  /// Add new entries here — no other code needs to change.
  static const Map<String, String> _aliases = {
    // ── Social / Messaging ────────────────────────────────────────────────
    'whatsapp':           'com.whatsapp',
    'whats app':          'com.whatsapp',
    'instagram':          'com.instagram.android',
    'insta':              'com.instagram.android',
    'telegram':           'org.telegram.messenger',
    'snapchat':           'com.snapchat.android',
    'snap':               'com.snapchat.android',
    'twitter':            'com.twitter.android',
    // 'x' alone removed — it hijacks queries like "crex" via q.contains("x").
    'twitter x':          'com.twitter.android',
    'x app':              'com.twitter.android',
    'facebook':           'com.facebook.katana',
    'fb':                 'com.facebook.katana',
    'messenger':          'com.facebook.orca',
    'discord':            'com.discord',
    'linkedin':           'com.linkedin.android',
    'reddit':             'com.reddit.frontpage',
    'tiktok':             'com.zhiliaoapp.musically',
    'signal':             'org.thoughtcrime.securesms',
    'viber':              'com.viber.voip',
    'skype':              'com.skype.raider',
    'zoom':               'us.zoom.videomeetings',
    'teams':              'com.microsoft.teams',
    'microsoft teams':    'com.microsoft.teams',
    'slack':              'com.Slack',
    'meet':               'com.google.android.apps.meetings',
    'google meet':        'com.google.android.apps.meetings',
    'duo':                'com.google.android.apps.tachyon',
    'google duo':         'com.google.android.apps.tachyon',

    // ── Video / Entertainment ─────────────────────────────────────────────
    'youtube':            'com.google.android.youtube',
    'yt':                 'com.google.android.youtube',
    'netflix':            'com.netflix.mediaclient',
    'prime':              'com.amazon.avod.thirdpartyclient',
    'amazon prime':       'com.amazon.avod.thirdpartyclient',
    'prime video':        'com.amazon.avod.thirdpartyclient',
    'hotstar':            'in.startv.hotstar',
    'disney hotstar':     'in.startv.hotstar',
    'disney+':            'com.disney.disneyplus',
    'spotify':            'com.spotify.music',
    'jio cinema':         'com.jio.jiocinema',
    'jiocinema':          'com.jio.jiocinema',
    'zee5':               'com.graymatrix.did',
    'sonyliv':            'com.sonyliv',
    'mxplayer':           'com.mxtech.videoplayer.ad',
    'mx player':          'com.mxtech.videoplayer.ad',
    'vlc':                'org.videolan.vlc',
    'twitch':             'tv.twitch.android.app',

    // ── Sports / scores ────────────────────────────────────────────────────
    'crex':               'in.cricketexchange.app.cricketexchange',
    'cricket exchange':   'in.cricketexchange.app.cricketexchange',
    'cricketexchange':    'in.cricketexchange.app.cricketexchange',

    // ── Music ─────────────────────────────────────────────────────────────
    'gaana':              'com.gaana',
    'jiosaavn':           'com.jio.media.jiobeats',
    'jio saavn':          'com.jio.media.jiobeats',
    'wynk':               'com.bsbportal.music',
    'wynk music':         'com.bsbportal.music',
    'soundcloud':         'com.soundcloud.android',
    'shazam':             'com.shazam.android',

    // ── Google apps ───────────────────────────────────────────────────────
    'gmail':              'com.google.android.gm',
    'google maps':        'com.google.android.apps.maps',
    'maps':               'com.google.android.apps.maps',
    'drive':              'com.google.android.apps.docs',
    'google photos':      'com.google.android.apps.photos',
    'photos':             'com.google.android.apps.photos',
    'google chrome':      'com.android.chrome',
    'chrome':             'com.android.chrome',
    'google pay':         'com.google.android.apps.nbu.paisa.user',
    'gpay':               'com.google.android.apps.nbu.paisa.user',
    'google translate':   'com.google.android.apps.translate',
    'translate':          'com.google.android.apps.translate',
    'google news':        'com.google.android.apps.magazines',
    'google calendar':    'com.google.android.calendar',
    'calendar':           'com.google.android.calendar',
    'google keep':        'com.google.android.keep',
    'keep':               'com.google.android.keep',
    'google classroom':   'com.google.android.apps.classroom',
    'classroom':          'com.google.android.apps.classroom',
    'google docs':        'com.google.android.apps.docs.editors.docs',
    'docs':               'com.google.android.apps.docs.editors.docs',
    'google sheets':      'com.google.android.apps.docs.editors.sheets',
    'sheets':             'com.google.android.apps.docs.editors.sheets',
    'google slides':      'com.google.android.apps.docs.editors.slides',
    'slides':             'com.google.android.apps.docs.editors.slides',

    // ── Payments / Finance ────────────────────────────────────────────────
    'phonepe':            'com.phonepe.app',
    'phone pe':           'com.phonepe.app',
    'paytm':              'net.one97.paytm',
    'amazon pay':         'in.amazon.mShop.android.shopping',
    'amazon':             'in.amazon.mShop.android.shopping',
    'flipkart':           'com.flipkart.android',
    'zepto':              'com.zeptonow.app',
    'swiggy':             'in.swiggy.android',
    'zomato':             'com.application.zomato',

    // ── Productivity ──────────────────────────────────────────────────────
    'notion':             'notion.id',
    'todoist':            'com.todoist.android.Todoist',
    'evernote':           'com.evernote',
    'onenote':            'com.microsoft.office.onenote',
    'word':               'com.microsoft.office.word',
    'excel':              'com.microsoft.office.excel',
    'powerpoint':         'com.microsoft.office.powerpoint',
    'outlook':            'com.microsoft.office.outlook',
    'adobe reader':       'com.adobe.reader',
    'pdf':                'com.adobe.reader',

    // ── Browsers ──────────────────────────────────────────────────────────
    'firefox':            'org.mozilla.firefox',
    'brave':              'com.brave.browser',
    'opera':              'com.opera.browser',
    'edge':               'com.microsoft.emmx',
    'microsoft edge':     'com.microsoft.emmx',
    'duckduckgo':         'com.duckduckgo.mobile.android',

    // ── System / Utilities ────────────────────────────────────────────────
    'settings':           'com.android.settings',
    'camera':             'com.android.camera2',
    'gallery':            'com.google.android.apps.photos',
    'calculator':         'com.google.android.calculator',
    'clock':              'com.google.android.deskclock',
    'alarm':              'com.google.android.deskclock',
    'contacts':           'com.google.android.contacts',
    'phone':              'com.google.android.dialer',
    'dialer':             'com.google.android.dialer',
    'messages':           'com.google.android.apps.messaging',
    'sms':                'com.google.android.apps.messaging',
    'files':              'com.google.android.documentsui',
    'file manager':       'com.google.android.documentsui',
    'play store':         'com.android.vending',

    // ── News / Reading ────────────────────────────────────────────────────
    'inshorts':           'com.nis.android',
    'dailyhunt':          'com.eterno',
    'pocket':             'com.ideashower.readitlater.pro',
    'kindle':             'com.amazon.kindle',
  };

  /// Resolve a spoken app name to a package ID.
  /// Returns null if not in the alias map.
  static String? resolve(String name) {
    return _aliases[name.toLowerCase().trim()];
  }

  /// All known aliases (for fuzzy search fallback).
  static Map<String, String> get all => _aliases;
}

// ── App resolver ──────────────────────────────────────────────────────────────

class AppResolver {
  /// Resolve a query to a package ID.
  ///
  /// Resolution order:
  ///   1. Exact alias match
  ///   2. Alias starts-with match
  ///   3. Alias contains match
  ///   4. Treat query as a raw package ID (e.g. "com.whatsapp")
  static String? resolve(String query) {
    final q = query.toLowerCase().trim();
    if (q.isEmpty) return null;

    // 1. Exact
    final exact = AppAliasMap.resolve(q);
    if (exact != null) return exact;

    // 2. Starts-with (avoid 1-char keys: "crex".startsWith("c") must not match)
    for (final entry in AppAliasMap.all.entries) {
      if (entry.key.length == 1) continue;
      if (entry.key.startsWith(q) || (q.startsWith(entry.key) && entry.key.length >= 2)) {
        return entry.value;
      }
    }

    // 3. Contains — never use q.contains(shortKey): "crex" falsely contained "x", "yt", "fb".
    const minToken = 3;
    for (final entry in AppAliasMap.all.entries) {
      if (entry.key.contains(q)) {
        return entry.value;
      }
      if (entry.key.length >= minToken && q.contains(entry.key)) {
        return entry.value;
      }
    }

    // 4. Raw package ID (e.g. "com.whatsapp")
    if (q.contains('.')) return q;

    return null;
  }
}

// ── App launcher ──────────────────────────────────────────────────────────────

class AppLauncherService {
  /// Launch an app by name or package ID.
  ///
  /// Returns ActionResult:
  ///   ok     — app launched successfully
  ///   failed — app not found or launch error
  static Future<ActionResult> launch(String appName) async {
    debugPrint('[FRIDAY] AppLauncherService.launch  name="$appName"');

    if (appName.trim().isEmpty) {
      return ActionResult.failed('No app name provided.');
    }

    // Resolve to package ID (aliases → installed launcher apps)
    String? packageId = AppResolver.resolve(appName);
    packageId ??= await _resolveInstalled(appName);
    if (packageId == null) {
      debugPrint('[FRIDAY] No package found for "$appName"');
      return ActionResult.failed(
        'App "$appName" not found. '
        'Try using the full app name or package ID.',
      );
    }

    debugPrint('[FRIDAY] Resolved "$appName" → $packageId');

    // Prefer native launch intent — reliable across OEMs vs android_intent_plus action strings.
    final native = await NativeDeviceService.launchPackage(packageId);
    if (native['ok'] == true) {
      debugPrint('[FRIDAY] Launched $packageId (native)');
      return ActionResult.ok('Opening $appName.');
    }

    try {
      final intent = AndroidIntent(
        action:  'android.intent.action.MAIN',
        package: packageId,
        flags:   [Flag.FLAG_ACTIVITY_NEW_TASK],
      );
      await intent.launch();
      debugPrint('[FRIDAY] Launched $packageId (android_intent fallback)');
      return ActionResult.ok('Opening $appName.');
    } on PlatformException catch (e) {
      // ActivityNotFoundException — app not installed
      if (e.code == 'ACTIVITY_NOT_FOUND' ||
          (e.message ?? '').contains('No Activity found') ||
          (e.message ?? '').contains('not installed')) {
        debugPrint('[FRIDAY] App not installed: $packageId');
        return ActionResult.failed(
          '$appName is not installed on your phone.',
        );
      }
      debugPrint('[FRIDAY] Launch PlatformException: ${e.message}');
      return ActionResult.failed('Could not open $appName: ${e.message}');
    } catch (e) {
      debugPrint('[FRIDAY] Launch error: $e');
      return ActionResult.failed('Launch error: $e');
    }
  }

  /// Uses PackageManager query from Kotlin when aliases miss (dynamic installs).
  static Future<String?> _resolveInstalled(String query) async {
    final m = await NativeDeviceService.resolveLaunchableApp(query);
    if (m['ok'] == true && m['package'] is String) {
      return m['package'] as String;
    }
    return null;
  }
}
