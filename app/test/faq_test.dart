import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/app/theme/mi_theme.dart';
import 'package:meinimpact/src/features/faq/faq_entries.dart';
import 'package:meinimpact/src/features/faq/faq_section.dart';

void main() {
  test('every entry has a question and a short answer', () {
    expect(kFaqEntries, isNotEmpty);
    final questions = <String>{};
    for (final entry in kFaqEntries) {
      expect(entry.question, endsWith('?'));
      expect(questions.add(entry.question), isTrue, reason: entry.question);
      expect(entry.answer.trim(), isNotEmpty);
      // Short answers: a few sentences, not a page.
      expect(entry.answer.length, lessThan(1200), reason: entry.question);
    }
  });

  for (final brightness in Brightness.values) {
    testWidgets('renders every question and expands each answer ($brightness)',
        (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: miTheme(brightness),
          home: const Scaffold(
            body: SingleChildScrollView(child: FaqSection()),
          ),
        ),
      );

      expect(find.text('Fragen und Antworten'), findsOneWidget);
      for (final entry in kFaqEntries) {
        expect(find.text(entry.question), findsOneWidget);
        expect(find.text(entry.answer), findsNothing);
      }

      for (final entry in kFaqEntries) {
        await tester.ensureVisible(find.text(entry.question));
        await tester.tap(find.text(entry.question));
        await tester.pumpAndSettle();
        expect(find.text(entry.answer), findsOneWidget);
      }
      expect(tester.takeException(), isNull);
    });
  }
}
