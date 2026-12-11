import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Done actions whose anonymous "tracked" mark the app sent a second time,
/// because Mein Impact's feed did not list them (the first mark was lost
/// offline). Each is resent once, never again. Kept on the device and
/// encrypted like the action log.
class TrackedResendStore {
  const TrackedResendStore({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'tracked_resent_v1';

  final FlutterSecureStorage _storage;

  /// The resent ids; empty when nothing is saved or it cannot be read.
  Future<Set<String>> load() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return {};
      return (jsonDecode(raw) as List<Object?>).cast<String>().toSet();
    } catch (error) {
      debugPrint('Resent marks could not be read: $error');
      return {};
    }
  }

  Future<void> save(Set<String> ids) async {
    try {
      await _storage.write(key: _key, value: jsonEncode(ids.toList()));
    } catch (error) {
      // At worst a mark is sent once more next time.
      debugPrint('Resent marks could not be saved: $error');
    }
  }
}
