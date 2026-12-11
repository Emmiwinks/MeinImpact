import 'hand_mix.dart';
import 'ignored_cards.dart';
import 'opportunity_relevance_ranker.dart';

/// Orders [cards] (ranked best first, done and thrown-away ones already
/// out) for one deal: the first [handSize] are the hand.
///
/// Cards in [ignored] sit out, so the hand moves on to the next ranks.
/// When fewer than [handSize] other cards are left, the ones ignored
/// longest ago come back to fill the hand, so it is never empty while
/// there is any card. The hand is mixed by level ([mixHand]); the other
/// open cards follow in that order, and the ignored ones close the list,
/// best ranked first, so "Alle ansehen" still lists every card.
List<RankedOpportunity> dealHand(
  List<RankedOpportunity> cards, {
  required IgnoredCards ignored,
  required int handSize,
  bool anyLocal = false,
}) {
  final fresh = [
    for (final c in cards)
      if (!ignored.isIgnored(c)) c,
  ];
  final back = <RankedOpportunity>{};
  if (fresh.length < handSize) {
    final oldestFirst = [
      for (final c in cards)
        if (ignored.isIgnored(c)) c,
    ]..sort((a, b) => ignored.markedAt(a)!.compareTo(ignored.markedAt(b)!));
    back.addAll(oldestFirst.take(handSize - fresh.length));
  }
  final candidates = [
    for (final c in cards)
      if (!ignored.isIgnored(c) || back.contains(c)) c,
  ];
  final mixed = mixHand(candidates, handSize: handSize, anyLocal: anyLocal);
  return [
    ...mixed,
    for (final c in cards)
      if (ignored.isIgnored(c) && !back.contains(c)) c,
  ];
}
