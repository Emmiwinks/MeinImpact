import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../app/theme/mi_theme.dart';
import '../../../core/feedback/beta_feedback.dart';
import '../../../core/usage/usage.dart';
import '../../feedback/feedback_sheets.dart';
import '../../notifications/notifications.dart';
import '../../tracking/domain/action_log.dart';
import '../../tracking/domain/progress.dart';
import '../../tracking/streak_flame.dart';
import '../data/bundled_cards.dart';
import '../data/hand_deal.dart';
import '../data/hand_hints.dart';
import '../data/hand_mix.dart';
import '../data/ignored_cards.dart';
import '../data/opportunity_relevance_ranker.dart';
import '../domain/interest_config.dart';
import '../domain/interest_weights.dart';
import '../domain/opportunity.dart';
import '../domain/opportunity_repository.dart';
import '../domain/user_profile.dart';
import 'action_browser_screen.dart';
import 'hand/hand_view.dart';
import 'letter_screen.dart';
import 'widgets/get_the_app_sheet.dart';

/// Opens an opportunity's source and resolves to true when the user marked
/// it done there.
typedef ActionOpener = Future<bool> Function(
  BuildContext context,
  Opportunity opportunity,
);

/// Opens the letter for a council decision and resolves to true when the
/// user marked it done.
typedef LetterOpener = Future<bool> Function(
  BuildContext context,
  Opportunity opportunity, {
  required OpportunityRepository repository,
  required VoidCallback onViewPaper,
});

/// The "Für dich" tab — the current run's opportunities (see
/// OpportunityRepository.pool, "one run, one feed"), ranked on-device by
/// personal relevance and dealt as a hand of cards (HandView). Fetches the
/// pool once per tab instance; ranking is a pure, cheap client-side
/// transform, re-applied to that pool when [profileRevision] changes (a
/// profile edit), not on learned interest signals, so the hand does not
/// shuffle under the user's finger. Actions the user marked done leave the
/// hand.
///
/// Each app start (a new tab instance), each profile edit and "Neu mischen"
/// deal a new hand, ranked with the profile as it is then (learned
/// interests included): cards the user swiped past without doing anything with
/// them are marked ignored ([IgnoredCards]) and sit out, so the next ranks
/// move up. Opening, starting, throwing away or picking a card from "Alle
/// ansehen" counts as doing something and clears its mark. Coming back
/// from the background keeps the hand as it is.
class AktionenTab extends StatefulWidget {
  const AktionenTab({
    required this.opportunityRepository,
    required this.profile,
    this.profileRevision = 0,
    this.doneIds = const {},
    this.streak,
    this.onInterestSignal,
    this.onActionDone,
    this.interestConfig = const InterestConfig(),
    this.openAction = ActionBrowserScreen.open,
    this.openLetter = LetterScreen.open,
    this.dismissedIds = const {},
    this.onDismissed,
    this.isWeb = kIsWeb,
    this.ignoredStore,
    this.clock = DateTime.now,
    super.key,
  });

  final OpportunityRepository opportunityRepository;
  final UserProfile profile;
  // Bumped by each profile edit; the hand re-ranks the loaded pool.
  final int profileRevision;
  // Opportunity ids in the action log; hidden from the feed.
  final Set<String> doneIds;
  // The flame top right; none without it.
  final Streak? streak;
  // Reports what the user did with topics (a card's tags, or the one topic
  // of a card vote), for learning interests.
  final void Function(List<String> tags, InterestSignal signal)?
      onInterestSignal;
  final void Function(Opportunity opportunity, ActionVia via)? onActionDone;
  final InterestConfig interestConfig;
  // The in-app browser on Android/iOS; replaceable in tests.
  final ActionOpener openAction;
  // The letter for council decisions; replaceable in tests.
  final LetterOpener openLetter;
  // Opportunity ids thrown away from the hand: never dealt again.
  final Set<String> dismissedIds;
  // Ids just thrown away, to keep.
  final ValueChanged<Set<String>>? onDismissed;
  // The web teaser build; replaceable in tests.
  final bool isWeb;
  // Where the ignored-card marks are kept, on the device only; for this
  // tab instance only without one (tests, demos).
  final IgnoredCardsStore? ignoredStore;
  final DateTime Function() clock;

  @override
  State<AktionenTab> createState() => _AktionenTabState();
}

class _AktionenTabState extends State<AktionenTab> with WidgetsBindingObserver {
  late final IgnoredCardsStore _ignoredStore =
      widget.ignoredStore ?? InMemoryIgnoredCardsStore();
  late Future<List<RankedOpportunity>> _future;
  // The hand's ranking once there is one. A new deal replaces it in place,
  // so the hand never drops back to the loading deck for a frame.
  List<RankedOpportunity>? _ranked;
  // The fetched pool, kept so a profile edit re-ranks without a refetch.
  List<Opportunity>? _pool;
  bool _loadFailed = false;
  // The marks as they are now, loaded once per tab, and as they were when
  // this hand was dealt: the hand only changes with the next deal.
  IgnoredCards? _ignored;
  var _dealtWith = const IgnoredCards();
  // Counts deals; a new one starts the hand afresh.
  var _deal = 0;
  // Opportunity ids the user did something with in this hand.
  final _engaged = <String>{};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _future = _load();
  }

  @override
  void didUpdateWidget(AktionenTab old) {
    super.didUpdateWidget(old);
    final pool = _pool;
    if (widget.profileRevision != old.profileRevision && pool != null) {
      _newDeal(pool);
      _ranked = _rank(pool);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  // Back from the background (often with the network back too), a failed
  // hand tries again by itself.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && _loadFailed) _reload();
  }

  void _reload() {
    setState(() {
      _ranked = null;
      // The FutureBuilder only listens from the next frame on; a failure
      // before then is still shown, not reported as unhandled.
      _future = _load()..ignore();
    });
  }

  Future<List<RankedOpportunity>> _load() async {
    _loadFailed = false;
    try {
      final pool = await widget.opportunityRepository.pool(
        kreis: widget.profile.home?.kreis,
      );
      _pool = pool;
      _ignored ??= await _ignoredStore.load();
      _newDeal(pool);
      return _ranked = _rank(pool);
    } catch (_) {
      _loadFailed = true;
      rethrow;
    }
  }

  // Drops the marks that no longer count (profile changed, expired, card
  // gone) and freezes them for the next hand.
  void _newDeal(List<Opportunity> pool) {
    final current = (_ignored ?? const IgnoredCards()).current(
      profileKey: handProfileKey(widget.profile),
      now: widget.clock(),
      poolIds: {for (final o in pool) o.id},
    );
    _ignored = current;
    _dealtWith = current;
    _engaged.clear();
    _deal++;
    unawaited(_ignoredStore.save(current));
  }

  // A new deal, so it also picks up what was learned since the last one.
  void _reshuffle() {
    final pool = _pool;
    if (pool == null) return;
    setState(() {
      _newDeal(pool);
      _ranked = _rank(pool);
    });
  }

  // Swiped past without doing anything with it.
  void _passed(RankedOpportunity ranked) {
    final ignored = _ignored;
    if (ignored == null || cardIds(ranked).any(_engaged.contains)) return;
    _ignored = ignored.mark(ranked, widget.clock());
    unawaited(_ignoredStore.save(_ignored!));
  }

  void _engage(RankedOpportunity ranked) {
    _engaged.addAll(cardIds(ranked));
    final ignored = _ignored;
    if (ignored == null) return;
    final cleared = ignored.unmark(ranked);
    if (identical(cleared, ignored)) return;
    _ignored = cleared;
    unawaited(_ignoredStore.save(cleared));
  }

  List<RankedOpportunity> _rank(List<Opportunity> pool) =>
      widget.profile.browsing
          ? shuffledPool(pool)
          : OpportunityRelevanceRanker(interestConfig: widget.interestConfig)
              .rank(pool, widget.profile);

  // Opens the action; true once the user marked it done. Logging it waits
  // for [_complete], after the card has landed on the Wirkung pile.
  Future<bool> _takeAction(Opportunity opportunity) async {
    // The web build is a teaser: taking part happens in the app.
    if (widget.isWeb) {
      await GetTheAppSheet.show(context);
      return false;
    }
    Usage.current.count(UsageEvent.actionOpened);
    if (opportunity.kind == OpportunityKind.decision) {
      return widget.openLetter(
        context,
        opportunity,
        repository: widget.opportunityRepository,
        onViewPaper: () => widget.openAction(context, opportunity),
      );
    }
    final done = await widget.openAction(context, opportunity);
    // Left without "Fertig": maybe they took part anyway, so ask tomorrow.
    if (!done) Notifications.current.lookedAt(opportunity, openedSite: true);
    return done;
  }

  void _complete(Opportunity opportunity) {
    widget.onActionDone?.call(
      opportunity,
      opportunity.kind == OpportunityKind.decision
          ? ActionVia.letter
          : ActionVia.inAppBrowser,
    );
    widget.onInterestSignal
        ?.call(opportunity.affectedTags, InterestSignal.acted);
  }

  // A card pulled off the hand: why, if the user says. Resolves to false
  // when they keep it after all.
  Future<bool> _throwAway(RankedOpportunity ranked, int position) async {
    _engage(ranked);
    final verdict = await showCardReasonSheet(context);
    if (verdict?.keep ?? false) return false;
    Usage.current.count(UsageEvent.cardDismissed);
    final opportunity = ranked.opportunity;
    // A bundle goes with all its options.
    widget.onDismissed?.call(
      ranked.isBundle
          ? {for (final o in ranked.options) o.opportunity.id}
          : {opportunity.id},
    );
    final reason = verdict?.reason;
    if (reason == null) return true;
    BetaFeedback.current.card(
      opportunityId: opportunity.id,
      reason: reason,
      note: verdict?.note,
      ranking: ranked.parts.toFeedback(position: position),
    );
    if (reason == CardReason.notInterested) {
      widget.onInterestSignal
          ?.call(opportunity.affectedTags, InterestSignal.notInterested);
    }
    return true;
  }

  @override
  Widget build(BuildContext context) {
    final hand = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Cold wood before the first action says nothing yet: the flame
        // shows once there is something to keep burning.
        _TopLine(streak: widget.doneIds.isEmpty ? null : widget.streak),
        Expanded(child: _buildHand()),
      ],
    );
    // On the card table already when inside the app shell.
    return Theme.of(context).extension<MiColors>() != null
        ? hand
        : Theme(
            data: miTheme(MediaQuery.platformBrightnessOf(context)),
            child: hand,
          );
  }

  Widget _buildHand() {
    return FutureBuilder<List<RankedOpportunity>>(
      future: _future,
      builder: (context, snapshot) {
        final ranked = _ranked;
        if (ranked == null) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const HandLoading();
          }
          if (snapshot.hasError) {
            debugPrint('Pool loading failed: ${snapshot.error}');
            return HandMessage(
              title: 'Deine Karten konnten nicht geladen werden.',
              body: 'Prüf deine Internetverbindung und versuch es noch einmal.',
              actionLabel: 'Nochmal versuchen',
              onAction: _reload,
            );
          }
        }
        final pool = ranked ?? const <RankedOpportunity>[];
        // Mixed after the done ones are out, so the hand on screen is mixed
        final opportunities = dealHand(
          bundleCards(
            [
              for (final r in pool)
                if (!widget.dismissedIds.contains(r.opportunity.id)) r,
            ],
            doneIds: widget.doneIds,
          ),
          ignored: _dealtWith,
          handSize: kHandSize,
          anyLocal: widget.profile.browsing,
        );
        if (opportunities.isEmpty) {
          return pool.isEmpty
              ? const HandMessage(
                  title: 'Gerade gibt es keine offenen Aktionen.',
                  body: 'Neue kommen dazu, sobald Region, Land oder EU sie '
                      'veröffentlichen.',
                )
              : const HandMessage(
                  title: 'Du hast alle Karten gespielt.',
                  body: 'Unter Wirkung siehst du, was aus deinen Aktionen '
                      'wird.',
                );
        }
        // A new deal: the old hand sinks away, the new one rises in.
        return AnimatedSwitcher(
          duration: MiMotion.reduced(context) ? Duration.zero : _dealDuration,
          switchInCurve: const Interval(0.3, 1, curve: MiMotion.ease),
          switchOutCurve: const Interval(0.5, 1, curve: Curves.easeIn),
          transitionBuilder: _dealTransition,
          child: _handView(opportunities),
        );
      },
    );
  }

  static const _dealDuration = Duration(milliseconds: 460);

  static Widget _dealTransition(Widget child, Animation<double> animation) =>
      FadeTransition(
        opacity: animation,
        child: SlideTransition(
          position: Tween(begin: const Offset(0, 0.06), end: Offset.zero)
              .animate(animation),
          child: ScaleTransition(
            scale: Tween(begin: 0.96, end: 1.0).animate(animation),
            child: child,
          ),
        ),
      );

  Widget _handView(List<RankedOpportunity> opportunities) => HandView(
        key: ValueKey(_deal),
        opportunities: opportunities,
        doneIds: widget.doneIds,
        actionLabel: (opportunity) => widget.isWeb
            ? 'In der App mitmachen'
            : opportunity.kind.callToAction,
        onPlay: (ranked) {
          _engage(ranked);
          return _takeAction(ranked.opportunity);
        },
        onPlayed: (ranked) => _complete(ranked.opportunity),
        onOpened: (ranked) {
          _engage(ranked);
          Usage.current.count(UsageEvent.cardTurned);
          HandHints.current.markTurnSeen();
          Notifications.current.lookedAt(ranked.opportunity);
          widget.onInterestSignal?.call(
            ranked.opportunity.affectedTags,
            InterestSignal.opened,
          );
        },
        // The web teaser has no feedback to collect.
        onThrow: widget.isWeb ? null : _throwAway,
        throwHint: widget.dismissedIds.isEmpty,
        turnHint: !HandHints.current.turnSeen,
        onTurnHinted: HandHints.current.markTurnSeen,
        onPassed: _passed,
        onPulled: _engage,
        // The web teaser has one hand only.
        onReshuffle: widget.isWeb ? null : _reshuffle,
      );
}

/// Above the hand: the streak, top right. The row keeps its height without
/// it, so the hand does not move when the flame first appears.
class _TopLine extends StatelessWidget {
  const _TopLine({required this.streak});

  final Streak? streak;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        MiSpace.lg,
        MiSpace.sm,
        MiSpace.base,
        0,
      ),
      child: SizedBox(
        height: 48,
        child: Align(
          alignment: Alignment.centerRight,
          child: streak == null ? null : StreakFlame(streak: streak!),
        ),
      ),
    );
  }
}
