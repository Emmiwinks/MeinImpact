import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meinimpact/src/features/feed/domain/opportunity_repository.dart';
import 'package:meinimpact/src/features/notifications/notifications.dart';

// Never called: only whether notifications exist on a platform is tested.
class _Repository implements OpportunityRepository {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  bool availableOn(TargetPlatform platform) {
    debugDefaultTargetPlatformOverride = platform;
    try {
      return Notifications.forPlatform(_Repository()).available;
    } finally {
      debugDefaultTargetPlatformOverride = null;
    }
  }

  test('notifications exist on Android and iOS', () {
    expect(availableOn(TargetPlatform.android), isTrue);
    expect(availableOn(TargetPlatform.iOS), isTrue);
  });

  test('and nowhere else', () {
    expect(availableOn(TargetPlatform.windows), isFalse);
    expect(availableOn(TargetPlatform.linux), isFalse);
    expect(availableOn(TargetPlatform.macOS), isFalse);
  });

  test('off until main turns them on', () {
    expect(Notifications.off().available, isFalse);
  });
}
