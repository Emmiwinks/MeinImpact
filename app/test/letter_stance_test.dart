import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/app/theme/mi_theme.dart';
import 'package:meinimpact/src/core/network/api_client.dart';
import 'package:meinimpact/src/core/network/sse_event_parser.dart';
import 'package:meinimpact/src/core/security/token_store.dart';
import 'package:meinimpact/src/features/feed/data/remote_opportunity_repository.dart';
import 'package:meinimpact/src/features/feed/domain/letter_stance.dart';
import 'package:meinimpact/src/features/feed/presentation/widgets/letter_stance_picker.dart';

void main() {
  test('wire values match the backend enum', () {
    expect(
      [for (final s in LetterStance.values) s.wire],
      ['strongly_against', 'against', 'open', 'for', 'strongly_for'],
    );
    expect(
      [for (final s in LetterStance.values) s.label],
      ['sehr dagegen', 'dagegen', 'offen', 'dafür', 'sehr dafür'],
    );
  });

  group('RemoteOpportunityRepository.streamLetter', () {
    test('sends no stance for open, so older servers keep working', () async {
      final api = _RecordingApi();
      final chunks = await RemoteOpportunityRepository(api)
          .streamLetter('o-1', notes: '  ')
          .toList();

      expect(chunks, ['Hallo']);
      expect(api.bodies.single, {'opportunity_id': 'o-1'});
    });

    test('sends the picked stance with the notes', () async {
      final api = _RecordingApi();
      await RemoteOpportunityRepository(api)
          .streamLetter(
            'o-1',
            notes: ' Bitte nicht. ',
            stance: LetterStance.stronglyAgainst,
          )
          .toList();

      expect(api.bodies.single, {
        'opportunity_id': 'o-1',
        'notes': 'Bitte nicht.',
        'stance': 'strongly_against',
      });
    });
  });

  testWidgets('picker marks one pill selected and reports taps',
      (tester) async {
    var value = LetterStance.open;
    await tester.pumpWidget(
      MaterialApp(
        theme: miTheme(Brightness.light),
        home: Scaffold(
          body: StatefulBuilder(
            builder: (context, setState) => LetterStancePicker(
              value: value,
              onChanged: (s) => setState(() => value = s),
            ),
          ),
        ),
      ),
    );

    expect(find.text('Deine Haltung'), findsOneWidget);
    await tester.tap(find.text('dafür'));
    await tester.pump();
    expect(value, LetterStance.inFavor);

    final selected = tester
        .widgetList<Semantics>(find.byType(Semantics))
        .where((s) => s.properties.selected == true)
        .toList();
    expect(selected, hasLength(1));
  });

  testWidgets('a disabled picker ignores taps', (tester) async {
    var value = LetterStance.open;
    await tester.pumpWidget(
      MaterialApp(
        theme: miTheme(Brightness.dark),
        home: Scaffold(
          body: LetterStancePicker(
            value: value,
            enabled: false,
            onChanged: (s) => value = s,
          ),
        ),
      ),
    );

    await tester.tap(find.text('sehr dafür'));
    await tester.pump();
    expect(value, LetterStance.open);
  });
}

class _RecordingApi extends ApiClient {
  _RecordingApi()
      : super(
          baseUrl: Uri.parse('https://api.example.test/'),
          tokenStore: InMemoryTokenStore(),
        );

  final bodies = <Map<String, Object?>>[];

  @override
  Stream<SseEvent> postSse(String path, Map<String, Object?> body) async* {
    expect(path, '/v1/letters/stream');
    bodies.add(body);
    yield const SseEvent(event: 'message', data: 'Hallo');
    yield const SseEvent(event: 'message', data: '[DONE]');
  }
}
