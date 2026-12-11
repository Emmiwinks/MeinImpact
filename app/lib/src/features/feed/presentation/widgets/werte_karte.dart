import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../../../app/theme/mi_theme.dart';

/// The values picture as a card with two faces: [front] shows the picture,
/// [back] where the user stands ([WerteSkalen]). Turning [turned] over
/// rotates it about its upright axis over [duration]; with reduced motion
/// it shows the other face at once. Taps are the caller's: the profile
/// turns it on tap, the questionnaire's reveal turns it by itself.
class WerteKarte extends StatefulWidget {
  const WerteKarte({
    required this.front,
    required this.back,
    required this.turned,
    this.duration = const Duration(milliseconds: 500),
    super.key,
  });

  final Widget front;
  final Widget back;
  final bool turned;
  final Duration duration;

  @override
  State<WerteKarte> createState() => _WerteKarteState();
}

class _WerteKarteState extends State<WerteKarte>
    with SingleTickerProviderStateMixin {
  late final _turn = AnimationController(
    vsync: this,
    duration: widget.duration,
    value: widget.turned ? 1 : 0,
  );

  @override
  void didUpdateWidget(WerteKarte old) {
    super.didUpdateWidget(old);
    _turn.duration = widget.duration;
    if (widget.turned == old.turned) return;
    if (MiMotion.reduced(context)) {
      _turn.value = widget.turned ? 1 : 0;
    } else if (widget.turned) {
      _turn.forward();
    } else {
      _turn.reverse();
    }
  }

  @override
  void dispose() {
    _turn.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _turn,
      builder: (context, _) {
        final angle = MiMotion.ease.transform(_turn.value) * math.pi;
        final back = angle > math.pi / 2;
        return Transform(
          alignment: Alignment.center,
          transform: Matrix4.identity()
            ..setEntry(3, 2, 0.0012)
            ..rotateY(angle),
          child: Transform(
            alignment: Alignment.center,
            transform: Matrix4.identity()..rotateY(back ? math.pi : 0),
            child: back ? widget.back : widget.front,
          ),
        );
      },
    );
  }
}

/// One value axis with its two poles, worded like the answers in the
/// questionnaire: -2 is the left answer, +2 the right one. The explanation
/// texts are fixed: what each pole stands for, and what is typical for
/// someone on the left, in the middle and on the right.
class _Axis {
  const _Axis(
    this.name,
    this.left,
    this.right, {
    required this.leftMeaning,
    required this.rightMeaning,
    required this.typical,
  });

  final String name;
  final String left;
  final String right;
  final String leftMeaning;
  final String rightMeaning;
  // Left, middle, right.
  final (String, String, String) typical;

  String reading(double value) {
    final v = value.clamp(-2.0, 2.0);
    if (v.abs() < 0.5) return 'ausgeglichen';
    final pole = v < 0 ? left : right;
    return v.abs() < 1.25 ? 'eher $pole' : 'klar $pole';
  }

  /// Where [value] stands, as the explanation's heading.
  String standing(double value) {
    final v = value.clamp(-2.0, 2.0);
    if (v.abs() < 0.5) return 'Du stehst in der Mitte';
    final pole = v < 0 ? left : right;
    // The pole quoted as a name: "bei Freier Markt" would need a declined
    // form per pole.
    return 'Du stehst ${v.abs() < 1.25 ? 'eher' : 'klar'} bei „$pole“';
  }

  /// What is typical for someone at [value], by the same ranges as
  /// [reading].
  String typicalFor(double value) {
    final v = value.clamp(-2.0, 2.0);
    if (v.abs() < 0.5) return typical.$2;
    return v < 0 ? typical.$1 : typical.$3;
  }
}

// Worded after the questionnaire's statements (value_profile_screen.dart),
// which the backend's WERTE_AUSSAGEN repeat. Freiheit: -2 is "der Staat
// greift möglichst wenig ein", +2 "mehr Regeln und Kontrolle".
const _axes = [
  _Axis(
    'Wirtschaft',
    'Umverteilung',
    'Freier Markt',
    leftMeaning: 'Der Staat soll große Unterschiede bei Vermögen und '
        'Einkommen ausgleichen und wichtige Bereiche selbst lenken.',
    rightMeaning: 'Leistung soll sich lohnen. Wettbewerb und private Firmen '
        'sollen möglichst viel regeln, der Staat wenig.',
    typical: (
      'Dir ist wichtig, dass Wohlstand gleichmäßiger verteilt wird. Du '
          'siehst den Staat in der Pflicht, Märkte zu regeln und für '
          'Ausgleich zu sorgen.',
      'Ausgleich durch den Staat und freier Wettbewerb haben für dich '
          'beide ihren Platz. Es kommt dir auf die einzelne Frage an.',
      'Dir ist wichtig, dass sich Leistung lohnt. Du traust Wettbewerb und '
          'privaten Firmen viel zu und willst, dass der Staat sich eher '
          'heraushält.',
    ),
  ),
  _Axis(
    'Diplomatie',
    'National',
    'International',
    leftMeaning: 'Deutschland soll zuerst seine eigenen Interessen vertreten '
        'und wenige Verpflichtungen gegenüber anderen Ländern eingehen.',
    rightMeaning: 'Deutschland soll große Probleme gemeinsam mit anderen '
        'lösen und dafür Verantwortung in der Welt übernehmen.',
    typical: (
      'Dir ist wichtig, dass Deutschland selbst entscheidet. Bevor sich das '
          'Land nach außen bindet, schaust du genau hin, was es davon hat.',
      'Eigene Interessen und Zusammenarbeit mit anderen Ländern zählen für '
          'dich ähnlich viel. Du wägst je nach Lage ab.',
      'Dir ist Zusammenarbeit wichtig. Du findest, Deutschland sollte sich '
          'mit anderen Ländern abstimmen und Verantwortung in der Welt '
          'tragen, auch wenn das etwas kostet.',
    ),
  ),
  _Axis(
    'Freiheit',
    'Bürgerrechte',
    'Sicherheit',
    leftMeaning: 'Der Staat soll möglichst wenig ins Leben der Menschen '
        'eingreifen. Im Zweifel gehen Freiheitsrechte vor.',
    rightMeaning: 'Der Staat soll mit klaren Regeln und Kontrolle für Schutz '
        'und Zusammenhalt sorgen. Im Zweifel geht Sicherheit vor.',
    typical: (
      'Dir sind persönliche Freiheiten wichtig. Neue Kontrollen und '
          'Eingriffe des Staats siehst du eher skeptisch.',
      'Freiheit und Sicherheit sind dir beide wichtig. Wo die Grenze liegt, '
          'entscheidest du je nach Fall.',
      'Dir ist Sicherheit wichtig. Klare Regeln und Kontrolle findest du '
          'sinnvoll, damit das Zusammenleben gut funktioniert.',
    ),
  ),
  _Axis(
    'Wandel',
    'Bewahren',
    'Verändern',
    leftMeaning: 'Was sich in der Gesellschaft bewährt hat, soll erhalten '
        'bleiben.',
    rightMeaning: 'Die Gesellschaft soll sich mutig weiterentwickeln, auch '
        'wenn das unbequem ist.',
    typical: (
      'Dir ist Beständigkeit wichtig. Du möchtest Bewährtes erhalten und '
          'Neues erst prüfen, bevor es Altes ersetzt.',
      'Bewährtes erhalten und Neues wagen haben für dich beide ihren Platz. '
          'Es kommt darauf an, worum es geht.',
      'Du bist offen für Veränderung. Für eine bessere Zukunft nimmst du '
          'auch Unbequemes in Kauf.',
    ),
  ),
];

// The scales are drawn for this width (glyph slot excluded) and shrunk
// below it, as on the profile's smaller card.
const _kScaleWidth = 182.0;

// Each axis symbol is a button: a slot this wide, one row this tall.
const _kTarget = 48.0;

/// The back of the picture card: each axis as a compact scale, marked with
/// its shape from the picture instead of its name. [values] holds one value
/// per axis, -2.0 to +2.0. Each shape is a button that explains its axis in
/// a sheet; the rest of the card is left to the caller's tap (turning it).
class WerteSkalen extends StatelessWidget {
  const WerteSkalen({required this.values, super.key});

  final List<double> values;

  @override
  Widget build(BuildContext context) {
    final colors = context.mi;
    final poles = Theme.of(context).textTheme.labelMedium?.copyWith(
          fontSize: 11.5,
          color: colors.onCardMuted,
        );
    return LayoutBuilder(
      builder: (context, constraints) {
        // At least as wide as the targets need; the scale part shrinks
        // with the width, the targets stay 48dp.
        final width = math.max(constraints.maxWidth, _kTarget + 120);
        final scale = math.min(1.0, (width - _kTarget) / _kScaleWidth);
        final column = SizedBox(
          width: width,
          child: _column(
            colors,
            poles,
            scale,
            // The scales are drawn this wide, then shrunk by scale.
            (width - _kTarget) / scale,
          ),
        );
        // Only a card too short for four 48dp rows shrinks them.
        return constraints.maxHeight < _kTarget * _axes.length ||
                width > constraints.maxWidth
            ? FittedBox(fit: BoxFit.scaleDown, child: column)
            : column;
      },
    );
  }

  Widget _column(
    MiColors colors,
    TextStyle? poles,
    double scale,
    double scaleWidth,
  ) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (var i = 0; i < _axes.length; i++)
          SizedBox(
            height: _kTarget,
            child: Row(
              children: [
                _AxisButton(
                  key: ValueKey('werte-achse-$i'),
                  axis: i,
                  value: values[i],
                  glyph: 22 * scale,
                ),
                Expanded(
                  child: ExcludeSemantics(
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerLeft,
                      child: SizedBox(
                        width: scaleWidth,
                        child: _scale(colors, poles, i),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _scale(MiColors colors, TextStyle? poles, int i) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          height: 16,
          child: CustomPaint(
            painter: _ScalePainter(
              value: values[i].clamp(-2.0, 2.0) / 2,
              color: colors.topics[i],
              ink: colors.onCard,
              muted: colors.onCardMuted,
            ),
          ),
        ),
        const SizedBox(height: 3),
        Row(
          children: [
            Expanded(
              child: Text(
                _axes[i].left,
                style: poles,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            Text(_axes[i].right, style: poles, maxLines: 1),
          ],
        ),
      ],
    );
  }
}

/// An axis's shape on the card as a button: a 48dp slot with the shape on
/// a faint disc that darkens while pressed. A tap opens the explanation.
class _AxisButton extends StatefulWidget {
  const _AxisButton({
    required this.axis,
    required this.value,
    required this.glyph,
    super.key,
  });

  final int axis;
  final double value;
  // The shape's size; the slot stays 48dp.
  final double glyph;

  @override
  State<_AxisButton> createState() => _AxisButtonState();
}

class _AxisButtonState extends State<_AxisButton> {
  bool _down = false;

  void _press(bool down) {
    if (_down != down) setState(() => _down = down);
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.mi;
    final axis = _axes[widget.axis];
    return Semantics(
      button: true,
      label: '${axis.name}: ${axis.reading(widget.value)}, '
          'zwischen ${axis.left} und ${axis.right}',
      hint: 'Erklärung öffnen',
      excludeSemantics: true,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapDown: (_) => _press(true),
        onTapCancel: () => _press(false),
        onTapUp: (_) => _press(false),
        onTap: () => _showAxisSheet(context, widget.axis, widget.value),
        child: SizedBox(
          width: _kTarget,
          height: _kTarget,
          child: Center(
            child: AnimatedContainer(
              duration:
                  MiMotion.reduced(context) ? Duration.zero : MiMotion.quick,
              width: widget.glyph + 14,
              height: widget.glyph + 14,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: colors.onCard.withValues(alpha: _down ? 0.14 : 0.06),
              ),
              alignment: Alignment.center,
              child: CustomPaint(
                size: Size.square(widget.glyph),
                painter: _GlyphPainter(widget.axis, colors.topics[widget.axis]),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The explanation of [axis] in a short sheet on the card table. Routes do
/// not inherit the tab's theme, so it is handed on, or the table's own when
/// the caller sits outside it.
Future<void> _showAxisSheet(BuildContext context, int axis, double value) {
  final current = Theme.of(context);
  final theme = current.extension<MiColors>() != null
      ? current
      : miTheme(MediaQuery.platformBrightnessOf(context));
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    backgroundColor: theme.extension<MiColors>()!.table,
    builder: (sheetContext) => Theme(
      data: theme,
      child: SingleChildScrollView(
        // The sheet runs under the phone's navigation bar; the end of the
        // content has to clear it.
        padding: EdgeInsets.fromLTRB(
          MiSpace.lg,
          0,
          MiSpace.lg,
          MiSpace.xl + MediaQuery.paddingOf(sheetContext).bottom,
        ),
        child: _AxisExplanation(axis: axis, value: value),
      ),
    ),
  );
}

/// The axis by name and shape, its two poles side by side as on the
/// scale, then where the user stands and what is typical there.
class _AxisExplanation extends StatelessWidget {
  const _AxisExplanation({required this.axis, required this.value});

  final int axis;
  final double value;

  @override
  Widget build(BuildContext context) {
    final colors = context.mi;
    final text = Theme.of(context).textTheme;
    final a = _axes[axis];
    final color = colors.topics[axis];
    Widget pole(String name, String meaning) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              name,
              style: text.titleMedium?.copyWith(fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: MiSpace.xs),
            Text(
              meaning,
              style: text.bodyMedium?.copyWith(color: colors.onTableMuted),
            ),
          ],
        );
    return Column(
      key: ValueKey('werte-erklaerung-$axis'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            CustomPaint(
              size: const Size.square(26),
              painter: _GlyphPainter(axis, color),
            ),
            const SizedBox(width: MiSpace.md),
            Expanded(child: Text(a.name, style: text.titleLarge)),
          ],
        ),
        const SizedBox(height: MiSpace.lg),
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Expanded(child: pole(a.left, a.leftMeaning)),
              VerticalDivider(
                width: MiSpace.lg,
                thickness: 1,
                color: colors.keyline,
              ),
              Expanded(child: pole(a.right, a.rightMeaning)),
            ],
          ),
        ),
        const SizedBox(height: MiSpace.lg),
        ExcludeSemantics(
          child: SizedBox(
            height: 16,
            child: CustomPaint(
              painter: _ScalePainter(
                value: value.clamp(-2.0, 2.0) / 2,
                color: color,
                ink: colors.onTable,
                muted: colors.onTableMuted,
              ),
            ),
          ),
        ),
        const SizedBox(height: MiSpace.lg),
        Text(
          a.standing(value),
          style: text.titleMedium?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: MiSpace.xs),
        Text(a.typicalFor(value), style: text.bodyLarge),
      ],
    );
  }
}

/// The axis's shape in the picture: circle, half disc, bar, triangle.
class _GlyphPainter extends CustomPainter {
  _GlyphPainter(this.axis, this.color);

  final int axis;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 22);
    final paint = Paint()..color = color;
    switch (axis) {
      case 0:
        canvas.drawCircle(const Offset(11, 11), 9, paint);
      case 1:
        canvas.drawPath(
          Path()
            ..moveTo(2, 15)
            ..arcToPoint(const Offset(20, 15), radius: const Radius.circular(9))
            ..close(),
          paint,
        );
      case 2:
        canvas.drawRRect(
          RRect.fromLTRBR(1, 7.5, 21, 14.5, const Radius.circular(3.5)),
          paint,
        );
      default:
        canvas.drawPath(
          Path()
            ..moveTo(11, 2)
            ..lineTo(20.5, 19)
            ..lineTo(1.5, 19)
            ..close(),
          paint,
        );
    }
  }

  @override
  bool shouldRepaint(_GlyphPainter old) =>
      old.axis != axis || old.color != color;
}

/// A thin track with a centre tick; a bar in the axis colour runs from the
/// centre to a dot where the user stands. [value] is -1..1.
class _ScalePainter extends CustomPainter {
  _ScalePainter({
    required this.value,
    required this.color,
    required this.ink,
    required this.muted,
  });

  final double value;
  final Color color;
  final Color ink;
  final Color muted;

  @override
  void paint(Canvas canvas, Size size) {
    final mid = size.width / 2;
    final y = size.height / 2;
    canvas.drawRRect(
      RRect.fromLTRBR(0, y - 2, size.width, y + 2, const Radius.circular(2)),
      Paint()..color = ink.withValues(alpha: 0.12),
    );
    // The dot stays inside the track at the ends.
    final x = mid + value * (mid - 8);
    canvas
      ..drawRRect(
        RRect.fromLTRBR(
          math.min(mid, x),
          y - 3,
          math.max(mid, x),
          y + 3,
          const Radius.circular(3),
        ),
        Paint()..color = color,
      )
      ..drawLine(
        Offset(mid, y - 6),
        Offset(mid, y + 6),
        Paint()
          ..color = muted.withValues(alpha: 0.6)
          ..strokeWidth = 2,
      )
      ..drawCircle(Offset(x, y), 6.5, Paint()..color = color)
      ..drawCircle(
        Offset(x, y),
        6.5,
        Paint()
          ..color = ink
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3,
      );
  }

  @override
  bool shouldRepaint(_ScalePainter old) =>
      old.value != value ||
      old.color != color ||
      old.ink != ink ||
      old.muted != muted;
}
