import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../../../app/theme/mi_theme.dart';
import '../../../../core/speech/speech_input.dart';

/// The microphone under the notes field: dictates German into
/// [controller], after what is already there. Asks for the microphone on
/// the first tap only. Hidden where recognition is not available, and on
/// the web and iOS, which have no setup for it yet.
class LetterDictation extends StatefulWidget {
  LetterDictation({
    required this.controller,
    this.enabled = true,
    this.maxLength = 1000,
    SpeechInput? speech,
    bool? supported,
    super.key,
  })  : speech = speech ?? PluginSpeechInput(),
        supported = supported ??
            (!kIsWeb && defaultTargetPlatform == TargetPlatform.android);

  final TextEditingController controller;
  final bool enabled;
  // The field's limit: dictation never goes past it.
  final int maxLength;
  final SpeechInput speech;
  final bool supported;

  @override
  State<LetterDictation> createState() => _LetterDictationState();
}

class _LetterDictationState extends State<LetterDictation> {
  var _listening = false;
  var _unavailable = false;
  // The text before this dictation; heard words go after it.
  var _before = '';

  @override
  void didUpdateWidget(LetterDictation old) {
    super.didUpdateWidget(old);
    if (!widget.enabled && _listening) _stop();
  }

  @override
  void dispose() {
    if (_listening) widget.speech.stop();
    super.dispose();
  }

  Future<void> _toggle() async {
    if (_listening) return _stop();
    final availability = await widget.speech.prepare();
    if (!mounted) return;
    switch (availability) {
      case SpeechAvailability.denied:
        _hint(
          'Zum Diktieren braucht die App dein Mikrofon. Du kannst es in den '
          'Einstellungen deines Handys erlauben.',
        );
      case SpeechAvailability.unavailable:
        setState(() => _unavailable = true);
        _hint('Diktieren geht auf diesem Handy leider nicht.');
      case SpeechAvailability.ready:
        _before = widget.controller.text;
        setState(() => _listening = true);
        await widget.speech.listen(onWords: _onWords, onStopped: _onStopped);
    }
  }

  Future<void> _stop() async {
    await widget.speech.stop();
    _onStopped();
  }

  void _onWords(String words) {
    if (!mounted) return;
    final heard = words.trim();
    final glue = _before.isEmpty || RegExp(r'\s$').hasMatch(_before) ? '' : ' ';
    var text = heard.isEmpty ? _before : '$_before$glue$heard';
    if (text.length > widget.maxLength) {
      text = text.substring(0, widget.maxLength);
    }
    widget.controller.value = TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
  }

  void _onStopped() {
    if (mounted && _listening) setState(() => _listening = false);
  }

  void _hint(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.supported || _unavailable) return const SizedBox.shrink();
    final colors = context.mi;
    final text = Theme.of(context).textTheme;
    return Row(
      children: [
        Expanded(
          child: _listening
              ? Semantics(
                  liveRegion: true,
                  child: Text(
                    'Ich höre zu …',
                    style: text.labelLarge?.copyWith(color: colors.onTable),
                  ),
                )
              : const SizedBox.shrink(),
        ),
        _listening
            ? IconButton.filled(
                onPressed: _stop,
                tooltip: 'Diktieren beenden',
                style: IconButton.styleFrom(
                  backgroundColor: colors.onTable,
                  foregroundColor: colors.table,
                ),
                icon: const Icon(Icons.stop_rounded),
              )
            : IconButton.outlined(
                onPressed: widget.enabled ? _toggle : null,
                tooltip: 'Diktieren',
                style: IconButton.styleFrom(
                  foregroundColor: colors.onTable,
                  side: BorderSide(color: colors.onTableMuted),
                ),
                icon: const Icon(Icons.mic_none_rounded),
              ),
      ],
    );
  }
}
