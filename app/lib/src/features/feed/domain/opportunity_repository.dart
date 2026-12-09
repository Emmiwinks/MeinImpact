import '../../tracking/domain/impact_news.dart';
import 'home_location.dart';
import 'letter_recipients.dart';
import 'letter_stance.dart';
import 'opportunity.dart';

/// The feed's data boundary. "What this means for you" is precomputed
/// server-side (`personalImpactSnippets`), so one pool request is all the
/// feed needs.
abstract interface class OpportunityRepository {
  /// Returns every open opportunity, unordered; with the user's [kreis],
  /// those of their Land, Bund and EU. The caller ranks on-device (see
  /// `OpportunityRelevanceRanker`), since the server never sees either
  /// profile.
  Future<List<Opportunity>> pool({String? kreis});

  /// Where [plz] lies and its members of the Bundestag; null for a PLZ
  /// the server does not know. The only request that carries the PLZ.
  Future<PlzLookup?> locate(String plz);

  /// Streams an AI-drafted letter about a council decision, chunk by chunk.
  /// [notes] is what the user typed for the AI and [stance] the chip they
  /// picked; nothing from the profile is sent.
  Stream<String> streamLetter(
    String opportunityId, {
    String? notes,
    LetterStance stance = LetterStance.open,
  });

  /// Who a letter about a council decision goes to.
  Future<LetterRecipients> letterRecipients(String opportunityId);

  /// Tells the server that someone did [opportunityId], so Mein Impact
  /// follows it. Anonymous: only the id is sent, nothing about the user.
  Future<void> markTracked(String opportunityId);

  /// The news on every tracked opportunity. Always the whole feed, so the
  /// server never learns which actions this user did.
  Future<ImpactNewsFeed> impactNews();
}
