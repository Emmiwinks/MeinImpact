import 'package:flutter/material.dart';

import '../../../../app/theme/mi_theme.dart';
import '../../domain/letter_stance.dart';

/// "Deine Haltung": five pills from "sehr dagegen" to "sehr dafür". Uses
/// the tinted pill of the feedback sheets, inverted once picked.
class LetterStancePicker extends StatelessWidget {
  const LetterStancePicker({
    required this.value,
    required this.onChanged,
    this.enabled = true,
    super.key,
  });

  final LetterStance value;
  final ValueChanged<LetterStance> onChanged;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Deine Haltung', style: textTheme.titleMedium),
        const SizedBox(height: MiSpace.sm),
        Wrap(
          spacing: MiSpace.sm,
          runSpacing: MiSpace.sm,
          children: [
            for (final stance in LetterStance.values)
              _StancePill(
                label: stance.label,
                selected: stance == value,
                onPressed: enabled ? () => onChanged(stance) : null,
              ),
          ],
        ),
      ],
    );
  }
}

class _StancePill extends StatelessWidget {
  const _StancePill({
    required this.label,
    required this.selected,
    required this.onPressed,
  });

  final String label;
  final bool selected;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final colors = context.mi;
    return Semantics(
      selected: selected,
      inMutuallyExclusiveGroup: true,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          foregroundColor: selected ? colors.table : colors.onTable,
          backgroundColor: selected
              ? colors.onTable
              : colors.onTable.withValues(alpha: 0.07),
          disabledForegroundColor:
              selected ? colors.table : colors.onTableMuted,
          disabledBackgroundColor: selected
              ? colors.onTable.withValues(alpha: 0.6)
              : colors.onTable.withValues(alpha: 0.07),
          side: BorderSide.none,
          minimumSize: const Size(0, 44),
          padding: const EdgeInsets.symmetric(horizontal: MiSpace.base),
          shape: const StadiumBorder(),
          textStyle: const TextStyle(
            fontFamily: MiFonts.text,
            fontSize: 15,
            fontWeight: FontWeight.w700,
          ),
        ),
        child: Text(label),
      ),
    );
  }
}
