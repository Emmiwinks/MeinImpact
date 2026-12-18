import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/app/theme/mi_theme.dart';
import 'package:meinimpact/src/core/speech/speech_input.dart';
import 'package:meinimpact/src/features/feed/presentation/widgets/letter_notes_field.dart';
import 'package:meinimpact/src/features/onboarding/consent_screen.dart';

class _FakeSpeech implements SpeechInput {
  _FakeSpeech([this.availability = SpeechAvailability.ready]);

  final SpeechAvailability availability;
  int prepared = 0;
  int listened = 0;
  int stopped = 0;
  void Function(String words)? onWords;
  VoidCallback? onStopped;

  @override
  Future<SpeechAvailability> prepare() async {
    prepared++;
    return availability;
  }

  @override
  Future<void> listen({
    required void Function(String words) onWords,
    required VoidCallback onStopped,
  }) async {
    listened++;
    this.onWords = onWords;
    this.onStopped = onStopped;
  }

  @override
  Future<void> stop() async => stopped++;
}

Future<TextEditingController> _pump(
  WidgetTester tester,
  _FakeSpeech speech, {
  String text = '',
  bool enabled = true,
  bool supported = true,
  int maxLength = 1000,
}) async {
  final controller = TextEditingController(text: text);
  addTearDown(controller.dispose);
  await tester.pumpWidget(
    MaterialApp(
      theme: miTheme(Brightness.light),
      home: Scaffold(
        body: LetterNotesField(
          controller: controller,
          speech: speech,
          enabled: enabled,
          supported: supported,
          maxLength: maxLength,
        ),
      ),
    ),
  );
  return controller;
}

void main() {
  testWidgets('dictates after the existing text and shows it is listening',
      (tester) async {
    final speech = _FakeSpeech();
    final controller = await _pump(tester, speech, text: 'Ich bin dagegen.');

    expect(find.text('Ich höre zu …'), findsNothing);
    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();

    expect(speech.listened, 1);
    expect(find.text('Ich höre zu …'), findsOneWidget);
    expect(find.byTooltip('Diktieren beenden'), findsOneWidget);

    // Partial results grow; each replaces the last, nothing doubles.
    speech.onWords!('Der Radweg');
    speech.onWords!('Der Radweg ist zu teuer');
    expect(controller.text, 'Ich bin dagegen. Der Radweg ist zu teuer');
    expect(controller.selection.baseOffset, controller.text.length);

    speech.onStopped!();
    await tester.pump();
    expect(find.text('Ich höre zu …'), findsNothing);
    expect(find.byTooltip('Diktieren'), findsOneWidget);
  });

  testWidgets('a second dictation appends to the first', (tester) async {
    final speech = _FakeSpeech();
    final controller = await _pump(tester, speech);

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();
    speech.onWords!('Erstens');
    speech.onStopped!();
    await tester.pump();

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();
    speech.onWords!('zweitens');
    expect(controller.text, 'Erstens zweitens');
  });

  testWidgets('the stop button stops listening', (tester) async {
    final speech = _FakeSpeech();
    await _pump(tester, speech);

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();
    await tester.tap(find.byTooltip('Diktieren beenden'));
    await tester.pump();

    expect(speech.stopped, 1);
    expect(find.text('Ich höre zu …'), findsNothing);
  });

  testWidgets('dictation stays within the field limit', (tester) async {
    final speech = _FakeSpeech();
    final controller = await _pump(tester, speech, text: 'abc', maxLength: 10);

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();
    speech.onWords!('defghijklmnop');

    expect(controller.text, 'abc defghi');
  });

  testWidgets('a denied microphone gives a hint and keeps the button',
      (tester) async {
    final speech = _FakeSpeech(SpeechAvailability.denied);
    final controller = await _pump(tester, speech, text: 'bleibt');

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();

    final hint = find.textContaining('braucht die App dein Mikrofon');
    expect(hint, findsOneWidget);
    expect(speech.listened, 0);
    expect(find.byTooltip('Diktieren'), findsOneWidget);
    expect(controller.text, 'bleibt');
  });

  testWidgets('no recognizer hides the button after a hint', (tester) async {
    final speech = _FakeSpeech(SpeechAvailability.unavailable);
    await _pump(tester, speech);

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();

    expect(
      find.textContaining('geht auf diesem Handy leider nicht'),
      findsOneWidget,
    );
    expect(find.byTooltip('Diktieren'), findsNothing);
    expect(speech.listened, 0);
  });

  testWidgets('hidden where dictation is not supported', (tester) async {
    await _pump(tester, _FakeSpeech(), supported: false);
    expect(find.byTooltip('Diktieren'), findsNothing);
    // The field itself stays.
    expect(find.byType(TextField), findsOneWidget);
  });

  test('dictation is offered on Android and iOS, not elsewhere', () {
    bool supportedOn(TargetPlatform platform) {
      debugDefaultTargetPlatformOverride = platform;
      try {
        return LetterNotesField(
          controller: TextEditingController(),
          speech: _FakeSpeech(),
        ).supported;
      } finally {
        debugDefaultTargetPlatformOverride = null;
      }
    }

    expect(supportedOn(TargetPlatform.android), isTrue);
    expect(supportedOn(TargetPlatform.iOS), isTrue);
    expect(supportedOn(TargetPlatform.windows), isFalse);
    expect(supportedOn(TargetPlatform.linux), isFalse);
  });

  testWidgets('the microphone sits inside the field', (tester) async {
    await _pump(tester, _FakeSpeech());
    final field = tester.getRect(find.byType(TextField));
    final mic = tester.getRect(find.byTooltip('Diktieren'));
    expect(field.contains(mic.center), isTrue);
    // Bottom corner, not centred on a tall field.
    expect(mic.center.dy, greaterThan(field.center.dy));
  });

  testWidgets('the counter follows dictated text', (tester) async {
    final speech = _FakeSpeech();
    await _pump(tester, speech, text: 'abc', maxLength: 20);
    expect(find.text('3/20'), findsOneWidget);

    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();
    speech.onWords!('def');
    await tester.pump();
    expect(find.text('7/20'), findsOneWidget);
  });

  testWidgets('disabled while the letter is drafted, which ends listening',
      (tester) async {
    final speech = _FakeSpeech();
    await _pump(tester, speech);
    await tester.tap(find.byTooltip('Diktieren'));
    await tester.pump();

    await _pump(tester, speech, enabled: false);
    await tester.pump();

    expect(speech.stopped, 1);
    final button = tester.widget<IconButton>(find.byType(IconButton));
    expect(button.onPressed, isNull);
  });

  testWidgets('the consent screen says what dictation does', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: miTheme(Brightness.light),
        home: ConsentScreen(onAgree: () {}),
      ),
    );

    expect(
      find.textContaining('Die Aufnahme bekommen wir nie', findRichText: true),
      findsOneWidget,
    );
  });
}
