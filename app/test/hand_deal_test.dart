import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/features/feed/data/hand_deal.dart';
import 'package:meinimpact/src/features/feed/data/ignored_cards.dart';
import 'package:meinimpact/src/features/feed/data/opportunity_relevance_ranker.dart';
import 'package:meinimpact/src/features/feed/domain/home_location.dart';
import 'package:meinimpact/src/features/feed/domain/interest_weights.dart';
import 'package:meinimpact/src/features/feed/domain/opportunity.dart';
import 'package:meinimpact/src/features/feed/domain/user_profile.dart';

RankedOpportunity _card(String id, {OpportunityBundle? bundle}) =>
    RankedOpportunity(
      opportunity: Opportunity(
        id: id,
        sourceOrg: 'src',
        sourceUrl: 'https://example.org/$id',
        kind: OpportunityKind.petition,
        isAnnounced: false,
        region: 'x',
        title: id,
        summary: id,
        affectedTags: const [],
        werteRelevanz: const {},
        proArgumente: const [],
        contraArgumente: const [],
        personalImpactSnippets: const {},
        firstSeenAt: DateTime(2026, 11, 1),
        // One level for all, so mixHand keeps the ranking as it is.
        gebiet: 'kommune',
        bundle: bundle,
      ),
      matchedSnippet: null,
      matchStrength: 0.5,
    );

// Ranked best first: c1 .. c[count].
List<RankedOpportunity> _ranked(int count) =>
    [for (var i = 1; i <= count; i++) _card('c$i')];

List<String> _ids(Iterable<RankedOpportunity> cards) =>
    [for (final c in cards) c.opportunity.id];

List<String> _hand(List<RankedOpportunity> cards, IgnoredCards ignored) =>
    _ids(dealHand(cards, ignored: ignored, handSize: 5).take(5));

final _now = DateTime(2026, 12, 8, 12);

IgnoredCards _marked(List<RankedOpportunity> cards, {DateTime? at}) {
  var ignored = const IgnoredCards(profileKey: 'p');
  for (final c in cards) {
    ignored = ignored.mark(c, at ?? _now);
  }
  return ignored;
}

void main() {
  group('dealHand', () {
    test('without marks the hand is the top five by rank', () {
      final cards = _ranked(12);
      expect(
        _hand(cards, const IgnoredCards()),
        ['c1', 'c2', 'c3', 'c4', 'c5'],
      );
    });

    test('ignored cards sit out and the next ranks move up', () {
      final cards = _ranked(12);
      final ignored = _marked(cards.take(5).toList());

      expect(_hand(cards, ignored), ['c6', 'c7', 'c8', 'c9', 'c10']);
    });

    test('ignored cards close the list, so Alle ansehen still has all', () {
      final cards = _ranked(7);
      final dealt = dealHand(
        cards,
        ignored: _marked([cards[0], cards[2]]),
        handSize: 5,
      );

      expect(_ids(dealt), ['c2', 'c4', 'c5', 'c6', 'c7', 'c1', 'c3']);
    });

    test('a second round of marks moves on to ranks 11 and on', () {
      final cards = _ranked(15);
      final ignored = _marked(cards.take(10).toList());

      expect(_hand(cards, ignored), ['c11', 'c12', 'c13', 'c14', 'c15']);
    });

    test('when too few are left, the oldest ignored come back first', () {
      final cards = _ranked(7);
      var ignored = const IgnoredCards(profileKey: 'p');
      // c1 was ignored first, c5 last.
      for (var i = 0; i < 5; i++) {
        ignored = ignored.mark(cards[i], _now.add(Duration(minutes: i)));
      }

      // Two fresh ones (c6, c7) and the three ignored longest ago.
      expect(_hand(cards, ignored), ['c1', 'c2', 'c3', 'c6', 'c7']);
    });

    test('the hand is never empty while there is a card', () {
      final cards = _ranked(3);
      expect(_hand(cards, _marked(cards)), ['c1', 'c2', 'c3']);
      expect(_hand(const [], _marked(cards)), isEmpty);
    });

    test('a bundle counts as ignored when any of its options is', () {
      const bundle = OpportunityBundle(
        id: 'b',
        header: 'B',
        title: 'B',
        summary: 'B',
        label: 'B',
        difference: 'B',
      );
      final a = _card('a', bundle: bundle);
      final b = _card('b1', bundle: bundle);
      final card = a.withOptions([a, b]);
      final ignored = const IgnoredCards().mark(card, _now);

      expect(ignored.marks.keys, unorderedEquals(['a', 'b1']));
      expect(ignored.isIgnored(b.withOptions([b])), isTrue);
      expect(ignored.unmark(card).marks, isEmpty);
    });
  });

  group('IgnoredCards', () {
    test('unmarking a card that was never marked changes nothing', () {
      final ignored = _marked([_card('c1')]);
      expect(identical(ignored.unmark(_card('c2')), ignored), isTrue);
      expect(ignored.unmark(_card('c1')).marks, isEmpty);
    });

    test('marking again moves the card to the back of the queue', () {
      final c1 = _card('c1');
      final ignored = const IgnoredCards()
          .mark(c1, _now)
          .mark(c1, _now.add(const Duration(days: 1)));
      expect(ignored.markedAt(c1), _now.add(const Duration(days: 1)));
    });

    test('a profile change clears every mark', () {
      final ignored = _marked(_ranked(5));
      final current = ignored.current(
        profileKey: 'other',
        now: _now,
        poolIds: {'c1', 'c2'},
      );
      expect(current.marks, isEmpty);
      expect(current.profileKey, 'other');
    });

    test('marks expire, and marks for cards no longer open go', () {
      final old = _now.subtract(kIgnoredLifetime);
      final ignored = _marked([_card('c1')], at: old)
          .mark(_card('c2'), _now)
          .mark(_card('gone'), _now);

      final current = ignored.current(
        profileKey: 'p',
        now: _now,
        poolIds: {'c1', 'c2'},
      );
      expect(current.marks.keys, ['c2']);
    });

    test('survives a round trip through JSON', () {
      final ignored = _marked([_card('c1'), _card('c2')]);
      final back = IgnoredCards.fromJson(ignored.toJson());
      expect(back.marks, ignored.marks);
      expect(back.profileKey, 'p');
      expect(IgnoredCards.fromJson(const {}).marks, isEmpty);
    });

    test('the in-memory store keeps what it was given', () async {
      final store = InMemoryIgnoredCardsStore();
      await store.save(_marked([_card('c1')]));
      expect((await store.load()).marks.keys, ['c1']);
    });
  });

  group('handProfileKey', () {
    const base = UserProfile(
      werte: {'a': 1, 'b': -1},
      lebenslagen: {'mieter', 'eltern'},
      plz: '01099',
      prioritaeten: {'bildung': 3},
    );

    test('ignores order and learned interests', () {
      const same = UserProfile(
        werte: {'b': -1, 'a': 1},
        lebenslagen: {'eltern', 'mieter'},
        plz: '01099',
        prioritaeten: {'bildung': 3},
        interests: InterestWeights(weights: {'Verkehr': 2}),
      );
      expect(handProfileKey(same), handProfileKey(base));
    });

    test('changes with Werte, Lebenslagen and Ort', () {
      final key = handProfileKey(base);
      expect(
        handProfileKey(base.copyWith(werte: {'a': 0, 'b': -1})),
        isNot(key),
      );
      expect(
        handProfileKey(base.copyWith(lebenslagen: {'mieter'})),
        isNot(key),
      );
      expect(
        handProfileKey(
          const UserProfile(
            werte: {'a': 1, 'b': -1},
            lebenslagen: {'mieter', 'eltern'},
            plz: '01067',
            prioritaeten: {'bildung': 3},
          ),
        ),
        isNot(key),
      );
      expect(
        handProfileKey(
          base.copyWith(
            home: const HomeLocation(kreis: '14612', lat: 51, lon: 13.7),
          ),
        ),
        isNot(key),
      );
    });
  });
}
