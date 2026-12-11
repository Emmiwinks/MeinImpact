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
/// questionnaire: -2 is the left answer, +2 the right one.
class _Axis {
  const _Axis(this.name, this.left, this.right);

  final String name;
  final String left;
  final String right;

  String reading(double value) {
    final v = value.clamp(-2.0, 2.0);
    if (v.abs() < 0.5) return 'ausgeglichen';
    final pole = v < 0 ? left : right;
    return v.abs() < 1.25 ? 'eher $pole' : 'klar $pole';
  }
}

const _axes = [
  _Axis('Wirtschaft', 'Umverteilung', 'Freier Markt'),
  _Axis('Diplomatie', 'National', 'International'),
  _Axis('Freiheit', 'Bürgerrechte', 'Sicherheit'),
  _Axis('Wandel', 'Bewahren', 'Verändern'),
];

/// The back of the picture card: each axis as a compact scale, marked with
/// its shape from the picture instead of its name. [values] holds one value
/// per axis, -2.0 to +2.0.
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
    // Laid out at least as wide as on the full-size card (inside its 250px
    // and padding), then shrunk to fit: a smaller card or large text scales
    // the scales down rather than cutting the poles off.
    return LayoutBuilder(
      builder: (context, constraints) => FittedBox(
        fit: BoxFit.scaleDown,
        child: SizedBox(
          width: math.max(constraints.maxWidth, 214),
          child: _column(colors, poles),
        ),
      ),
    );
  }

  Widget _column(MiColors colors, TextStyle? poles) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      spacing: 13,
      children: [
        for (var i = 0; i < _axes.length; i++)
          Semantics(
            label: '${_axes[i].name}: ${_axes[i].reading(values[i])}, '
                'zwischen ${_axes[i].left} und ${_axes[i].right}',
            excludeSemantics: true,
            child: Row(
              children: [
                CustomPaint(
                  size: const Size.square(22),
                  painter: _GlyphPainter(i, colors.topics[i]),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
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
                  ),
                ),
              ],
            ),
          ),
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
