class Telemetry {
  static const _forbidden = {
    'hole_cards',
    'board',
    'hand',
    'history',
    'actions',
  };

  static Future<void> event(String name, Map<String, Object> parameters) async {
    if (parameters.keys.any(_forbidden.contains)) {
      throw ArgumentError('Telemetry cannot include cards or action histories');
    }
    // Intentionally local-only in the internal APK.
  }

  static Future<void> nonFatal(Object error, StackTrace stack) async {}
}
