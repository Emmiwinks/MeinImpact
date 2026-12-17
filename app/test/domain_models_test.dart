import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/features/feed/data/opportunity_relevance_ranker.dart';
import 'package:meinimpact/src/features/feed/domain/interest_weights.dart';
import 'package:meinimpact/src/features/feed/domain/lebenslagen_search.dart';
import 'package:meinimpact/src/features/feed/domain/opportunity.dart';
import 'package:meinimpact/src/features/feed/domain/user_profile.dart';
import 'package:meinimpact/src/features/feed/presentation/hand/action_card.dart';

Opportunity _opportunity({
  String id = 'opp-1',
  List<String> affectedTags = const [],
  List<String> lebenslagen = const [],
  Map<String, double> werteRelevanz = const {},
  Map<String, String> personalImpactSnippets = const {},
  OpportunityKind kind = OpportunityKind.petition,
  DateTime? closesOn,
  int? supportCount,
  int? everyday,
  int? accessible,
  bool login = false,
}) {
  return Opportunity(
    id: id,
    sourceOrg: 'openPetition',
    sourceUrl: 'https://example.org/$id',
    kind: kind,
    isAnnounced: false,
    region: 'bund',
    title: 'Title $id',
    summary: 'Summary $id',
    affectedTags: affectedTags,
    lebenslagen: lebenslagen,
    werteRelevanz: werteRelevanz,
    proArgumente: const [],
    contraArgumente: const [],
    personalImpactSnippets: personalImpactSnippets,
    firstSeenAt: DateTime(2026, 11, 1),
    closesOn: closesOn,
    supportCount: supportCount,
    everydayRelevance: everyday,
    accessibility: accessible,
    needsLogin: login,
  );
}

void main() {
  group('Opportunity.fromJson', () {
    test('maps the full backend shape', () {
      final opportunity = Opportunity.fromJson({
        'id': 'opp-1',
        'source_org': 'Beteiligungsportal Sachsen',
        'source_url': 'https://buergerbeteiligung.sachsen.de/portal/x',
        'kind': 'public_display',
        'status': 'announced',
        'region': 'dresden',
        'locality': 'Landeshauptstadt Dresden',
        'organizer': 'Landeshauptstadt Dresden',
        'title': 'Soll am Alten Leipziger Bahnhof gebaut werden?',
        'summary': 'Zusammenfassung.',
        'affected_tags': ['Wohnen/Miete'],
        'werte_relevanz': {'wandel_tradition': 1},
        'geld': [
          {'bereich': 'strassen', 'richtung': -1},
        ],
        'pro_argumente': ['Argument 1'],
        'contra_argumente': ['Gegenargument 1'],
        'personal_impact_snippets': {
          'wohnsituation:mieter': 'Betrifft dich direkt.',
        },
        'districts': ['Mockritz'],
        'opens_on': '2026-11-02',
        'closes_on': '2026-12-04',
        'support_count': 3,
        'support_goal': null,
        'support_count_as_of': '2026-11-01T12:00:00Z',
        'first_seen_at': '2026-11-01T12:00:00Z',
        'needs_login': true,
      });

      expect(opportunity.kind, OpportunityKind.publicDisplay);
      expect(opportunity.needsLogin, isTrue);
      expect(opportunity.isAnnounced, isTrue);
      expect(opportunity.region, 'dresden');
      expect(opportunity.organizer, 'Landeshauptstadt Dresden');
      expect(opportunity.districts, ['Mockritz']);
      expect(opportunity.affectedTags, ['Wohnen/Miete']);
      expect(opportunity.werteRelevanz, {'wandel_tradition': 1.0});
      expect(opportunity.geld.single.bereich, 'strassen');
      expect(opportunity.geld.single.richtung, -1);
      expect(opportunity.opensOn, DateTime.parse('2026-11-02'));
      expect(opportunity.closesOn, DateTime.parse('2026-12-04'));
      expect(opportunity.supportCount, 3);
      expect(
        opportunity.personalImpactSnippets['wohnsituation:mieter'],
        'Betrifft dich direkt.',
      );
    });

    test('handles absent optional fields and unknown kinds', () {
      final opportunity = Opportunity.fromJson({
        'id': 'opp-2',
        'source_org': 'WeAct',
        'source_url': 'https://example.org',
        'kind': 'something_new',
        'status': 'open',
        'region': 'bund',
        'title': 'x',
        'summary': 'x',
        'first_seen_at': '2026-11-01T12:00:00Z',
      });

      expect(opportunity.kind, OpportunityKind.other);
      expect(opportunity.needsLogin, isFalse);
      expect(opportunity.isAnnounced, isFalse);
      expect(opportunity.districts, isEmpty);
      expect(opportunity.affectedTags, isEmpty);
      expect(opportunity.werteRelevanz, isEmpty);
      expect(opportunity.geld, isEmpty);
      expect(opportunity.closesOn, isNull);
      expect(opportunity.supportCount, isNull);
      expect(opportunity.personalImpactSnippets, isEmpty);
    });
  });

  group('Opportunity.daysLeft', () {
    final now = DateTime(2026, 11, 1, 18, 30);

    test('counts whole calendar days, 0 on the last day', () {
      expect(_opportunity(closesOn: DateTime(2026, 11, 4)).daysLeft(now), 3);
      expect(_opportunity(closesOn: DateTime(2026, 11, 1)).daysLeft(now), 0);
    });

    test('is null without an end date or after it', () {
      expect(_opportunity().daysLeft(now), isNull);
      expect(
        _opportunity(closesOn: DateTime(2026, 10, 31)).daysLeft(now),
        isNull,
      );
    });
  });

  group('OpportunityKind', () {
    test('maps every backend kind and labels its call to action', () {
      expect(
        OpportunityKind.fromWire('petition').callToAction,
        'Petition ansehen',
      );
      expect(
        OpportunityKind.fromWire('consultation').callToAction,
        'Konsultation ansehen',
      );
      expect(
        OpportunityKind.fromWire('public_display'),
        OpportunityKind.publicDisplay,
      );
      expect(OpportunityKind.fromWire('survey'), OpportunityKind.survey);
      expect(OpportunityKind.fromWire(null), OpportunityKind.other);
    });
  });
  group('UserProfile Lebenslagen', () {
    test('unlock the backend snippet keys, formatted exactly', () {
      const profile = UserProfile(
        lebenslagen: {'mieter', 'oepnv', 'kita_kinder', 'studierend', 'lgbtq'},
      );

      expect(profile.snippetKeys, {
        'wohnsituation:mieter',
        'oepnv_nutzung:true',
        'hat_kinder:true',
        'erwerbsstatus:schueler_student',
      });
      expect(const UserProfile().snippetKeys, isEmpty);
    });

    test('a profile saved before the catalog keeps its answers', () {
      final profile = UserProfile.fromJson(const {
        'betroffenheitsprofil': {
          'wohnsituation': 'eigentuemer',
          'oepnv_nutzung': false,
          'auto_nutzung': true,
          'hat_kinder': true,
          'erwerbsstatus': 'arbeitslos',
          'pflege_betroffen': true,
          'migrationshintergrund': false,
        },
      });

      expect(profile.lebenslagen, {
        'eigentuemer',
        'autofahrer',
        'eltern',
        'arbeitssuchend',
        'pflegende_angehoerige',
      });
    });

    test('round-trips through JSON and drops ids the catalog lacks', () {
      const profile = UserProfile(lebenslagen: {'eltern', 'beruf_kita'});

      final restored = UserProfile.fromJson({
        ...profile.toJson(),
        'lebenslagen': ['eltern', 'beruf_kita', 'removed_later'],
      });

      expect(
        UserProfile.fromJson(profile.toJson()).lebenslagen,
        profile.lebenslagen,
      );
      expect(restored.lebenslagen, {'eltern', 'beruf_kita'});
    });
  });

  group('searchLebenslagen', () {
    List<String> ids(String query) =>
        searchLebenslagen(query).map((l) => l.id).toList();

    test('finds occupations through synonyms', () {
      expect(ids('Erzieherin'), contains('beruf_kita'));
      expect(ids('Bäcker'), contains('beruf_lebensmittel'));
    });

    test('tolerates umlaut spelling and a typo', () {
      expect(ids('baecker'), contains('beruf_lebensmittel'));
      expect(ids('erziherin'), contains('beruf_kita'));
    });

    test('puts word starts before inner matches, empty query finds nothing',
        () {
      final arzt = ids('arzt');
      expect(arzt.first, 'beruf_medizin'); // synonym "arzt"
      expect(arzt, contains('beruf_tier')); // inside "tierarzt"
      expect(ids(''), isEmpty);
      expect(ids('   '), isEmpty);
    });
  });

  group('UserProfile axis derivation', () {
    test('derives axes from werte question scores under the new names', () {
      const profile = UserProfile(
        werte: {
          'wirtschaft_gleichheit': -2,
          'wirtschaft_staat': -1,
          'diplomatie_nation': 2,
        },
      );

      expect(profile.axisEqualityMarkets, -1.5);
      expect(profile.axisNationGlobe, 1.0);
      expect(profile.axisLibertyAuthority, 0.0);
      expect(profile.axisTraditionProgress, 0.0);
    });

    test('Stadthaushalt coins survive a save and load', () {
      const profile = UserProfile(prioritaeten: {'kultur': 6, 'strassen': 0});

      final loaded = UserProfile.fromJson(profile.toJson());

      expect(loaded.prioritaeten, {'kultur': 6, 'strassen': 0});
      expect(UserProfile.fromJson(const {}).prioritaeten, isEmpty);
    });
  });

  group('Ebene', () {
    test('comes from the gebiet, so a new city needs no change', () {
      expect(Ebene.of(''), Ebene.bund);
      expect(Ebene.of('14'), Ebene.land);
      expect(Ebene.of('14612'), Ebene.kommune);
      expect(Ebene.of('05315'), Ebene.kommune);
    });
  });

  group('OpportunityRelevanceRanker', () {
    const ranker = OpportunityRelevanceRanker();

    test('never drops an opportunity, regardless of match', () {
      final pool = [
        _opportunity(id: 'a'),
        _opportunity(id: 'b', affectedTags: const ['Wohnen/Miete']),
      ];
      final ranked = ranker.rank(pool, const UserProfile());
      expect(ranked, hasLength(2));
    });

    test('each card keeps the parts of its score, for beta feedback', () {
      final pool = [
        _opportunity(id: 'a', everyday: 5, accessible: 5),
        _opportunity(
          id: 'b',
          personalImpactSnippets: const {'wohnsituation:mieter': 'Du.'},
          werteRelevanz: const {'wirtschaft_gleichheit': 1},
        ),
      ];
      const profile = UserProfile(
        lebenslagen: {'mieter'},
        werte: {
          'wirtschaft_gleichheit': -2,
          'wirtschaft_staat': -1,
          'diplomatie_nation': 1,
          'freiheit_staat': 1,
        },
      );
      final ranked = ranker.rank(pool, profile);
      final b = ranked.firstWhere((r) => r.opportunity.id == 'b');
      expect(b.parts.situation, greaterThan(0));
      // A petition against the user's stance pulls the card down.
      expect(b.parts.haltung, lessThan(0));
      // The order is the order of the totals.
      expect(
        ranked.map((r) => r.parts.total).toList(),
        [...ranked.map((r) => r.parts.total)]..sort((x, y) => y.compareTo(x)),
      );
      expect(b.parts.toFeedback(position: 3), {
        'position': 3,
        'score': b.parts.total,
        'appeal': b.opportunity.appeal,
        'situation': b.parts.situation,
        'interest': 0.0,
        'locality': b.parts.locality,
        'haltung': b.parts.haltung,
        'exploration': false,
      });
      // A bundle's face keeps its own parts.
      expect(b.withOptions([b, ranked.first]).parts, same(b.parts));
    });

    test('a card in an exploration slot says so in its parts', () {
      final now = DateTime(2026, 11, 23);
      final pool = [
        for (var i = 0; i < 5; i++)
          _opportunity(id: 'liked-$i', affectedTags: const ['Verkehr']),
        _opportunity(id: 'new', affectedTags: const ['Kultur']),
      ];
      final profile = UserProfile(
        interests: InterestWeights(
          weights: const {'Verkehr': 0.8},
          asOf: now,
        ),
      );
      final ranked = ranker.rank(pool, profile, now: now);
      final explored = ranked.where((r) => r.parts.exploration).toList();
      expect(explored.single.opportunity.id, 'new');
      expect(ranked.indexOf(explored.single), 4);
    });

    test('opportunities with a matched personal snippet rank above others', () {
      final matched = _opportunity(
        id: 'matched',
        personalImpactSnippets: const {
          'wohnsituation:mieter': 'Betrifft dich.',
        },
      );
      final unmatched = _opportunity(id: 'unmatched');
      const profile = UserProfile(lebenslagen: {'mieter'});

      final ranked = ranker.rank([unmatched, matched], profile);

      expect(ranked.first.opportunity.id, 'matched');
      expect(ranked.first.matchedSnippet, 'Betrifft dich.');
      expect(ranked.last.matchedSnippet, isNull);
    });

    // 4 answered questions, the minimum for the Werteprofil to count; the
    // user agrees with the left statement of question 1.
    const werteProfile = UserProfile(
      werte: {
        'wirtschaft_gleichheit': -2,
        'wirtschaft_staat': -1,
        'diplomatie_nation': 1,
        'freiheit_staat': 1,
      },
    );

    test(
        'a petition the user would likely sign ranks above one they would '
        'not', () {
      final sign = _opportunity(
        id: 'sign',
        werteRelevanz: const {'wirtschaft_gleichheit': -1},
      );
      final oppose = _opportunity(
        id: 'oppose',
        werteRelevanz: const {'wirtschaft_gleichheit': 1},
      );

      final ranked = ranker.rank([oppose, sign], werteProfile);

      expect(ranked.first.opportunity.id, 'sign');
      expect(ranked.first.haltung, 1.0);
      expect(ranked.last.haltung, -1.0);
    });

    test('an open procedure rises with how much the user cares, either side',
        () {
      for (final side in [-1.0, 1.0]) {
        final decision = _opportunity(
          kind: OpportunityKind.decision,
          werteRelevanz: {'wirtschaft_gleichheit': side},
        );

        final ranked = ranker.rank([decision], werteProfile);

        expect(ranked.single.haltung, 1.0);
      }
    });

    test('the Werteprofil stays out with under 4 answers', () {
      final opportunity = _opportunity(
        werteRelevanz: const {'wirtschaft_gleichheit': -1},
      );
      const profile = UserProfile(werte: {'wirtschaft_gleichheit': -2});

      final ranked = ranker.rank([opportunity], profile);

      expect(ranked.single.haltung, 0);
    });

    test('Stadthaushalt coins weigh against the fullest pot, not a cap', () {
      Opportunity spends(String id, String bereich, int richtung) =>
          Opportunity.fromJson({
            ..._json(id),
            'kind': 'decision',
            'geld': [
              {'bereich': bereich, 'richtung': richtung},
            ],
          });
      const profile = UserProfile(
        prioritaeten: {'oepnv_rad': 9, 'gruen_klima': 5, 'strassen': 0},
      );

      double haltungOf(Opportunity o) =>
          ranker.rank([o], profile).single.haltung;

      expect(haltungOf(spends('bus', 'oepnv_rad', 1)), 1.0);
      expect(haltungOf(spends('gruen', 'gruen_klima', 1)), closeTo(0.38, 0.01));
      // On an open procedure a pot the user left empty does not count
      expect(haltungOf(spends('strasse', 'strassen', 1)), 0);
    });

    test('a personal snippet counts by how rare it is in the pool', () {
      final pool = [
        for (var i = 0; i < 9; i++)
          _opportunity(
            id: 'mieter$i',
            personalImpactSnippets: const {'wohnsituation:mieter': 'Miete.'},
          ),
        _opportunity(
          id: 'rente',
          personalImpactSnippets: const {'erwerbsstatus:rentner': 'Rente.'},
        ),
      ];
      const profile = UserProfile(lebenslagen: {'mieter', 'rentner'});

      final ranked = ranker.rank(pool, profile);

      expect(ranked.first.opportunity.id, 'rente');
      expect(ranked.first.matchStrength, 1.0);
      expect(ranked.last.matchStrength, lessThan(0.4));
      expect(ranked.last.matchedSnippet, 'Miete.');
    });

    test('of two matching snippets, the rarer one counts and is shown', () {
      final pool = [
        for (var i = 0; i < 9; i++)
          _opportunity(
            id: 'mieter$i',
            personalImpactSnippets: const {'wohnsituation:mieter': 'Miete.'},
          ),
        _opportunity(
          id: 'both',
          personalImpactSnippets: const {
            'wohnsituation:mieter': 'Miete.',
            'erwerbsstatus:rentner': 'Rente.',
          },
        ),
      ];
      // "mieter" first, so the profile's own key order would pick it
      const profile = UserProfile(lebenslagen: {'mieter', 'rentner'});

      final both = ranker
          .rank(pool, profile)
          .singleWhere((r) => r.opportunity.id == 'both');

      expect(both.matchedSnippet, 'Rente.');
      expect(both.matchStrength, 1.0);
    });

    test('an exploration slot never goes to a card without topics', () {
      final now = DateTime(2026, 11, 23);
      final pool = [
        for (var i = 0; i < 5; i++)
          _opportunity(id: 'liked-$i', affectedTags: const ['Verkehr']),
        _opportunity(id: 'untagged', everyday: 5, accessible: 5),
      ];
      final profile = UserProfile(
        interests: InterestWeights(
          weights: const {'Verkehr': 0.8},
          asOf: now,
        ),
      );

      final ranked = ranker.rank(pool, profile, now: now);

      expect(ranked.where((r) => r.parts.exploration), isEmpty);
    });

    test('a match outweighs a small appeal gap but not a large one', () {
      final niche = _opportunity(id: 'niche', everyday: 1, accessible: 3);
      final everyday = _opportunity(id: 'everyday', everyday: 5, accessible: 5);
      final matchedNiche = _opportunity(
        id: 'matched-niche',
        everyday: 2,
        accessible: 2,
        personalImpactSnippets: const {'hat_kinder:true': 'Betrifft dich.'},
      );
      final matchedAverage = _opportunity(
        id: 'matched-average',
        everyday: 3,
        accessible: 3,
        personalImpactSnippets: const {'hat_kinder:true': 'Betrifft dich.'},
      );
      final good = _opportunity(id: 'good', everyday: 4, accessible: 4);
      const profile = UserProfile(lebenslagen: {'eltern'});

      final ranked = ranker.rank(
        [niche, everyday, matchedNiche, matchedAverage, good],
        profile,
      );

      // matched-average (0.5 + bonus) beats the better unmatched 'good'
      // (0.75); an unmatched perfect card (1.0) beats a matched niche one.
      expect(
        ranked.map((r) => r.opportunity.id),
        ['everyday', 'matched-average', 'good', 'matched-niche', 'niche'],
      );
    });

    test('a picked Lebenslage on the card counts as a situation match', () {
      final matched = _opportunity(id: 'matched', lebenslagen: ['lgbtq']);
      final other = _opportunity(id: 'other', lebenslagen: ['rentner']);
      const profile = UserProfile(lebenslagen: {'lgbtq'});

      final ranked = ranker.rank([other, matched], profile);

      expect(ranked.first.opportunity.id, 'matched');
      expect(ranked.first.matchedLebenslage, 'lgbtq');
      expect(ranked.first.isSituationMatch, isTrue);
      expect(ranked.last.isSituationMatch, isFalse);
    });

    test('a rare Lebenslage counts more than one on most cards', () {
      // 'eltern' on 9 of 10 cards, 'pflegende_angehoerige' on one.
      final pool = [
        for (var i = 0; i < 8; i++)
          _opportunity(id: 'broad$i', lebenslagen: ['eltern']),
        _opportunity(id: 'eltern', lebenslagen: ['eltern']),
        _opportunity(id: 'pflege', lebenslagen: ['pflegende_angehoerige']),
      ];
      const profile = UserProfile(
        lebenslagen: {'eltern', 'pflegende_angehoerige'},
      );

      final ranked = ranker.rank(pool, profile);
      final pflege = ranked.firstWhere((r) => r.opportunity.id == 'pflege');
      final eltern = ranked.firstWhere((r) => r.opportunity.id == 'eltern');

      expect(ranked.first.opportunity.id, 'pflege');
      expect(pflege.matchStrength, 1.0);
      expect(eltern.matchStrength, lessThan(0.4));
      expect(eltern.matchStrength, greaterThan(0));
    });

    test('only the card main Lebenslage is named, secondary ones still rank',
        () {
      final card = _opportunity(lebenslagen: ['wohngeld', 'eltern']);
      final other = _opportunity(id: 'other', lebenslagen: ['rentner']);

      final secondary = ranker.rank(
        [card, other],
        const UserProfile(lebenslagen: {'eltern'}),
      ).firstWhere((r) => r.opportunity.id == 'opp-1');
      final main = ranker.rank(
        [card, other],
        const UserProfile(lebenslagen: {'wohngeld'}),
      ).firstWhere((r) => r.opportunity.id == 'opp-1');

      expect(secondary.matchedLebenslage, isNull);
      expect(secondary.isSituationMatch, isTrue);
      expect(main.matchedLebenslage, 'wohngeld');
    });

    test('card reason names a public Lebenslage but never a private one', () {
      RankedOpportunity ranked(String? lebenslage, {String? tag}) =>
          RankedOpportunity(
            opportunity: _opportunity(),
            matchedSnippet: null,
            matchedLebenslage: lebenslage,
            interestTag: tag,
          );

      expect(whyLine(ranked('eltern')), 'Weil du „Eltern“ angegeben hast');
      expect(whyLine(ranked('lgbtq')), 'Weil es zu deinen Angaben passt');
      expect(
        whyLine(ranked(null, tag: 'Umwelt/Natur')),
        'Weil du dich für Umwelt/Natur interessierst',
      );
      expect(whyLine(ranked(null)), isNull);
    });

    test('unscored opportunities count as average appeal', () {
      expect(_opportunity().appeal, 0.5);
      expect(_opportunity(everyday: 5, accessible: 5).appeal, 1.0);
      expect(_opportunity(everyday: 1, accessible: 1).appeal, 0.0);
    });

    test('a login to create first costs appeal, never below zero', () {
      expect(
        _opportunity(everyday: 5, accessible: 5, login: true).appeal,
        0.75,
      );
      expect(_opportunity(everyday: 1, accessible: 1, login: true).appeal, 0.0);
    });
  });
}

Map<String, Object?> _json(String id) => {
      'id': id,
      'source_org': 'Ratsinfo',
      'source_url': 'https://example.org/$id',
      'kind': 'petition',
      'status': 'open',
      'region': 'dresden',
      'title': 'Title $id',
      'summary': 'Summary $id',
      'affected_tags': <String>[],
      'werte_relevanz': <String, Object?>{},
      'pro_argumente': <String>[],
      'contra_argumente': <String>[],
      'personal_impact_snippets': <String, Object?>{},
      'first_seen_at': '2026-11-01T00:00:00Z',
    };
