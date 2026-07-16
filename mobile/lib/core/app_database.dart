import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:drift_flutter/drift_flutter.dart';

part 'app_database.g.dart';

class LocalHands extends Table {
  IntColumn get id => integer().autoIncrement()();
  TextColumn get handHash => text().unique()();
  TextColumn get payload => text()();
  TextColumn get targetLeak => text().nullable()();
  DateTimeColumn get completedAt => dateTime()();
}

class CachedPlans extends Table {
  TextColumn get planId => text()();
  TextColumn get payload => text()();
  DateTimeColumn get expiresAt => dateTime()();
  DateTimeColumn get cachedAt => dateTime()();

  @override
  Set<Column<Object>> get primaryKey => {planId};
}

class PendingReviews extends Table {
  IntColumn get id => integer().autoIncrement()();
  TextColumn get handHash => text().unique()();
  TextColumn get payload => text()();
  IntColumn get attempts => integer().withDefault(const Constant(0))();
  DateTimeColumn get createdAt => dateTime()();
}

@DriftDatabase(tables: [LocalHands, CachedPlans, PendingReviews])
class AppDatabase extends _$AppDatabase {
  AppDatabase([QueryExecutor? executor])
    : _beforeV2SwapForTesting = null,
      super(executor ?? driftDatabase(name: 'poker_trainer'));

  AppDatabase.forTesting(
    super.executor, {
    Future<void> Function()? beforeV2Swap,
  }) : _beforeV2SwapForTesting = beforeV2Swap,
       super();

  final Future<void> Function()? _beforeV2SwapForTesting;

  @override
  int get schemaVersion => 2;

  @override
  MigrationStrategy get migration => MigrationStrategy(
    onCreate: (migrator) => migrator.createAll(),
    onUpgrade: (migrator, from, to) async {
      if (from != 1 || to != 2) {
        throw StateError('Unsupported database migration: v$from to v$to');
      }
      await _migratePendingReviewsV1ToV2();
    },
  );

  Future<void> _migratePendingReviewsV1ToV2() async {
    await transaction(() async {
      await customStatement('''
        CREATE TABLE pending_reviews_v2 (
          id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
          hand_hash TEXT NOT NULL UNIQUE,
          payload TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0,
          created_at INTEGER NOT NULL
        )
      ''');
      await customStatement('''
        INSERT INTO pending_reviews_v2
          (id, hand_hash, payload, attempts, created_at)
        SELECT candidate.id, candidate.hand_hash, candidate.payload,
               candidate.attempts, candidate.created_at
        FROM pending_reviews AS candidate
        WHERE NOT EXISTS (
          SELECT 1
          FROM pending_reviews AS better
          WHERE better.hand_hash = candidate.hand_hash
            AND (
              better.attempts > candidate.attempts
              OR (
                better.attempts = candidate.attempts
                AND better.created_at < candidate.created_at
              )
              OR (
                better.attempts = candidate.attempts
                AND better.created_at = candidate.created_at
                AND better.id < candidate.id
              )
            )
        )
        ORDER BY candidate.id
      ''');
      await _beforeV2SwapForTesting?.call();
      await customStatement('DROP TABLE pending_reviews');
      await customStatement(
        'ALTER TABLE pending_reviews_v2 RENAME TO pending_reviews',
      );
    });
  }

  Future<int> completedHandCount() async =>
      (await select(localHands).get()).length;

  Future<List<Map<String, dynamic>>> completedHandPayloads() async =>
      (await (select(
            localHands,
          )..orderBy([(row) => OrderingTerm.asc(row.completedAt)])).get())
          .map(
            (row) => Map<String, dynamic>.from(
              jsonDecode(row.payload) as Map<dynamic, dynamic>,
            ),
          )
          .toList(growable: false);

  Future<void> saveHand({
    required String hash,
    required Map<String, dynamic> payload,
    String? targetLeak,
  }) {
    return into(localHands).insertOnConflictUpdate(
      LocalHandsCompanion.insert(
        handHash: hash,
        payload: jsonEncode(payload),
        targetLeak: Value(targetLeak),
        completedAt: DateTime.now().toUtc(),
      ),
    );
  }

  Future<void> cachePlan(Map<String, dynamic> plan) {
    return into(cachedPlans).insertOnConflictUpdate(
      CachedPlansCompanion.insert(
        planId: plan['plan_id'] as String,
        payload: jsonEncode(plan),
        expiresAt: DateTime.parse(plan['expires_at'] as String),
        cachedAt: DateTime.now().toUtc(),
      ),
    );
  }

  Future<Map<String, dynamic>?> latestPlan() async {
    final rows =
        await (select(cachedPlans)
              ..orderBy([(row) => OrderingTerm.desc(row.cachedAt)])
              ..limit(1))
            .get();
    if (rows.isEmpty || rows.first.expiresAt.isBefore(DateTime.now().toUtc())) {
      return null;
    }
    return Map<String, dynamic>.from(jsonDecode(rows.first.payload) as Map);
  }

  Future<void> queueReview({
    required String hash,
    required Map<String, dynamic> payload,
  }) async {
    await into(pendingReviews).insert(
      PendingReviewsCompanion.insert(
        handHash: hash,
        payload: jsonEncode({
          'request': payload,
          'last_error_code': null,
          'next_retry_at': null,
        }),
        createdAt: DateTime.now().toUtc(),
      ),
      mode: InsertMode.insertOrIgnore,
    );
  }

  Future<int> pendingReviewCount() async =>
      (await select(pendingReviews).get()).length;

  Future<PendingReviewJob?> pendingReviewForHash(String handHash) async {
    final row =
        await (select(pendingReviews)
              ..where((item) => item.handHash.equals(handHash))
              ..limit(1))
            .getSingleOrNull();
    return row == null ? null : PendingReviewJob.fromRow(row);
  }

  Future<List<PendingReviewJob>> pendingReviewJobs({
    DateTime? now,
    bool force = false,
  }) async {
    final at = (now ?? DateTime.now()).toUtc();
    final rows = await (select(
      pendingReviews,
    )..orderBy([(row) => OrderingTerm.asc(row.createdAt)])).get();
    return rows
        .map(PendingReviewJob.fromRow)
        .where(
          (job) =>
              force || job.nextRetryAt == null || !job.nextRetryAt!.isAfter(at),
        )
        .toList(growable: false);
  }

  Future<void> markReviewFailed({
    required PendingReviewJob job,
    required String errorCode,
    DateTime? now,
  }) async {
    final attempts = job.attempts + 1;
    final delayMinutes = attempts >= 6 ? 60 : 1 << (attempts - 1);
    final next = (now ?? DateTime.now().toUtc()).toUtc().add(
      Duration(minutes: delayMinutes),
    );
    final envelope = {
      'request': job.request,
      'last_error_code': errorCode,
      'next_retry_at': next.toIso8601String(),
    };
    await (update(pendingReviews)..where((row) => row.id.equals(job.id))).write(
      PendingReviewsCompanion(
        attempts: Value(attempts),
        payload: Value(jsonEncode(envelope)),
      ),
    );
  }

  Future<void> completePendingReview({
    required PendingReviewJob job,
    required Map<String, dynamic> review,
  }) async {
    await transaction(() async {
      await cacheReview(job.handHash, review);
      await (delete(
        pendingReviews,
      )..where((row) => row.id.equals(job.id))).go();
    });
  }

  Future<void> cacheReview(String handHash, Map<String, dynamic> review) async {
    final row =
        await (select(localHands)
              ..where((item) => item.handHash.equals(handHash))
              ..limit(1))
            .getSingleOrNull();
    if (row == null) return;
    final payload = Map<String, dynamic>.from(
      jsonDecode(row.payload) as Map<dynamic, dynamic>,
    );
    payload['deep_review'] = review;
    payload['reviewed_at'] = DateTime.now().toUtc().toIso8601String();
    await (update(localHands)..where((item) => item.id.equals(row.id))).write(
      LocalHandsCompanion(payload: Value(jsonEncode(payload))),
    );
  }

  Future<Map<String, dynamic>?> cachedReview(String handHash) async {
    final row =
        await (select(localHands)
              ..where((item) => item.handHash.equals(handHash))
              ..limit(1))
            .getSingleOrNull();
    if (row == null) return null;
    final payload = Map<String, dynamic>.from(
      jsonDecode(row.payload) as Map<dynamic, dynamic>,
    );
    final review = payload['deep_review'];
    return review is Map ? Map<String, dynamic>.from(review) : null;
  }

  Future<LocalVaultSummary> localVaultSummary() async {
    final hands = await select(localHands).get();
    final pending = await select(pendingReviews).get();
    var reviewed = 0;
    Map<String, dynamic>? latestReview;
    for (final hand in hands) {
      final payload = Map<String, dynamic>.from(
        jsonDecode(hand.payload) as Map<dynamic, dynamic>,
      );
      final review = payload['deep_review'];
      if (review is Map) {
        reviewed += 1;
        latestReview = Map<String, dynamic>.from(review);
      }
    }
    return LocalVaultSummary(
      completedHands: hands.length,
      reviewedHands: reviewed,
      pendingReviews: pending.length,
      latestReview: latestReview,
    );
  }
}

class PendingReviewJob {
  const PendingReviewJob({
    required this.id,
    required this.handHash,
    required this.request,
    required this.attempts,
    required this.lastErrorCode,
    required this.nextRetryAt,
  });

  factory PendingReviewJob.fromRow(PendingReview row) {
    final decoded = Map<String, dynamic>.from(
      jsonDecode(row.payload) as Map<dynamic, dynamic>,
    );
    final request = decoded['request'] is Map
        ? Map<String, dynamic>.from(decoded['request'] as Map)
        : decoded;
    final nextRaw = decoded['next_retry_at'] as String?;
    return PendingReviewJob(
      id: row.id,
      handHash: row.handHash,
      request: request,
      attempts: row.attempts,
      lastErrorCode: decoded['last_error_code'] as String?,
      nextRetryAt: nextRaw == null ? null : DateTime.tryParse(nextRaw)?.toUtc(),
    );
  }

  final int id;
  final String handHash;
  final Map<String, dynamic> request;
  final int attempts;
  final String? lastErrorCode;
  final DateTime? nextRetryAt;
}

class LocalVaultSummary {
  const LocalVaultSummary({
    required this.completedHands,
    required this.reviewedHands,
    required this.pendingReviews,
    this.latestReview,
  });

  final int completedHands;
  final int reviewedHands;
  final int pendingReviews;
  final Map<String, dynamic>? latestReview;
}
