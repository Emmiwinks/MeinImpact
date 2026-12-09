/// Where a tracked action stands, as the server serves it with the news
/// feed: running or ended, a petition's signatures, a council decision's
/// meetings.
class ImpactStatus {
  const ImpactStatus({
    required this.ended,
    this.closesOn,
    this.endedOn,
    this.supportCount,
    this.supportGoal,
    this.council,
  });

  /// Null for a feed entry without status (a server before #31).
  static ImpactStatus? fromJson(Map<String, Object?> json) {
    if (!json.containsKey('ended')) return null;
    final council = json['council'];
    return ImpactStatus(
      ended: json['ended'] as bool? ?? false,
      closesOn: _date(json['closes_on']),
      endedOn: _date(json['ended_on']),
      supportCount: json['support_count'] as int?,
      supportGoal: json['support_goal'] as int?,
      council: council is Map<String, Object?>
          ? CouncilStatus.fromJson(council)
          : null,
    );
  }

  final bool ended;
  // The deadline, or for a council decision its next or deciding meeting.
  final DateTime? closesOn;
  // The day it ended, when known.
  final DateTime? endedOn;
  final int? supportCount;
  final int? supportGoal;
  // Council decisions only, once the server read them.
  final CouncilStatus? council;
}

/// The meetings on a council decision. Once decided, only the deciding
/// vote; before that, every meeting so far and the planned ones.
class CouncilStatus {
  const CouncilStatus({this.steps = const [], this.decisionUrl});

  factory CouncilStatus.fromJson(Map<String, Object?> json) {
    return CouncilStatus(
      steps: [
        for (final step in json['steps'] as List<Object?>? ?? const [])
          if (step is Map<String, Object?>) CouncilStep.fromJson(step),
      ],
      decisionUrl: json['decision_url'] as String?,
    );
  }

  // Oldest first.
  final List<CouncilStep> steps;
  // The signed decision (PDF).
  final String? decisionUrl;
}

class CouncilStep {
  const CouncilStep({
    required this.meetingOn,
    required this.body,
    required this.deciding,
    this.result,
  });

  factory CouncilStep.fromJson(Map<String, Object?> json) {
    return CouncilStep(
      meetingOn: _date(json['meeting_on'])!,
      body: json['body'] as String? ?? '',
      deciding: json['deciding'] as bool? ?? false,
      result: json['result'] as String?,
    );
  }

  final DateTime meetingOn;
  final String body;
  // The body decides; otherwise it only advises.
  final bool deciding;
  // As the council's system says it ("Zustimmung", "Vertagung" ...).
  final String? result;

  bool get postponed => result?.toLowerCase().startsWith('vertagung') ?? false;

  /// The result in plain words; unknown ones as the council says them.
  String? get resultLabel {
    final raw = result;
    if (raw == null || raw.isEmpty) return null;
    final lower = raw.toLowerCase();
    if (lower == 'zustimmung') return 'Angenommen';
    if (lower.startsWith('zustimmung mit')) return 'Angenommen mit Änderungen';
    if (lower == 'ablehnung') return 'Abgelehnt';
    if (postponed) return 'Vertagt';
    if (lower == 'ersetzung') return 'Durch neuen Antrag ersetzt';
    if (lower.startsWith('1. lesung')) return 'Erste Lesung';
    return raw;
  }
}

DateTime? _date(Object? value) =>
    value is String ? DateTime.tryParse(value) : null;
