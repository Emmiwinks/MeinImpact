import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../domain/letter_stance.dart';

/// A letter in progress: kept so the text survives Android ending the app
/// while the user is in their mail app (a first-time Gmail setup can take
/// that long).
@immutable
class LetterDraft {
  const LetterDraft({
    required this.notes,
    required this.stance,
    required this.letter,
    required this.selected,
    required this.savedAt,
  });

  final String notes;
  final LetterStance stance;
  final String letter;
  // Selected office addresses.
  final Set<String> selected;
  final DateTime savedAt;

  Map<String, Object?> toJson() => {
        'notes': notes,
        'stance': stance.wire,
        'letter': letter,
        'selected': selected.toList(),
        'saved_at': savedAt.toIso8601String(),
      };

  static LetterDraft fromJson(Map<String, Object?> json) => LetterDraft(
        notes: json['notes'] as String? ?? '',
        stance: LetterStance.values.firstWhere(
          (stance) => stance.wire == json['stance'],
          orElse: () => LetterStance.open,
        ),
        letter: json['letter'] as String? ?? '',
        selected: ((json['selected'] as List<Object?>?) ?? const [])
            .cast<String>()
            .toSet(),
        savedAt: DateTime.parse(json['saved_at'] as String),
      );
}

/// Letter drafts by opportunity id, on the device only and encrypted like
/// the action log. The stance is political preference data: it never
/// leaves the phone except with the draft request itself.
class LetterDraftStore {
  const LetterDraftStore({
    FlutterSecureStorage? storage,
    DateTime Function()? now,
  })  : _storage = storage ?? const FlutterSecureStorage(),
        _now = now ?? DateTime.now;

  static const _key = 'letter_drafts_v1';

  /// A draft older than this is dropped: the vote it was for is over.
  static const keepFor = Duration(days: 30);

  final FlutterSecureStorage _storage;
  final DateTime Function() _now;

  Future<LetterDraft?> load(String opportunityId) async =>
      (await _readAll())[opportunityId];

  Future<void> save(String opportunityId, LetterDraft draft) async {
    final all = await _readAll();
    all[opportunityId] = draft;
    await _writeAll(all);
  }

  Future<void> clear(String opportunityId) async {
    final all = await _readAll();
    if (all.remove(opportunityId) != null) await _writeAll(all);
  }

  // Unreadable drafts count as none; stale ones are left out.
  Future<Map<String, LetterDraft>> _readAll() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return {};
      final cutoff = _now().subtract(keepFor);
      return {
        for (final entry in (jsonDecode(raw) as Map<String, Object?>).entries)
          if (LetterDraft.fromJson(entry.value! as Map<String, Object?>)
              case final draft when draft.savedAt.isAfter(cutoff))
            entry.key: draft,
      };
    } catch (error) {
      debugPrint('Letter drafts could not be read: $error');
      return {};
    }
  }

  Future<void> _writeAll(Map<String, LetterDraft> all) async {
    try {
      await _storage.write(
        key: _key,
        value: jsonEncode({
          for (final entry in all.entries) entry.key: entry.value.toJson(),
        }),
      );
    } catch (error) {
      // The clipboard copy is the fallback.
      debugPrint('Letter draft could not be saved: $error');
    }
  }
}
