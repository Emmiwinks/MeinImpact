import 'package:flutter/material.dart';

import '../../app/theme/mi_theme.dart';
import 'faq_entries.dart';

/// "Fragen und Antworten": every entry of [entries] as a row that opens
/// to its answer. Shown in a sheet from the profile.
class FaqSection extends StatelessWidget {
  const FaqSection({this.entries = kFaqEntries, super.key});

  final List<FaqEntry> entries;

  @override
  Widget build(BuildContext context) {
    final colors = context.mi;
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Fragen und Antworten', style: text.titleLarge),
        const SizedBox(height: MiSpace.sm),
        for (final entry in entries)
          DecoratedBox(
            decoration: BoxDecoration(
              border: Border(top: BorderSide(color: colors.keyline)),
            ),
            child: ExpansionTile(
              tilePadding: EdgeInsets.zero,
              childrenPadding: const EdgeInsets.only(bottom: MiSpace.base),
              expandedAlignment: Alignment.centerLeft,
              shape: const Border(),
              collapsedShape: const Border(),
              iconColor: colors.onTable,
              collapsedIconColor: colors.onTableMuted,
              title: Text(entry.question, style: text.titleMedium),
              children: [
                Text(
                  entry.answer,
                  style: text.bodyLarge?.copyWith(height: 1.45),
                ),
              ],
            ),
          ),
      ],
    );
  }
}
