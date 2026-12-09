import 'package:flutter/foundation.dart';
import 'package:speech_to_text/speech_recognition_error.dart';
import 'package:speech_to_text/speech_recognition_result.dart';
import 'package:speech_to_text/speech_to_text.dart';

/// Whether dictation can run.
enum SpeechAvailability { ready, denied, unavailable }

/// The phone's speech recognition behind a small interface, so the letter
/// screen can be tested without a microphone.
abstract interface class SpeechInput {
  /// Prepares recognition and, on first use, asks for the microphone.
  Future<SpeechAvailability> prepare();

  /// Listens for German speech. [onWords] gets everything heard so far in
  /// this session; [onStopped] follows once, however it ends.
  Future<void> listen({
    required void Function(String words) onWords,
    required VoidCallback onStopped,
  });

  Future<void> stop();
}

/// Android's SpeechRecognizer through `speech_to_text`. It asks for the
/// on-device recognizer; on Android 12+ with an on-device recognizer that
/// one is used, otherwise the phone's default recognition service (often
/// Google's, which may process audio on its servers). The app itself never
/// receives audio, only the recognized text.
class PluginSpeechInput implements SpeechInput {
  PluginSpeechInput({SpeechToText? plugin})
      : _plugin = plugin ?? SpeechToText();

  static const _locale = 'de_DE';

  final SpeechToText _plugin;
  VoidCallback? _onStopped;
  var _ready = false;

  @override
  Future<SpeechAvailability> prepare() async {
    if (_ready) return SpeechAvailability.ready;
    try {
      _ready = await _plugin.initialize(
        onError: _onError,
        onStatus: _onStatus,
      );
    } catch (error) {
      debugPrint('Speech recognition failed to start: $error');
      _ready = false;
    }
    if (_ready) return SpeechAvailability.ready;
    final permitted = await _plugin.hasPermission.catchError((_) => false);
    return permitted
        ? SpeechAvailability.unavailable
        : SpeechAvailability.denied;
  }

  @override
  Future<void> listen({
    required void Function(String words) onWords,
    required VoidCallback onStopped,
  }) async {
    _onStopped = onStopped;
    await _plugin.listen(
      onResult: (SpeechRecognitionResult result) =>
          onWords(result.recognizedWords),
      listenOptions: SpeechListenOptions(
        localeId: _locale,
        onDevice: true,
        // No vibration (product rule).
        enableHapticFeedback: false,
        partialResults: true,
        cancelOnError: true,
        listenMode: ListenMode.dictation,
      ),
    );
  }

  @override
  Future<void> stop() => _plugin.stop();

  void _onStatus(String status) {
    if (status == SpeechToText.doneStatus ||
        status == SpeechToText.notListeningStatus) {
      _finish();
    }
  }

  void _onError(SpeechRecognitionError error) {
    // No words or a timeout is a normal end; anything else is logged.
    debugPrint('Speech recognition error: ${error.errorMsg}');
    _finish();
  }

  void _finish() {
    final onStopped = _onStopped;
    _onStopped = null;
    onStopped?.call();
  }
}
