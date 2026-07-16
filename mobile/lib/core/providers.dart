import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

import 'api_client.dart';
import 'api_environment.dart';
import 'app_database.dart';
import 'cloud_sync.dart';
import 'local_training.dart';
import 'models.dart';

final sharedPreferencesProvider = Provider<SharedPreferences>(
  (ref) => throw UnimplementedError(),
);
final databaseProvider = Provider<AppDatabase>(
  (ref) => throw UnimplementedError(),
);
final apiEnvironmentProvider = Provider<ApiEnvironment>(
  (ref) => throw UnimplementedError(),
);

Future<String> ensureStableInstallationId(SharedPreferences preferences) async {
  final existing = preferences.getString('installation_id');
  if (existing != null && existing.isNotEmpty) return existing;
  final created = 'mobile-${const Uuid().v4()}';
  final saved = await preferences.setString('installation_id', created);
  if (!saved) {
    throw StateError('Unable to persist the local training installation.');
  }
  return created;
}

final installationIdProvider = Provider<String>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  final existing = prefs.getString('installation_id');
  if (existing != null && existing.isNotEmpty) return existing;
  final created = 'mobile-${const Uuid().v4()}';
  // main() persists the ID before the provider tree starts. This fallback only
  // supports isolated widget tests that inject an empty preference store.
  unawaited(prefs.setString('installation_id', created));
  return created;
});

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(
    installationId: ref.watch(installationIdProvider),
    baseUrl: ref.watch(apiEnvironmentProvider).baseUrl,
  );
});

final cloudStatusProvider = NotifierProvider<CloudStatusNotifier, CloudStatus>(
  CloudStatusNotifier.new,
);

class CloudStatusNotifier extends Notifier<CloudStatus> {
  @override
  CloudStatus build() => const CloudStatus.checking();

  void set(CloudStatus value) => state = value;
}

final localTrainingProfileProvider = FutureProvider<Map<String, dynamic>>((
  ref,
) async {
  final hands = await ref.watch(databaseProvider).completedHandPayloads();
  return buildLocalTrainingProfile(hands);
});

final localVaultProvider = FutureProvider<LocalVaultSummary>((ref) {
  return ref.watch(databaseProvider).localVaultSummary();
});

final pendingReviewCountProvider = FutureProvider<int>((ref) {
  return ref.watch(databaseProvider).pendingReviewCount();
});

final cloudSyncServiceProvider = Provider<CloudSyncService>((ref) {
  return CloudSyncService(
    api: ref.watch(apiClientProvider),
    database: ref.watch(databaseProvider),
    onStatus: ref.read(cloudStatusProvider.notifier).set,
    onChanged: () {
      ref.invalidate(pendingReviewCountProvider);
      ref.invalidate(localVaultProvider);
      ref.invalidate(localTrainingProfileProvider);
    },
  );
});

final dashboardProvider = FutureProvider<DashboardData>((ref) async {
  final api = ref.watch(apiClientProvider);
  final database = ref.watch(databaseProvider);
  final preferences = ref.watch(sharedPreferencesProvider);
  final localProfile = await ref.watch(localTrainingProfileProvider.future);
  final cloud = ref.watch(cloudSyncServiceProvider);
  try {
    final json = await api.dashboard();
    if (json['plan'] != null) {
      await database.cachePlan(Map<String, dynamic>.from(json['plan'] as Map));
    }
    final entitlement = Entitlement.fromJson(
      Map<String, dynamic>.from(json['entitlement'] as Map? ?? const {}),
    );
    await _saveEntitlement(preferences, entitlement);
    cloud.markOnline();
    unawaited(cloud.retryPending());
    final cached = await database.latestPlan();
    return DashboardData.fromJson(json)
        .withLocalProfile(localProfile)
        .withPlanFallback(
          cached == null ? null : TrainingPlan.fromJson(cached),
        );
  } on ApiFailure catch (failure) {
    cloud.markFailure(failure);
    final cached = await database.latestPlan();
    return DashboardData.local(
      profile: localProfile,
      plan: cached == null ? null : TrainingPlan.fromJson(cached),
      entitlement: _cachedEntitlement(preferences),
    );
  }
});

Future<void> _saveEntitlement(
  SharedPreferences preferences,
  Entitlement entitlement,
) async {
  await Future.wait([
    preferences.setString('entitlement_tier', entitlement.tier),
    preferences.setInt('entitlement_reviews_left', entitlement.reviewsLeft),
    preferences.setInt('entitlement_plans_left', entitlement.plansLeft),
  ]);
}

Entitlement _cachedEntitlement(SharedPreferences preferences) {
  final reviews = preferences.getInt('entitlement_reviews_left');
  final plans = preferences.getInt('entitlement_plans_left');
  if (reviews == null || plans == null) return Entitlement.unknown;
  return Entitlement(
    tier: preferences.getString('entitlement_tier') ?? 'free',
    reviewsLeft: reviews,
    plansLeft: plans,
  );
}

final activeDrillProvider =
    NotifierProvider<ActiveDrillNotifier, DrillScenario?>(
      ActiveDrillNotifier.new,
    );

class ActiveDrillNotifier extends Notifier<DrillScenario?> {
  @override
  DrillScenario? build() => null;

  void select(DrillScenario? drill) => state = drill;
}
