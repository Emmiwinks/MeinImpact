/// The stance the user picks for a letter, on a five-step scale. The app
/// never picks or pre-fills one beyond [open]; it is political preference
/// data and only travels with the draft request.
enum LetterStance {
  stronglyAgainst('strongly_against', 'sehr dagegen'),
  against('against', 'dagegen'),
  open('open', 'offen'),
  inFavor('for', 'dafür'),
  stronglyInFavor('strongly_for', 'sehr dafür');

  const LetterStance(this.wire, this.label);

  /// The value of `stance` in the draft request.
  final String wire;

  /// The German chip label.
  final String label;
}
