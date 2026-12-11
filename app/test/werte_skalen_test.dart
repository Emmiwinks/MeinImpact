import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/app/theme/mi_theme.dart';
import 'package:meinimpact/src/features/feed/presentation/widgets/werte_karte.dart';

void main() {
  // The scales on a card the size of the profile's back face.
  Future<void> pump(WidgetTester tester, List<double> values) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: miTheme(Brightness.dark),
        home: Scaffold(
          body: Center(
            child: SizedBox(
              width: 188,
              height: 192,
              child: WerteSkalen(values: values),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> explain(WidgetTester tester, int axis) async {
    await tester.tap(find.byKey(ValueKey('werte-achse-$axis')));
    await tester.pumpAndSettle();
  }

  testWidgets('each symbol opens its axis with both poles', (tester) async {
    await pump(tester, const [0, 0, 0, 0]);

    for (final (axis, name, left, right) in [
      (0, 'Wirtschaft', 'Umverteilung', 'Freier Markt'),
      (1, 'Diplomatie', 'National', 'International'),
      (2, 'Freiheit', 'Bürgerrechte', 'Sicherheit'),
      (3, 'Wandel', 'Bewahren', 'Verändern'),
    ]) {
      await explain(tester, axis);
      final sheet = find.byKey(ValueKey('werte-erklaerung-$axis'));
      expect(sheet, findsOneWidget);
      for (final label in [name, left, right]) {
        expect(
          find.descendant(of: sheet, matching: find.text(label)),
          findsOneWidget,
        );
      }
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();
      expect(sheet, findsNothing);
    }
  });

  testWidgets('the text follows where the user stands', (tester) async {
    for (final (value, heading, typical) in [
      (
        -1.6,
        'Du stehst klar bei „Bürgerrechte“',
        'Dir sind persönliche Freiheiten wichtig.',
      ),
      (
        -0.8,
        'Du stehst eher bei „Bürgerrechte“',
        'Dir sind persönliche Freiheiten wichtig.',
      ),
      (
        0.3,
        'Du stehst in der Mitte',
        'Freiheit und Sicherheit sind dir beide wichtig.',
      ),
      (-0.3, 'Du stehst in der Mitte', 'Wo die Grenze liegt'),
      (0.9, 'Du stehst eher bei „Sicherheit“', 'Dir ist Sicherheit wichtig.'),
      (2.0, 'Du stehst klar bei „Sicherheit“', 'Dir ist Sicherheit wichtig.'),
    ]) {
      await pump(tester, [0, 0, value, 0]);
      await explain(tester, 2);

      expect(find.text(heading), findsOneWidget, reason: '$value');
      expect(find.textContaining(typical), findsOneWidget, reason: '$value');
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();
    }
  });

  testWidgets('left, middle and right read differently on every axis',
      (tester) async {
    for (var axis = 0; axis < 4; axis++) {
      final texts = <String>{};
      for (final value in [-1.5, 0.0, 1.5]) {
        await pump(tester, [for (var i = 0; i < 4; i++) i == axis ? value : 0]);
        await explain(tester, axis);
        final body = find.descendant(
          of: find.byKey(ValueKey('werte-erklaerung-$axis')),
          matching: find.byType(Text),
        );
        texts.add(tester.widget<Text>(body.last).data!);
        await tester.tapAt(const Offset(10, 10));
        await tester.pumpAndSettle();
      }
      expect(texts, hasLength(3), reason: 'axis $axis');
    }
  });

  testWidgets('the symbols are 48dp targets, even on the small card',
      (tester) async {
    await pump(tester, const [0, 0, 0, 0]);

    for (var axis = 0; axis < 4; axis++) {
      final size = tester.getSize(find.byKey(ValueKey('werte-achse-$axis')));
      expect(size.width, greaterThanOrEqualTo(48));
      expect(size.height, greaterThanOrEqualTo(48));
    }
    final handle = tester.ensureSemantics();
    expect(
      find.bySemanticsLabel(RegExp(r'^Wirtschaft: ausgeglichen')),
      findsOneWidget,
    );
    handle.dispose();
  });
}
