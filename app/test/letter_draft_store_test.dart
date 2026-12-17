import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/features/feed/data/letter_draft_store.dart';
import 'package:meinimpact/src/features/feed/domain/letter_stance.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  LetterDraft draft(DateTime savedAt) => LetterDraft(
        notes: 'Ich fahre dort täglich.',
        stance: LetterStance.inFavor,
        letter: 'Sehr geehrte Damen und Herren,',
        selected: const {'cdu-fraktion@dresden.de'},
        savedAt: savedAt,
      );

  test('keeps a draft per card until it is cleared', () async {
    const store = LetterDraftStore();
    await store.save('a', draft(DateTime.now()));
    await store.save('b', draft(DateTime.now()));

    final loaded = await store.load('a');
    expect(loaded!.notes, 'Ich fahre dort täglich.');
    expect(loaded.stance, LetterStance.inFavor);
    expect(loaded.letter, 'Sehr geehrte Damen und Herren,');
    expect(loaded.selected, {'cdu-fraktion@dresden.de'});

    await store.clear('a');
    expect(await store.load('a'), isNull);
    expect(await store.load('b'), isNotNull);
  });

  test('drops drafts older than a month', () async {
    final now = DateTime(2026, 12, 17);
    final store = LetterDraftStore(now: () => now);
    await store.save('old', draft(now.subtract(const Duration(days: 31))));
    await store.save('new', draft(now.subtract(const Duration(days: 2))));

    expect(await store.load('old'), isNull);
    expect(await store.load('new'), isNotNull);
  });
}
