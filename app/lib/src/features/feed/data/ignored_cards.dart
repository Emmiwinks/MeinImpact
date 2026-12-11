import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../domain/user_profile.dart';
import 'opportunity_relevance_ranker.dart';

/// How long a card stays out of the hand after the user swiped past it
/// without doing anything with it. Then it may be dealt again.
const kIgnoredLifetime = Duration(days: 30);

/// Cards the user saw in a hand and left alone, by opportunity id, with
/// when that happened. Those are not dealt again (see [dealHand]) until
/// the mark expires ([kIgnoredLifetime]), the profile that ranked them
/// changes ([profileKey]), or the pool runs out of other cards. Kept on
/// the device only.
@immutable
class IgnoredCards {
  const IgnoredCards({this.marks = const {}, this.profileKey});

  factory IgnoredCards.fromJson(Map<String, Object?> json) => IgnoredCards(
        marks: {
          for (final MapEntry(:key, :value)
              in (json['marks'] as Map<String, Object?>? ?? {}).entries)
            if (DateTime.tryParse(value as String? ?? '') case final at?)
              key: at,
        },
        profileKey: json['profile'] as String?,
      );

  final Map<String, DateTime> marks;

  /// The profile the marks were made under; see [handProfileKey].
  final String? profileKey;

  /// Whether [card] (or any option of a bundle) is marked.
  bool isIgnored(RankedOpportunity card) =>
      cardIds(card).any(marks.containsKey);

  /// When [card] was marked; the earliest of a bundle's options.
  DateTime? markedAt(RankedOpportunity card) {
    DateTime? first;
    for (final id in cardIds(card)) {
      final at = marks[id];
      if (at != null && (first == null || at.isBefore(first))) first = at;
    }
    return first;
  }

  IgnoredCards mark(RankedOpportunity card, DateTime now) => IgnoredCards(
        marks: {...marks, for (final id in cardIds(card)) id: now},
        profileKey: profileKey,
      );

  IgnoredCards unmark(RankedOpportunity card) {
    final ids = cardIds(card);
    if (!ids.any(marks.containsKey)) return this;
    return IgnoredCards(
      marks: {...marks}..removeWhere((id, _) => ids.contains(id)),
      profileKey: profileKey,
    );
  }

  /// The marks that still count for a deal under [profileKey] at [now]:
  /// none after a profile change, none older than [kIgnoredLifetime], and
  /// none for cards no longer in [poolIds].
  IgnoredCards current({
    required String profileKey,
    required DateTime now,
    required Set<String> poolIds,
  }) {
    if (profileKey != this.profileKey) {
      return IgnoredCards(profileKey: profileKey);
    }
    return IgnoredCards(
      marks: {
        for (final MapEntry(:key, :value) in marks.entries)
          if (poolIds.contains(key) && now.difference(value) < kIgnoredLifetime)
            key: value,
      },
      profileKey: profileKey,
    );
  }

  Map<String, Object?> toJson() => {
        'marks': {
          for (final MapEntry(:key, :value) in marks.entries)
            key: value.toIso8601String(),
        },
        'profile': profileKey,
      };
}

/// The opportunity ids a hand card stands for: a bundle's options, or the
/// card itself.
Set<String> cardIds(RankedOpportunity card) => card.isBundle
    ? {for (final o in card.options) o.opportunity.id}
    : {card.opportunity.id};

/// A fingerprint of what ranks the hand and that the user sets: Werte,
/// Lebenslagen, Ort and Stadthaushalt. Learned interests are left out, as
/// they change with every opened card. Only compared, never sent.
String handProfileKey(UserProfile profile) {
  final werte = profile.werte.entries.toList()
    ..sort((a, b) => a.key.compareTo(b.key));
  final prioritaeten = profile.prioritaeten.entries.toList()
    ..sort((a, b) => a.key.compareTo(b.key));
  final canonical = jsonEncode([
    [for (final e in werte) '${e.key}=${e.value}'],
    profile.lebenslagen.toList()..sort(),
    profile.plz,
    profile.region,
    profile.home?.kreis,
    [for (final e in prioritaeten) '${e.key}=${e.value}'],
    profile.browsing,
  ]);
  // FNV-1a, 32 bit: stable across runs, unlike String.hashCode.
  var hash = 0x811c9dc5;
  for (final byte in utf8.encode(canonical)) {
    hash = ((hash ^ byte) * 0x01000193) & 0xffffffff;
  }
  return hash.toRadixString(16);
}

/// Where the marks are kept.
abstract interface class IgnoredCardsStore {
  Future<IgnoredCards> load();
  Future<void> save(IgnoredCards cards);
}

/// Encrypted on the device, like the action log and the thrown-away cards.
class SecureIgnoredCardsStore implements IgnoredCardsStore {
  const SecureIgnoredCardsStore({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'ignored_cards_v1';

  final FlutterSecureStorage _storage;

  @override
  Future<IgnoredCards> load() async {
    try {
      final raw = await _storage.read(key: _key);
      if (raw == null) return const IgnoredCards();
      return IgnoredCards.fromJson(jsonDecode(raw) as Map<String, Object?>);
    } catch (error) {
      debugPrint('Ignored cards could not be read: $error');
      return const IgnoredCards();
    }
  }

  @override
  Future<void> save(IgnoredCards cards) async {
    try {
      await _storage.write(key: _key, value: jsonEncode(cards.toJson()));
    } catch (error) {
      // The hand simply deals these cards again next time.
      debugPrint('Ignored cards could not be saved: $error');
    }
  }
}

/// Kept for the session only; for tests and the demo shell.
class InMemoryIgnoredCardsStore implements IgnoredCardsStore {
  InMemoryIgnoredCardsStore([this.cards = const IgnoredCards()]);

  IgnoredCards cards;

  @override
  Future<IgnoredCards> load() async => cards;

  @override
  Future<void> save(IgnoredCards cards) async => this.cards = cards;
}
