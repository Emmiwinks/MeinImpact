import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/app/theme/mi_theme.dart';
import 'package:meinimpact/src/features/feed/domain/letter_recipients.dart';
import 'package:meinimpact/src/features/feed/domain/home_location.dart';
import 'package:meinimpact/src/features/feed/domain/opportunity.dart';
import 'package:meinimpact/src/features/feed/domain/opportunity_repository.dart';
import 'package:meinimpact/src/features/tracking/data/starred_actions_store.dart';
import 'package:meinimpact/src/features/tracking/data/tracked_resend_store.dart';
import 'package:meinimpact/src/features/tracking/domain/action_log.dart';
import 'package:meinimpact/src/features/tracking/domain/impact_news.dart';
import 'package:meinimpact/src/features/tracking/domain/impact_status.dart';
import 'package:meinimpact/src/features/tracking/wirkung_tab.dart';

import 'support/text_finder.dart';

void main() {
  group('ImpactNewsFeed', () {
    test('parses the API feed by opportunity id', () {
      final feed = ImpactNewsFeed.fromJson({
        'opportunities': [
          {
            'opportunity_id': 'a',
            'checked_at': '2026-11-11T08:00:00Z',
            'items': [
              {
                'level': 'exact',
                'kind': 'statement',
                'title': 'Stadtrat äußert sich',
                'url': 'https://www.dnn.de/artikel',
                'snippet': 'Der Stadtrat …',
                'published_on': '2026-11-10',
              },
            ],
          },
          {
            'opportunity_id': 'b',
            'checked_at': '2026-11-11T09:00:00Z',
            'items': <Object?>[],
          },
        ],
      });

      final item = feed['a']!.items.single;
      expect(item.isStatement, isTrue);
      expect(item.isBackground, isFalse);
      expect(item.publishedOn, DateTime(2026, 11, 10));
      expect(feed['b']!.items, isEmpty);
      expect(feed['c'], isNull);
      // A server before #31 sends no status.
      expect(feed['a']!.status, isNull);
    });

    test('parses the status of tracked actions, searched or not', () {
      final feed = ImpactNewsFeed.fromJson({
        'opportunities': [
          {
            'opportunity_id': 'v',
            'checked_at': null,
            'items': <Object?>[],
            'ended': true,
            'closes_on': '2026-11-26',
            'ended_on': '2026-11-26',
            'support_count': null,
            'support_goal': null,
            'council': {
              'steps': [
                {
                  'meeting_on': '2026-11-26',
                  'body': 'Stadtrat',
                  'deciding': true,
                  'result': 'Ersetzung',
                },
              ],
              'decision_url': 'https://oparl.example/b.pdf',
            },
          },
        ],
      });

      final entry = feed['v']!;
      expect(entry.checkedAt, isNull);
      final status = entry.status!;
      expect(status.ended, isTrue);
      expect(status.endedOn, DateTime(2026, 11, 26));
      final step = status.council!.steps.single;
      expect(step.resultLabel, 'Durch neuen Antrag ersetzt');
      expect(status.council!.decisionUrl, 'https://oparl.example/b.pdf');
    });

    test('result words in plain German', () {
      String? label(String? result) => CouncilStep(
            meetingOn: DateTime(2026),
            body: 'Stadtrat',
            deciding: true,
            result: result,
          ).resultLabel;

      expect(label('Zustimmung'), 'Angenommen');
      expect(label('Zustimmung mit Ergänzung'), 'Angenommen mit Änderungen');
      expect(label('Ablehnung'), 'Abgelehnt');
      expect(label('Vertagung durch Einreicher'), 'Vertagt');
      expect(label('1. Lesung abgeschlossen'), 'Erste Lesung');
      expect(label('gewählt'), 'gewählt');
      expect(label(null), isNull);
    });
  });

  group('WirkungTab', () {
    testWidgets('without done actions it explains how to start',
        (tester) async {
      await _pump(tester, const ImpactNewsFeed(), const []);

      expect(find.textContaining('Noch keine Aktion erledigt'), findsOneWidget);
    });

    testWidgets('shows only the own actions, each with its state',
        (tester) async {
      final feed = ImpactNewsFeed({
        'found': ImpactNewsEntry(
          checkedAt: DateTime.utc(2026, 11, 10),
          items: const [
            ImpactNewsItem(
              level: 'exact',
              kind: 'news',
              title: 'Petition übergeben',
              url: 'https://www.mdr.de/nachrichten/1',
              snippet: 'Die Unterschriften wurden übergeben.',
            ),
          ],
        ),
        'nothing': ImpactNewsEntry(checkedAt: DateTime.utc(2026, 11, 10)),
        'someone-elses': ImpactNewsEntry(
          checkedAt: DateTime.utc(2026, 11, 10),
          items: const [
            ImpactNewsItem(
              level: 'exact',
              kind: 'news',
              title: 'Fremde Meldung',
              url: 'https://example.org',
              snippet: '',
            ),
          ],
        ),
      });
      Uri? opened;
      await _pump(
        tester,
        feed,
        [_entry('found'), _entry('nothing'), _entry('waiting')],
        openPage: (_, url) async => opened = url,
      );

      expect(findText('Petition übergeben'), findsOneWidget);
      expect(findText('mdr.de'), findsOneWidget);
      expect(findText('Fremde Meldung'), findsNothing);
      expect(
        find.textContaining('Noch keine Berichte gefunden'),
        findsOneWidget,
      );
      expect(find.textContaining('Wir suchen bald'), findsOneWidget);
      expect(findText('3 Aktionen erledigt'), findsOneWidget);
      expect(findText('1 davon mit Berichten'), findsOneWidget);

      await tester.ensureVisible(findText('Petition übergeben'));
      await tester.pumpAndSettle();
      await tester.tap(findText('Petition übergeben'));
      expect(opened, Uri.parse('https://www.mdr.de/nachrichten/1'));
    });

    testWidgets('only background news is labelled as such', (tester) async {
      final feed = ImpactNewsFeed({
        'found': ImpactNewsEntry(
          checkedAt: DateTime.utc(2026, 11, 10),
          items: const [
            ImpactNewsItem(
              level: 'background',
              kind: 'news',
              title: 'Klimaschutz in Sachsen',
              url: 'https://www.mdr.de/2',
              snippet: '',
            ),
          ],
        ),
      });
      await _pump(tester, feed, [_entry('found')]);

      expect(find.textContaining('Hintergrund zum Thema'), findsOneWidget);
      expect(findText('Hintergrund'), findsOneWidget);
      // Background alone does not count as a report on the action.
      expect(findText('Noch keine Berichte dazu'), findsOneWidget);
    });

    testWidgets('an action can be starred and the star is kept',
        (tester) async {
      final store = _MemoryStarStore({'other'});
      await _pump(
        tester,
        const ImpactNewsFeed(),
        [_entry('found')],
        starredStore: store,
      );

      await tester.tap(find.byTooltip('Folgen'));
      await tester.pumpAndSettle();
      expect(find.byTooltip('Nicht mehr folgen'), findsOneWidget);
      expect(store.saved, {'other', 'found'});

      await tester.tap(find.byTooltip('Nicht mehr folgen'));
      await tester.pumpAndSettle();
      expect(store.saved, {'other'});
    });

    testWidgets('tapping a done petition opens its page in the app browser', (
      tester,
    ) async {
      Uri? opened;
      await _pump(
        tester,
        const ImpactNewsFeed(),
        [_entry('found')],
        openPage: (_, url) async => opened = url,
      );

      final handle = tester.ensureSemantics();
      expect(
        tester.getSemantics(
          find.ancestor(
            of: findText('Petition found'),
            matching: find.byType(InkWell),
          ),
        ),
        isSemantics(
          isButton: true,
          hasTapAction: true,
          label: 'Petition found\nKI-generierter Text\n'
              'Petition · WeAct · erledigt am 09.11.2026',
        ),
      );
      handle.dispose();

      await tester.tap(findText('Petition found'));
      expect(
        opened,
        Uri.parse('https://weact.campact.de/petitions/found'),
      );
    });

    testWidgets('a failed feed still lists the actions', (tester) async {
      await _pump(tester, null, [_entry('found')]);

      expect(findText('Petition found'), findsOneWidget);
      expect(find.textContaining('nicht geladen werden'), findsOneWidget);
    });

    testWidgets('a running petition shows its deadline and count',
        (tester) async {
      await _pump(
        tester,
        ImpactNewsFeed({
          'p': _status(
            ImpactStatus(
              ended: false,
              closesOn: DateTime(2027, 1, 31),
              supportCount: 1234,
              supportGoal: 2500,
            ),
          ),
        }),
        [_entry('p')],
      );

      expect(findText('Läuft noch bis 31.01.2027'), findsOneWidget);
      expect(findText('1.234 von 2.500 Unterschriften'), findsOneWidget);
      // Not searched for news yet
      expect(find.textContaining('Wir suchen bald'), findsOneWidget);
    });

    testWidgets('an ended petition says so with its count', (tester) async {
      await _pump(
        tester,
        ImpactNewsFeed({
          'p': _status(
            ImpactStatus(
              ended: true,
              closesOn: DateTime(2026, 11, 30),
              endedOn: DateTime(2026, 11, 30),
              supportCount: 4812,
            ),
          ),
        }),
        [_entry('p')],
      );

      expect(findText('Beendet am 30.11.2026'), findsOneWidget);
      expect(findText('4.812 Unterschriften'), findsOneWidget);
    });

    testWidgets('without a status the saved deadline tells running from ended',
        (tester) async {
      await _pump(
        tester,
        null,
        [
          _entry('old', closesOn: DateTime(2026, 12, 1)),
          _entry('open', closesOn: DateTime(2026, 12, 20)),
        ],
      );

      expect(findText('Beendet am 01.12.2026'), findsOneWidget);
      expect(findText('Läuft noch bis 20.12.2026'), findsOneWidget);
    });

    testWidgets('an upcoming vote shows its meeting', (tester) async {
      await _pump(
        tester,
        ImpactNewsFeed({
          'v': _status(
            ImpactStatus(
              ended: false,
              closesOn: DateTime(2026, 12, 17),
              council: CouncilStatus(
                steps: [_step(DateTime(2026, 12, 17), null)],
              ),
            ),
          ),
        }),
        [_vote('v')],
      );

      expect(findText('Abstimmung am 17.12.2026 im Stadtrat'), findsOneWidget);
    });

    testWidgets('a held vote without result says it follows', (tester) async {
      await _pump(
        tester,
        ImpactNewsFeed({
          'v': _status(
            ImpactStatus(
              ended: false,
              closesOn: DateTime(2026, 12, 4),
              council: CouncilStatus(
                steps: [_step(DateTime(2026, 12, 4), null)],
              ),
            ),
          ),
        }),
        [_vote('v')],
      );

      expect(findText('Stadtrat, 04.12.2026 · Ergebnis folgt'), findsOneWidget);
    });

    testWidgets('a decided vote shows its result and the decision',
        (tester) async {
      Uri? opened;
      await _pump(
        tester,
        ImpactNewsFeed({
          'v': _status(
            ImpactStatus(
              ended: true,
              closesOn: DateTime(2026, 11, 26),
              endedOn: DateTime(2026, 11, 26),
              council: CouncilStatus(
                steps: [
                  _step(DateTime(2026, 11, 26), 'Zustimmung mit Änderung'),
                ],
                decisionUrl: 'https://oparl.example/beschluss.pdf',
              ),
            ),
          ),
        }),
        [_vote('v')],
        openPage: (_, url) async => opened = url,
      );

      expect(findText('Angenommen mit Änderungen'), findsOneWidget);
      expect(findText('Stadtrat, 26.11.2026'), findsOneWidget);
      await tester.tap(findText('Beschluss lesen'));
      expect(opened, Uri.parse('https://oparl.example/beschluss.pdf'));
    });

    testWidgets('a postponed vote shows its new date and earlier steps',
        (tester) async {
      await _pump(
        tester,
        ImpactNewsFeed({
          'v': _status(
            ImpactStatus(
              ended: false,
              closesOn: DateTime(2026, 12, 17),
              council: CouncilStatus(
                steps: [
                  _step(
                    DateTime(2026, 9, 7),
                    'Zustimmung',
                    deciding: false,
                    body: 'Stadtbezirksbeirat Neustadt',
                  ),
                  _step(DateTime(2026, 10, 29), 'Vertagung'),
                  _step(
                    DateTime(2026, 11, 5),
                    'Ablehnung',
                    deciding: false,
                    body: 'Bauausschuss',
                  ),
                  _step(DateTime(2026, 11, 26), 'Vertagung durch Einreicher'),
                  _step(DateTime(2026, 12, 17), null),
                ],
              ),
            ),
          ),
        }),
        [_vote('v')],
      );

      expect(findText('1 frühere Beratung'), findsOneWidget);
      expect(findText('Vertagt'), findsNWidgets(2));
      expect(findText('Abgelehnt'), findsOneWidget);
      expect(findText('Neuer Termin: 17.12.2026'), findsOneWidget);
      expect(findText('Angenommen'), findsNothing);
    });

    testWidgets('a lost mark is sent once more, only once', (tester) async {
      final repository = _NewsRepository(
        ImpactNewsFeed({'listed': ImpactNewsEntry(checkedAt: DateTime(2026))}),
      );
      final store = _MemoryResendStore({'resent-before'});
      await _pump(
        tester,
        null,
        [_entry('listed'), _entry('lost'), _entry('resent-before')],
        repository: repository,
        resendStore: store,
      );

      expect(repository.marked, ['lost']);
      expect(store.saved, {'resent-before', 'lost'});
    });
  });
}

Future<void> _pump(
  WidgetTester tester,
  ImpactNewsFeed? feed,
  List<ActionLogEntry> done, {
  PageOpener? openPage,
  StarredActionsStore? starredStore,
  TrackedResendStore? resendStore,
  _NewsRepository? repository,
}) async {
  // A tall phone, so every played card is built in the lazy list.
  tester.view.physicalSize = const Size(412, 3000);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      theme: miTheme(Brightness.dark),
      home: Scaffold(
        body: WirkungTab(
          opportunityRepository: repository ?? _NewsRepository(feed),
          doneActions: done,
          openPage: openPage ?? (_, __) async {},
          starredStore: starredStore ?? _MemoryStarStore(),
          resendStore: resendStore ?? _MemoryResendStore(),
          now: () => DateTime(2026, 12, 9, 10),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

ImpactNewsEntry _status(ImpactStatus status) => ImpactNewsEntry(status: status);

CouncilStep _step(
  DateTime day,
  String? result, {
  bool deciding = true,
  String body = 'Stadtrat',
}) =>
    CouncilStep(meetingOn: day, body: body, deciding: deciding, result: result);

ActionLogEntry _vote(String id) => ActionLogEntry(
      opportunityId: id,
      doneAt: DateTime.utc(2026, 11, 9),
      via: ActionVia.letter,
      title: 'Abstimmung $id',
      kind: OpportunityKind.decision,
      sourceOrg: 'Ratsinformationssystem Dresden',
      sourceUrl: 'https://ratsinfo.dresden.de/$id',
    );

ActionLogEntry _entry(String id, {DateTime? closesOn}) => ActionLogEntry(
      closesOn: closesOn,
      opportunityId: id,
      doneAt: DateTime.utc(2026, 11, 9),
      via: ActionVia.inAppBrowser,
      title: 'Petition $id',
      kind: OpportunityKind.petition,
      sourceOrg: 'WeAct',
      sourceUrl: 'https://weact.campact.de/petitions/$id',
    );

class _MemoryStarStore extends StarredActionsStore {
  _MemoryStarStore([Set<String> initial = const {}]) : saved = {...initial};

  Set<String> saved;

  @override
  Future<Set<String>> load() async => {...saved};

  @override
  Future<void> save(Set<String> ids) async => saved = {...ids};
}

class _NewsRepository implements OpportunityRepository {
  _NewsRepository(this.feed);

  // Null: the request fails.
  final ImpactNewsFeed? feed;

  @override
  Future<ImpactNewsFeed> impactNews() async =>
      feed ?? (throw StateError('offline'));

  @override
  Future<List<Opportunity>> pool({String? kreis}) async => const [];

  @override
  Future<PlzLookup?> locate(String plz) async => null;

  @override
  Stream<String> streamLetter(String opportunityId, {String? notes}) =>
      const Stream.empty();

  @override
  Future<LetterRecipients> letterRecipients(String opportunityId) async =>
      const LetterRecipients();

  final List<String> marked = [];

  @override
  Future<void> markTracked(String opportunityId) async =>
      marked.add(opportunityId);
}

class _MemoryResendStore extends TrackedResendStore {
  _MemoryResendStore([Set<String> initial = const {}]) : saved = {...initial};

  Set<String> saved;

  @override
  Future<Set<String>> load() async => {...saved};

  @override
  Future<void> save(Set<String> ids) async => saved = {...ids};
}
