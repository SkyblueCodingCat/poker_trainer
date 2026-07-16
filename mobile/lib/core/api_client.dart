import 'dart:io';

import 'package:dio/dio.dart';

enum ApiFailureKind {
  offline,
  timeout,
  quota,
  access,
  conflict,
  invalid,
  service,
}

class ApiFailure implements Exception {
  const ApiFailure({
    required this.kind,
    required this.publicMessage,
    required this.retryable,
    this.statusCode,
  });

  final ApiFailureKind kind;
  final String publicMessage;
  final bool retryable;
  final int? statusCode;

  String get code => switch (kind) {
    ApiFailureKind.offline => 'offline',
    ApiFailureKind.timeout => 'timeout',
    ApiFailureKind.quota => 'quota',
    ApiFailureKind.access => 'access',
    ApiFailureKind.conflict => 'conflict',
    ApiFailureKind.invalid => 'invalid',
    ApiFailureKind.service => 'service',
  };

  @override
  String toString() => publicMessage;
}

abstract class CloudApi {
  String get baseUrl;

  Future<void> health();
  Future<Map<String, dynamic>> dashboard();
  Future<Map<String, dynamic>> createPlan(Map<String, dynamic> profile);
  Future<Map<String, dynamic>> review(Map<String, dynamic> payload);
}

class ApiClient implements CloudApi {
  ApiClient({required String installationId, required String baseUrl})
    : _dio = Dio(
        BaseOptions(
          baseUrl: baseUrl,
          connectTimeout: const Duration(seconds: 5),
          receiveTimeout: const Duration(seconds: 25),
          sendTimeout: const Duration(seconds: 10),
          headers: {
            'X-Installation-Id': installationId,
            'Content-Type': 'application/json',
          },
        ),
      );

  final Dio _dio;

  @override
  String get baseUrl => _dio.options.baseUrl;

  @override
  Future<void> health() => _guard(() async {
    await _dio.get<void>('/health');
  });

  @override
  Future<Map<String, dynamic>> dashboard() => _guard(() async {
    final response = await _dio.get<Map<String, dynamic>>('/v1/dashboard');
    return response.data ?? const <String, dynamic>{};
  });

  @override
  Future<Map<String, dynamic>> createPlan(Map<String, dynamic> profile) =>
      _guard(() async {
        final response = await _dio.post<Map<String, dynamic>>(
          '/v1/director/plans',
          data: {'player_profile': profile, 'advanced': false, 'locale': 'en'},
        );
        return response.data ?? const <String, dynamic>{};
      });

  @override
  Future<Map<String, dynamic>> review(Map<String, dynamic> payload) =>
      _guard(() async {
        final response = await _dio.post<Map<String, dynamic>>(
          '/v1/reviews',
          data: {...payload, 'locale': payload['locale'] ?? 'en'},
        );
        return response.data ?? const <String, dynamic>{};
      });

  Future<Map<String, dynamic>> verifyPurchase({
    required String platform,
    required String productId,
    required String receipt,
  }) => _guard(() async {
    final response = await _dio.post<Map<String, dynamic>>(
      '/v1/entitlements/verify',
      data: {'platform': platform, 'product_id': productId, 'receipt': receipt},
    );
    return response.data ?? const <String, dynamic>{};
  });

  Future<void> event(String name, Map<String, Object?> properties) async {
    const forbidden = {'hole_cards', 'board', 'hand', 'history', 'actions'};
    if (properties.keys.any(forbidden.contains)) {
      throw ArgumentError('Analytics cannot contain cards or hand histories');
    }
    await _guard(() async {
      await _dio.post<void>(
        '/v1/events/batch',
        data: {
          'events': [
            {
              'name': name,
              'properties': properties,
              'occurred_at': DateTime.now().toUtc().toIso8601String(),
            },
          ],
        },
      );
    });
  }

  Future<T> _guard<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on ApiFailure {
      rethrow;
    } on DioException catch (error) {
      throw classifyApiFailure(error);
    } catch (_) {
      throw const ApiFailure(
        kind: ApiFailureKind.service,
        publicMessage:
            'Cloud training is temporarily unavailable. Try again shortly.',
        retryable: true,
      );
    }
  }

  static ApiFailure classifyApiFailure(DioException error) {
    final status = error.response?.statusCode;
    if (error.type == DioExceptionType.connectionTimeout ||
        error.type == DioExceptionType.receiveTimeout ||
        error.type == DioExceptionType.sendTimeout) {
      return const ApiFailure(
        kind: ApiFailureKind.timeout,
        publicMessage:
            'The cloud request timed out. Local training is still available.',
        retryable: true,
      );
    }
    if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.unknown) {
      return const ApiFailure(
        kind: ApiFailureKind.offline,
        publicMessage:
            'Cloud is offline. Local training and saved hands remain available.',
        retryable: true,
      );
    }
    if (status == 429) {
      return const ApiFailure(
        kind: ApiFailureKind.quota,
        publicMessage:
            'Your current cloud AI allowance has been used. Local training remains available.',
        retryable: false,
        statusCode: 429,
      );
    }
    if (status == 401 || status == 403) {
      return ApiFailure(
        kind: ApiFailureKind.access,
        publicMessage: 'This build is not authorized for the training cloud.',
        retryable: false,
        statusCode: status,
      );
    }
    if (status == 409) {
      return const ApiFailure(
        kind: ApiFailureKind.conflict,
        publicMessage:
            'Another cloud update is in progress. Retry in a moment.',
        retryable: true,
        statusCode: 409,
      );
    }
    if (status == 400 || status == 404 || status == 422) {
      return ApiFailure(
        kind: ApiFailureKind.invalid,
        publicMessage:
            'This saved training item can no longer be processed by the cloud.',
        retryable: false,
        statusCode: status,
      );
    }
    return ApiFailure(
      kind: ApiFailureKind.service,
      publicMessage:
          'Cloud training is temporarily unavailable. Try again shortly.',
      retryable: true,
      statusCode: status,
    );
  }

  static String storePlatform() => Platform.isIOS ? 'ios' : 'android';
}
