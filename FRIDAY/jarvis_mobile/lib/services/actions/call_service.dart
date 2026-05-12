// ignore_for_file: dangling_library_doc_comments
/// call_service.dart
/// Handles phone call initiation for the FRIDAY app.
///
/// Architecture
/// ────────────
/// • Stateless — no singleton needed, each call is independent.
/// • Permission-first — requests CALL_PHONE before direct dialling.
/// • Graceful fallback — if CALL_PHONE denied, opens dialer (ACTION_DIAL).
/// • Contact resolution — searches device contacts by name if input is not
///   a phone number. Requires READ_CONTACTS permission.
/// • Returns ActionResult (same type as FlashlightService) for consistency.
///
/// Call modes
/// ──────────
/// 1. Direct call  (CALL_PHONE granted)  → dials immediately, no user tap
/// 2. Dialer open  (CALL_PHONE denied)   → opens dialer pre-filled, user taps
///
/// Future contact syncing
/// ──────────────────────
/// ContactResolver is a separate class — swap it out for a server-side
/// contact cache when that feature is built, without touching CallService.

import 'package:flutter/foundation.dart';
import 'package:flutter_contacts/flutter_contacts.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:url_launcher/url_launcher.dart';

import 'flashlight_service.dart';   // re-uses ActionResult

// ── Contact resolver ──────────────────────────────────────────────────────────

class ContactResolver {
  /// Resolve a contact name or number to a dialable phone number.
  ///
  /// If [query] looks like a phone number already, returns it as-is.
  /// Otherwise searches device contacts for a fuzzy name match.
  /// Returns null if no match found or permission denied.
  static Future<String?> resolve(String query) async {
    final cleaned = query.trim();
    if (cleaned.isEmpty) return null;

    // Already a phone number — digits, spaces, +, -, ()
    if (RegExp(r'^[\d\s\+\-\(\)]+$').hasMatch(cleaned)) {
      return cleaned.replaceAll(RegExp(r'\s'), '');
    }

    // Need READ_CONTACTS to search by name
    final granted = await _requestContactsPermission();
    if (!granted) {
      debugPrint('[FRIDAY] READ_CONTACTS denied — cannot resolve "$cleaned"');
      return null;
    }

    try {
      final contacts = await FlutterContacts.getContacts(
        withProperties: true,
        withPhoto: false,
      );

      final queryLower = cleaned.toLowerCase();

      // 1. Exact display name match
      for (final c in contacts) {
        if (c.displayName.toLowerCase() == queryLower) {
          final number = _firstNumber(c);
          if (number != null) {
            debugPrint('[FRIDAY] Contact exact match: ${c.displayName} → $number');
            return number;
          }
        }
      }

      // 2. Starts-with match
      for (final c in contacts) {
        if (c.displayName.toLowerCase().startsWith(queryLower)) {
          final number = _firstNumber(c);
          if (number != null) {
            debugPrint('[FRIDAY] Contact prefix match: ${c.displayName} → $number');
            return number;
          }
        }
      }

      // 3. Contains match
      for (final c in contacts) {
        if (c.displayName.toLowerCase().contains(queryLower)) {
          final number = _firstNumber(c);
          if (number != null) {
            debugPrint('[FRIDAY] Contact contains match: ${c.displayName} → $number');
            return number;
          }
        }
      }

      debugPrint('[FRIDAY] No contact found for "$cleaned"');
      return null;

    } catch (e) {
      debugPrint('[FRIDAY] Contact search error: $e');
      return null;
    }
  }

  static String? _firstNumber(Contact c) {
    if (c.phones.isEmpty) return null;
    // Prefer mobile, then any
    final mobile = c.phones.where(
      (p) => p.label == PhoneLabel.mobile,
    ).toList();
    final phone = mobile.isNotEmpty ? mobile.first : c.phones.first;
    final n = phone.number.replaceAll(RegExp(r'\s'), '');
    return n.isEmpty ? null : n;
  }

  static Future<bool> _requestContactsPermission() async {
    var status = await Permission.contacts.status;
    if (status.isGranted) return true;
    if (status.isDenied) {
      status = await Permission.contacts.request();
    }
    return status.isGranted;
  }
}

// ── Call service ──────────────────────────────────────────────────────────────

class CallService {
  /// Initiate a call to [contact] (name or phone number).
  ///
  /// Flow:
  ///   1. Resolve contact name → phone number (via ContactResolver)
  ///   2. Request CALL_PHONE permission
  ///   3a. If granted  → ACTION_CALL (direct dial, no user tap)
  ///   3b. If denied   → ACTION_DIAL (opens dialer, user taps call)
  ///
  /// Returns ActionResult with status "ok", "failed", or "denied".
  static Future<ActionResult> call(String contact) async {
    debugPrint('[FRIDAY] CallService.call  contact="$contact"');

    if (contact.trim().isEmpty) {
      return ActionResult.failed('No contact name provided.');
    }

    // ── Step 1: Resolve to phone number ───────────────────────────────────
    String? number = await ContactResolver.resolve(contact);

    if (number == null) {
      // Could not resolve — pass the raw name to the dialer as a fallback
      // The dialer may handle it or show an empty field
      debugPrint('[FRIDAY] Could not resolve "$contact" — using raw string');
      number = contact;
    }

    // ── Step 2: Try direct call (CALL_PHONE) ──────────────────────────────
    final callPermission = await Permission.phone.status;
    bool canDirectCall = callPermission.isGranted;

    if (!canDirectCall && callPermission.isDenied) {
      debugPrint('[FRIDAY] Requesting CALL_PHONE permission…');
      final result = await Permission.phone.request();
      canDirectCall = result.isGranted;
    }

    // ── Step 3a: Direct call ──────────────────────────────────────────────
    if (canDirectCall) {
      final uri = Uri(scheme: 'tel', path: number);
      try {
        final launched = await launchUrl(uri);
        if (launched) {
          debugPrint('[FRIDAY] Direct call initiated → $number');
          return ActionResult.ok('Calling $contact now.');
        }
      } catch (e) {
        debugPrint('[FRIDAY] Direct call failed: $e — falling back to dialer');
      }
    }

    // ── Step 3b: Fallback — open dialer ───────────────────────────────────
    debugPrint('[FRIDAY] Opening dialer for $number');
    final dialUri = Uri(scheme: 'tel', path: number);
    try {
      final launched = await launchUrl(
        dialUri,
        mode: LaunchMode.externalApplication,
      );
      if (launched) {
        final reason = canDirectCall
            ? 'Dialer opened for $contact.'
            : 'CALL_PHONE permission denied — dialer opened. Tap call to proceed.';
        return ActionResult(
          status:  canDirectCall ? 'ok' : 'denied',
          message: reason,
        );
      }
      return ActionResult.failed('Could not open dialer for $contact.');
    } catch (e) {
      debugPrint('[FRIDAY] Dialer launch error: $e');
      return ActionResult.failed('Dialer error: $e');
    }
  }
}
