import 'dart:io';

import 'package:dio/dio.dart';
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:poker_trainer_ai/core/api_client.dart';
import 'package:poker_trainer_ai/core/api_environment.dart';
import 'package:poker_trainer_ai/core/app_database.dart';
import 'package:poker_trainer_ai/core/cloud_sync.dart';
import 'package:poker_trainer_ai/core/local_training.dart';
import 'package:poker_trainer_ai/core/models.dart';
import 'package:poker_trainer_ai/core/providers.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  group('API environment', () {
    test('debug has an Android emulator default', () {
      final environment = ApiEnvironment.resolve(
        configured: '',
        release: false,
        android: true,
      );
      expect(environment.baseUrl, 'http://10.0.2.2:8765');
    });

    test('release requires non-loopback HTTPS', () {
      for (final value in [
        '',
        'http://api.example.test',
        'https://localhost',
        'https://10.0.2.2',
      ]) {
        expect(
          () => ApiEnvironment.resolve(configured: value, release: true),
          throwsA(isA<ApiConfigurationException>()),
        );
      }
      expect(
        ApiEnvironment.resolve(
          configured: 'https://api.example.test/',
          release: true,
        ).baseUrl,
        'https://api.example.test',
      );
    });

    test('server body is never exposed by the public error boundary', () {
      final options = RequestOptions(path: '/v1/reviews');
      final failure = ApiClient.classifyApiFailure(
        DioException(
          requestOptions: options,
          type: DioExceptionType.badResponse,
          response: Response<Map<String, dynamic>>(
            requestOptions: options,
            statusCode: 500,
            data: {'detail': 'secret-sentinel-model-path'},
          ),
        ),
      );
      expect(failure.kind, ApiFailureKind.service);
      expect(failure.publicMessage, isNot(contains('secret-sentinel')));
      expect(failure.toString(), isNot(contains('model-path')));
    });

    test('installation ID is persisted before reuse', () async {
      SharedPreferences.setMockInitialValues({});
      final preferences = await SharedPreferences.getInstance();
      final first = await ensureStableInstallationId(preferences);
      final second = await ensureStableInstallationId(preferences);
      expect(second, first);
      expect(first, startsWith('mobile-'));
      expect(preferences.getString('installation_id'), first);
    });
  });

  group('local training facts', () {
    test('hash is canonical, timestamp independent, and action sensitive', () {
      final first = _hand();
      first['completed_at'] = '2026-01-01T00:00:00Z';
      final reordered = <String, dynamic>{
        'actions': first['actions'],
        'pot_bb': first['pot_bb'],
        'result': first['result'],
        'hero_cards': first['hero_cards'],
        'board': first['board'],
        'button': first['button'],
        'hand_number': first['hand_number'],
        'completed_at': '2030-12-31T00:00:00Z',
      };
      expect(stableHandHash(first), stableHandHash(reordered));

      final changed = Map<String, dynamic>.from(first);
      changed['actions'] = [
        ...(first['actions'] as List<dynamic>),
        {'street': 'flop', 'seat': 0, 'action': 'bet', 'amount_bb': 4.0},
      ];
      expect(stableHandHash(changed), isNot(stableHandHash(first)));
      expect(stableHandHash(first), matches(RegExp(r'^[0-9a-f]{64}$')));
    });

    test(
      'profile reports supported signals without inventing the other seven',
      () {
        final profile = buildLocalTrainingProfile([_hand()]);
        expect(profile['source'], localProfileVersion);
        expect(profile['sample_size'], 1);
        expect((profile['supported_leak_ids'] as List<dynamic>).length, 5);
        final leaks = {
          for (final item in profile['leak_scores'] as List<dynamic>)
            (item as Map<String, dynamic>)['leak_id']: item,
        };
        expect((leaks['excessive_limp'] as Map)['opportunity_count'], 1);
        expect((leaks['excessive_limp'] as Map)['error_count'], 1);
        expect(
          (leaks['excessive_flop_cbet'] as Map)['supported_locally'],
          false,
        );
        expect((leaks['excessive_flop_cbet'] as Map)['opportunity_count'], 0);
        expect((leaks['excessive_flop_cbet'] as Map)['error_count'], 0);
      },
    );

    test('an online empty dashboard keeps a valid locally cached plan', () {
      final plan = TrainingPlan.fromJson(_plan());
      final dashboard = DashboardData.fromJson({
        'profile': {
          'sample_size': 0,
          'baseline_target': 30,
          'leak_scores': <Object>[],
        },
        'plan': null,
        'entitlement': <String, dynamic>{},
      }).withPlanFallback(plan);
      expect(dashboard.plan?.id, 'local-plan');
    });
  });

  group('review queue', () {
    late AppDatabase database;
    late _FakeCloudApi api;
    late List<CloudStatus> statuses;
    late CloudSyncService service;

    setUp(() async {
      database = AppDatabase(NativeDatabase.memory());
      api = _FakeCloudApi();
      statuses = [];
      service = CloudSyncService(
        api: api,
        database: database,
        onStatus: statuses.add,
        onChanged: () {},
      );
      await database.saveHand(hash: 'hand-a', payload: _hand());
    });

    tearDown(() => database.close());

    test(
      'failure queues once, records retry state, then caches atomically',
      () async {
        api.failures = 1;
        final first = await service.submitReview(
          handHash: 'hand-a',
          payload: _reviewRequest('hand-a'),
        );
        expect(first.queued, isTrue);
        expect(api.reviewCalls, 1);

        final second = await service.submitReview(
          handHash: 'hand-a',
          payload: _reviewRequest('hand-a'),
        );
        expect(second.queued, isTrue);
        expect(api.reviewCalls, 1, reason: 'a queued hand must not call twice');
        expect(await database.pendingReviewCount(), 1);
        final queued = await database.pendingReviewForHash('hand-a');
        expect(queued?.attempts, 1);
        expect(queued?.lastErrorCode, 'offline');
        expect(queued?.nextRetryAt, isNotNull);

        expect(await service.retryPending(force: true), 1);
        expect(api.reviewCalls, 2);
        expect(await database.pendingReviewCount(), 0);
        expect(
          (await database.cachedReview('hand-a'))?['verdict'],
          'Reviewed A',
        );

        final cached = await service.submitReview(
          handHash: 'hand-a',
          payload: _reviewRequest('hand-a'),
        );
        expect(cached.queued, isFalse);
        expect(api.reviewCalls, 2, reason: 'cached review must not call again');
      },
    );

    test(
      'database restart preserves hand, queue metadata, plan, and review',
      () async {
        final directory = await Directory.systemTemp.createTemp(
          'poker-mobile-',
        );
        final file = File('${directory.path}/mobile.sqlite');
        await database.close();
        database = AppDatabase(NativeDatabase(file));
        await database.saveHand(hash: 'hand-a', payload: _hand());
        await database.queueReview(
          hash: 'hand-a',
          payload: _reviewRequest('hand-a'),
        );
        var job = await database.pendingReviewForHash('hand-a');
        await database.markReviewFailed(job: job!, errorCode: 'timeout');
        await database.cachePlan(_plan());
        await database.close();

        database = AppDatabase(NativeDatabase(file));
        expect(await database.completedHandCount(), 1);
        job = await database.pendingReviewForHash('hand-a');
        expect(job?.attempts, 1);
        expect(job?.lastErrorCode, 'timeout');
        expect((await database.latestPlan())?['plan_id'], 'local-plan');
        await database.completePendingReview(
          job: job!,
          review: {'verdict': 'Persisted review'},
        );
        expect(await database.pendingReviewCount(), 0);
        expect(
          (await database.localVaultSummary()).latestReview?['verdict'],
          'Persisted review',
        );
        await database.close();
        await directory.delete(recursive: true);
        database = AppDatabase(NativeDatabase.memory());
      },
    );

    test('failure text remains a fixed safe boundary', () async {
      api.failures = 1;
      final result = await service.submitReview(
        handHash: 'hand-a',
        payload: _reviewRequest('hand-a'),
      );
      expect(result.failure?.publicMessage, isNot(contains('secret-sentinel')));
      expect(statuses.last.message, isNot(contains('secret-sentinel')));
    });
  });
}

Map<String, dynamic> _hand() => {
  'hand_number': 7,
  'button': 0,
  'board': ['2s', '7h', 'Jd'],
  'hero_cards': ['As', 'Kd'],
  'result': 'Bot 1 wins 4 BB',
  'pot_bb': 4.0,
  'actions': [
    {'street': 'preflop', 'seat': 1, 'action': 'post-sb', 'amount_bb': .5},
    {'street': 'preflop', 'seat': 2, 'action': 'post-bb', 'amount_bb': 1.0},
    {'street': 'preflop', 'seat': 0, 'action': 'call', 'amount_bb': 1.0},
  ],
};

Map<String, dynamic> _reviewRequest(String hash) => {
  'hand_hash': hash,
  'hand': _hand(),
  'engine_facts': {'street_reached': 'flop'},
  'deep': true,
};

Map<String, dynamic> _plan() => {
  'plan_id': 'local-plan',
  'expires_at': DateTime.now()
      .toUtc()
      .add(const Duration(days: 1))
      .toIso8601String(),
  'drills': <Object>[],
};

class _FakeCloudApi implements CloudApi {
  int failures = 0;
  int reviewCalls = 0;

  @override
  String get baseUrl => 'https://mobile.test';

  @override
  Future<Map<String, dynamic>> createPlan(Map<String, dynamic> profile) async =>
      _plan();

  @override
  Future<Map<String, dynamic>> dashboard() async => <String, dynamic>{};

  @override
  Future<void> health() async {}

  @override
  Future<Map<String, dynamic>> review(Map<String, dynamic> payload) async {
    reviewCalls += 1;
    if (failures > 0) {
      failures -= 1;
      throw const ApiFailure(
        kind: ApiFailureKind.offline,
        publicMessage: 'Cloud is offline. Local training remains available.',
        retryable: true,
      );
    }
    return {'verdict': 'Reviewed A'};
  }
}
