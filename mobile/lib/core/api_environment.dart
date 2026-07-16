import 'dart:io';

import 'package:flutter/foundation.dart';

class ApiConfigurationException implements Exception {
  const ApiConfigurationException(this.publicMessage);

  final String publicMessage;

  @override
  String toString() => publicMessage;
}

class ApiEnvironment {
  const ApiEnvironment({required this.baseUrl, required this.release});

  final String baseUrl;
  final bool release;

  static ApiEnvironment fromBuild() {
    const configured = String.fromEnvironment('API_BASE_URL');
    return resolve(
      configured: configured,
      release: kReleaseMode,
      android: Platform.isAndroid,
    );
  }

  @visibleForTesting
  static ApiEnvironment resolve({
    required String configured,
    required bool release,
    bool android = false,
  }) {
    final candidate = configured.trim().isEmpty
        ? (release
              ? ''
              : android
              ? 'http://10.0.2.2:8765'
              : 'http://127.0.0.1:8765')
        : configured.trim();
    final uri = Uri.tryParse(candidate);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw const ApiConfigurationException(
        'Cloud API is not configured. Rebuild this internal APK with a valid API_BASE_URL.',
      );
    }
    if (release && uri.scheme != 'https') {
      throw const ApiConfigurationException(
        'Internal release builds require an HTTPS cloud API endpoint.',
      );
    }
    if (release && _isLoopback(uri.host)) {
      throw const ApiConfigurationException(
        'Internal release builds cannot use a loopback cloud API endpoint.',
      );
    }
    return ApiEnvironment(
      baseUrl: candidate.replaceFirst(RegExp(r'/+$'), ''),
      release: release,
    );
  }

  static bool _isLoopback(String host) =>
      host == 'localhost' ||
      host == '127.0.0.1' ||
      host == '::1' ||
      host == '10.0.2.2';
}
