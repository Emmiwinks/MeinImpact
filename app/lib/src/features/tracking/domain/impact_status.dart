/// Where a tracked action stands, as the server serves it with the news
/// feed: running or ended, a petition's signatures, a council's vote.
class ImpactStatus {
  const ImpactStatus({
    required this.ended,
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
      supportCount: json['support_count'] as int?,
      supportGoal: json['support_goal'] as int?,
      council: council is Map<String, Object?>
          ? CouncilVote.fromJson(council)
          : null,
    );
  }

  final bool ended;
  final int? supportCount;
  final int? supportGoal;
  // Council decisions only.
  final CouncilVote? council;

  bool get quorumReached {
    final count = supportCount;
    final goal = supportGoal;
    return count != null && goal != null && goal > 0 && count >= goal;
  }
}

/// The deciding body's vote on a council decision.
class CouncilVote {
  const CouncilVote({required this.met, this.result, this.decisionUrl});

  factory CouncilVote.fromJson(Map<String, Object?> json) {
    return CouncilVote(
      met: json['met'] as bool? ?? false,
      result: json['result'] as String?,
      decisionUrl: json['decision_url'] as String?,
    );
  }

  // Its latest meeting on the paper took place.
  final bool met;
  // That meeting's result as the council's system says it.
  final String? result;
  // The signed decision (PDF).
  final String? decisionUrl;

  /// The one chip Mein Impact shows for the vote.
  String get label {
    if (!met) return 'Abstimmung steht an';
    return resultLabel(result) ?? 'Ergebnis folgt';
  }
}

/// A council result in plain words; unknown ones as the council says them.
String? resultLabel(String? result) {
  if (result == null || result.isEmpty) return null;
  final lower = result.toLowerCase();
  if (lower == 'zustimmung') return 'Angenommen';
  if (lower.startsWith('zustimmung mit')) return 'Angenommen mit Änderungen';
  if (lower == 'ablehnung') return 'Abgelehnt';
  if (lower.startsWith('vertagung')) return 'Vertagt';
  if (lower == 'ersetzung') return 'Durch neuen Antrag ersetzt';
  return result;
}
