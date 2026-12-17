/// What a person actually does with an opportunity. Mirrors the backend's
/// `ActionKind`; unknown wire values map to [other] so a new backend kind
/// never breaks an older app.
enum OpportunityKind {
  // Labels say "ansehen": the button opens the source first, the person
  // decides there whether to sign or take part.
  petition('petition', 'Petition', 'Petition ansehen'),
  consultation('consultation', 'Konsultation', 'Konsultation ansehen'),
  publicDisplay('public_display', 'Planauslegung', 'Plan ansehen'),
  survey('survey', 'Umfrage', 'Umfrage ansehen'),
  event('event', 'Veranstaltung', 'Veranstaltung ansehen'),
  // An upcoming council vote; closesOn is the meeting day.
  decision('decision', 'Abstimmung im Rat', 'Brief schreiben'),
  notice('notice', 'Bekanntmachung', 'Ansehen'),
  other('other', 'Beteiligung', 'Ansehen');

  const OpportunityKind(this.wire, this.label, this.callToAction);

  final String wire;
  final String label;
  final String callToAction;

  /// Whether the in-app browser offers "Fertig". Decisions are done through
  /// the letter pop-up instead.
  bool get completesInBrowser => this != decision;

  static OpportunityKind fromWire(String? value) => values.firstWhere(
        (kind) => kind.wire == value,
        orElse: () => OpportunityKind.other,
      );
}

/// Which level of the state an opportunity addresses, read from its
/// [Opportunity.gebiet]: the hand mixes them (see mixHand).
enum Ebene {
  bund,
  land,
  kommune;

  /// "" is Bund and EU, a two-digit AGS prefix a Land, anything longer a
  /// Kreis or city; so a new city needs no change here.
  static Ebene of(String gebiet) => gebiet.isEmpty
      ? bund
      : gebiet.length <= 2
          ? land
          : kommune;
}

/// A budget area (backend taxonomy GELD_BEREICHE, the pots of the
/// Stadthaushalt step) and whether it gets more (+1) or less (-1) money if
/// supporters get their way.
class GeldEffekt {
  const GeldEffekt({required this.bereich, required this.richtung});

  factory GeldEffekt.fromJson(Map<String, Object?> json) {
    return GeldEffekt(
      bereich: json['bereich'] as String,
      richtung: (json['richtung'] as num).toInt(),
    );
  }

  final String bereich;
  final int richtung;
}

/// The area an opportunity concerns: [km] around a centre.
class Umkreis {
  const Umkreis({required this.lat, required this.lon, required this.km});

  factory Umkreis.fromJson(Map<String, Object?> json) {
    return Umkreis(
      lat: (json['lat'] as num).toDouble(),
      lon: (json['lon'] as num).toDouble(),
      km: (json['km'] as num).toDouble(),
    );
  }

  final double lat;
  final double lon;
  final double km;
}

/// The card an opportunity shares with others on the same matter (two plans
/// for one site, two petitions against one law): the shared texts, and this
/// option's label and the sentence saying how it differs from the others.
class OpportunityBundle {
  const OpportunityBundle({
    required this.id,
    required this.header,
    required this.title,
    required this.summary,
    required this.label,
    required this.difference,
  });

  factory OpportunityBundle.fromJson(Map<String, Object?> json) {
    return OpportunityBundle(
      id: json['id'] as String,
      header: json['header'] as String,
      title: json['title'] as String,
      summary: json['summary'] as String,
      label: json['label'] as String,
      difference: json['difference'] as String,
    );
  }

  final String id;
  // What is bundled, e.g. "2 Petitionen · ähnliches Anliegen".
  final String header;
  final String title;
  final String summary;
  final String label;
  final String difference;
}

/// One open way to participate, read from the registry that publishes it
/// (openPetition, Beteiligungsportal Sachsen, EU "Ihre Meinung zählt",
/// WeAct). Registry facts (kind, dates, support, source) are exact; title,
/// summary, tags, werte axes, arguments and snippets come from server-side
/// enrichment. The pool response carries everything the feed card and the
/// detail view need.
class Opportunity {
  const Opportunity({
    required this.id,
    required this.sourceOrg,
    required this.sourceUrl,
    required this.kind,
    required this.isAnnounced,
    required this.region,
    required this.title,
    required this.summary,
    required this.affectedTags,
    required this.werteRelevanz,
    required this.proArgumente,
    required this.contraArgumente,
    required this.personalImpactSnippets,
    required this.firstSeenAt,
    this.districts = const [],
    this.lebenslagen = const [],
    this.geld = const [],
    this.gebiet = '',
    this.reichweite,
    this.umkreis,
    this.bundle,
    this.locality,
    this.organizer,
    this.opensOn,
    this.closesOn,
    this.supportCount,
    this.supportGoal,
    this.everydayRelevance,
    this.accessibility,
    this.needsLogin = false,
  });

  factory Opportunity.fromJson(Map<String, Object?> json) {
    final werteRaw = json['werte_relevanz'] as Map<String, Object?>? ?? {};
    final snippetsRaw =
        json['personal_impact_snippets'] as Map<String, Object?>? ?? {};

    return Opportunity(
      id: json['id'] as String,
      sourceOrg: json['source_org'] as String,
      sourceUrl: json['source_url'] as String,
      kind: OpportunityKind.fromWire(json['kind'] as String?),
      isAnnounced: json['status'] == 'announced',
      region: json['region'] as String,
      locality: json['locality'] as String?,
      organizer: json['organizer'] as String?,
      title: json['title'] as String,
      summary: json['summary'] as String,
      affectedTags: _strings(json['affected_tags']),
      werteRelevanz: werteRaw.map((k, v) => MapEntry(k, (v as num).toDouble())),
      proArgumente: _strings(json['pro_argumente']),
      contraArgumente: _strings(json['contra_argumente']),
      personalImpactSnippets:
          snippetsRaw.map((k, v) => MapEntry(k, v as String)),
      opensOn: _date(json['opens_on']),
      closesOn: _date(json['closes_on']),
      supportCount: json['support_count'] as int?,
      supportGoal: json['support_goal'] as int?,
      everydayRelevance: json['everyday_relevance'] as int?,
      accessibility: json['accessibility'] as int?,
      needsLogin: json['needs_login'] as bool? ?? false,
      districts: _strings(json['districts']),
      lebenslagen: _strings(json['lebenslagen']),
      geld: [
        for (final item in json['geld'] as List<Object?>? ?? const [])
          GeldEffekt.fromJson(item! as Map<String, Object?>),
      ],
      gebiet: json['gebiet'] as String? ?? '',
      reichweite: json['reichweite'] as String?,
      umkreis: json['umkreis'] is Map<String, Object?>
          ? Umkreis.fromJson(json['umkreis'] as Map<String, Object?>)
          : null,
      bundle: json['bundle'] is Map<String, Object?>
          ? OpportunityBundle.fromJson(json['bundle'] as Map<String, Object?>)
          : null,
      firstSeenAt: DateTime.parse(json['first_seen_at'] as String),
    );
  }

  final String id;
  // Display name of the publishing registry; always shown.
  final String sourceOrg;
  final String sourceUrl;
  final OpportunityKind kind;
  // Listed, but participation opens later (see [opensOn]).
  final bool isAnnounced;
  // "eu" | "bund" | "sachsen" | "dresden"
  final String region;
  // The registry's own place label, e.g. "Leipzig" or "Landeshauptstadt
  // Dresden".
  final String? locality;
  // City districts concerned (Dresden today), from the official district
  // list; empty means the whole city or region.
  final List<String> districts;
  // Whom it concerns as a place: the area key (AGS) prefix of everyone
  // concerned ("" for Bund and EU) and, for a city's matters, the area
  // around a centre, city-wide ("stadt") or one neighbourhood's
  // ("nachbarschaft"). Unlike [region], which says who decides.
  final String gebiet;
  Ebene get ebene => Ebene.of(gebiet);
  final String? reichweite;
  final Umkreis? umkreis;
  // Set when this is one of several options on one card.
  final OpportunityBundle? bundle;
  final String? organizer;
  final String title;
  final String summary;
  final List<String> affectedTags;
  // Lebenslagen catalog ids this concerns (see Lebenslage), matched against
  // the ones the user picked.
  final List<String> lebenslagen;
  // Questionnaire key (werteQuestionKeys) -> -1 / +1: supporters agree with
  // its left / right statement. Only statements that directly predict
  // support, mostly on Bund and EU cards.
  final Map<String, double> werteRelevanz;
  // Budget areas this moves money in; mostly on a city's cards.
  final List<GeldEffekt> geld;
  final List<String> proArgumente;
  final List<String> contraArgumente;
  // "field:value" -> sentence, keyed to match
  // UserProfile.snippetKeys (situation_keys.dart).
  final Map<String, String> personalImpactSnippets;
  final DateTime? opensOn;
  final DateTime? closesOn;
  // Informational only, never used for ranking.
  final int? supportCount;
  final int? supportGoal;
  // 1-5 each, from server-side enrichment: how directly this touches
  // everyday life, and how quickly a layperson grasps it.
  final int? everydayRelevance;
  final int? accessibility;
  // Taking part needs an account at the source first (the EU's "Have your
  // say" asks for an EU Login): said on the card, and it costs appeal.
  final bool needsLogin;
  final DateTime firstSeenAt;

  /// What an account to create first costs a card's [appeal]: about two
  /// steps on one of the 1-5 scores.
  static const loginAppealCost = 0.25;

  /// 0.0-1.0: how easy and close to everyday life this card is. Unscored
  /// opportunities count as average (0.5).
  double get appeal {
    final everyday = everydayRelevance ?? 3;
    final easy = accessibility ?? 3;
    final base = (everyday + easy - 2) / 8;
    return needsLogin ? (base - loginAppealCost).clamp(0.0, 1.0) : base;
  }

  /// Whole days until participation closes (0 = today), or null when there
  /// is no end date or it has passed.
  int? daysLeft(DateTime now) {
    final closes = closesOn;
    if (closes == null) return null;
    final today = DateTime(now.year, now.month, now.day);
    final days = closes.difference(today).inDays;
    return days >= 0 ? days : null;
  }

  static List<String> _strings(Object? value) =>
      (value as List<Object?>?)?.cast<String>() ?? const [];

  static DateTime? _date(Object? value) =>
      value is String ? DateTime.parse(value) : null;
}
