import 'dart:convert';
import 'dart:io';

import 'package:drift/drift.dart' show Variable;
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:poker_trainer_ai/core/app_database.dart';
import 'package:sqlite3/sqlite3.dart';

void main() {
  group('database schema v2', () {
    test(
      'fresh database has user version 2 and a unique pending hash',
      () async {
        final database = AppDatabase(NativeDatabase.memory());
        addTearDown(database.close);

        await database.queueReview(
          hash: 'fresh-hash',
          payload: {'marker': 'first'},
        );
        final version = await database
            .customSelect('PRAGMA user_version')
            .getSingle();
        expect(version.read<int>('user_version'), 2);

        final table = await database
            .customSelect(
              "SELECT sql FROM sqlite_master WHERE type = 'table' "
              "AND name = 'pending_reviews'",
            )
            .getSingle();
        expect(
          table.read<String>('sql'),
          matches(RegExp(r'"?hand_hash"? TEXT NOT NULL UNIQUE')),
        );

        await expectLater(
          database.customStatement(
            'INSERT INTO pending_reviews '
            '(hand_hash, payload, attempts, created_at) VALUES (?, ?, 0, ?)',
            ['fresh-hash', '{}', 10],
          ),
          throwsA(isA<SqliteException>()),
        );
      },
    );

    test(
      'v1 upgrade preserves data and deterministically deduplicates jobs',
      () async {
        final directory = await Directory.systemTemp.createTemp('poker-v1-v2-');
        addTearDown(() => directory.delete(recursive: true));
        final file = File('${directory.path}/poker.sqlite');
        _createV1Database(file);

        final database = AppDatabase(NativeDatabase(file));
        addTearDown(database.close);
        final jobs = await database.pendingReviewJobs(force: true);

        expect(await database.completedHandCount(), 1);
        expect((await database.latestPlan())?['plan_id'], 'v1-plan');
        expect(jobs, hasLength(2));
        final duplicate = jobs.singleWhere(
          (job) => job.handHash == 'duplicate-hash',
        );
        expect(duplicate.id, 3);
        expect(duplicate.attempts, 5);
        expect(duplicate.request['winner'], 'attempts-then-created-at');
        expect(
          duplicate.lastErrorCode,
          isNull,
          reason: 'legacy payload stays compatible',
        );

        final version = await database
            .customSelect('PRAGMA user_version')
            .getSingle();
        expect(version.read<int>('user_version'), 2);
        final duplicateCount = await database
            .customSelect(
              'SELECT COUNT(*) AS total FROM pending_reviews '
              'WHERE hand_hash = ?',
              variables: [const Variable('duplicate-hash')],
            )
            .getSingle();
        expect(duplicateCount.read<int>('total'), 1);
      },
    );

    test(
      'concurrent queue calls insert one row and never overwrite payload',
      () async {
        final database = AppDatabase(NativeDatabase.memory());
        addTearDown(database.close);
        await database.queueReview(
          hash: 'concurrent-hash',
          payload: {'marker': 'original'},
        );

        await Future.wait([
          for (var index = 0; index < 64; index++)
            database.queueReview(
              hash: 'concurrent-hash',
              payload: {'marker': 'replacement-$index'},
            ),
        ]);

        expect(await database.pendingReviewCount(), 1);
        final job = await database.pendingReviewForHash('concurrent-hash');
        expect(job?.request['marker'], 'original');
      },
    );

    test(
      'migration failure rolls back schema, rows, and user version',
      () async {
        final directory = await Directory.systemTemp.createTemp(
          'poker-v1-fail-',
        );
        addTearDown(() => directory.delete(recursive: true));
        final file = File('${directory.path}/poker.sqlite');
        _createV1Database(file);

        final database = AppDatabase.forTesting(
          NativeDatabase(file),
          beforeV2Swap: () async =>
              throw StateError('controlled migration failure'),
        );
        await expectLater(
          database.pendingReviewCount(),
          throwsA(isA<StateError>()),
        );
        await database.close();

        final raw = sqlite3.open(file.path);
        addTearDown(raw.close);
        expect(raw.userVersion, 1);
        expect(
          raw
              .select('SELECT COUNT(*) AS total FROM local_hands')
              .single['total'],
          1,
        );
        expect(
          raw
              .select('SELECT COUNT(*) AS total FROM cached_plans')
              .single['total'],
          1,
        );
        expect(
          raw
              .select('SELECT COUNT(*) AS total FROM pending_reviews')
              .single['total'],
          4,
        );
        expect(
          raw
              .select(
                "SELECT COUNT(*) AS total FROM sqlite_master "
                "WHERE type = 'table' AND name = 'pending_reviews_v2'",
              )
              .single['total'],
          0,
        );
      },
    );

    test(
      'unknown migration versions fail without changing user version',
      () async {
        final directory = await Directory.systemTemp.createTemp('poker-v3-');
        addTearDown(() => directory.delete(recursive: true));
        final file = File('${directory.path}/poker.sqlite');
        _createV1Database(file, userVersion: 3);

        final database = AppDatabase(NativeDatabase(file));
        await expectLater(
          database.pendingReviewCount(),
          throwsA(
            isA<StateError>().having(
              (error) => error.message,
              'message',
              contains('v3 to v2'),
            ),
          ),
        );
        await database.close();

        final raw = sqlite3.open(file.path);
        addTearDown(raw.close);
        expect(raw.userVersion, 3);
        expect(
          raw
              .select('SELECT COUNT(*) AS total FROM pending_reviews')
              .single['total'],
          4,
        );
      },
    );
  });
}

void _createV1Database(File file, {int userVersion = 1}) {
  final raw = sqlite3.open(file.path);
  try {
    raw.execute('''
      CREATE TABLE local_hands (
        id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
        hand_hash TEXT NOT NULL UNIQUE,
        payload TEXT NOT NULL,
        target_leak TEXT,
        completed_at INTEGER NOT NULL
      );
      CREATE TABLE cached_plans (
        plan_id TEXT NOT NULL PRIMARY KEY,
        payload TEXT NOT NULL,
        expires_at INTEGER NOT NULL,
        cached_at INTEGER NOT NULL
      );
      CREATE TABLE pending_reviews (
        id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
        hand_hash TEXT NOT NULL,
        payload TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL
      );
    ''');
    raw.execute(
      'INSERT INTO local_hands '
      '(hand_hash, payload, target_leak, completed_at) VALUES (?, ?, ?, ?)',
      [
        'saved-hand',
        jsonEncode({'hand_number': 1}),
        null,
        100,
      ],
    );
    final expires =
        DateTime.now()
            .toUtc()
            .add(const Duration(days: 7))
            .millisecondsSinceEpoch ~/
        1000;
    raw.execute(
      'INSERT INTO cached_plans '
      '(plan_id, payload, expires_at, cached_at) VALUES (?, ?, ?, ?)',
      [
        'v1-plan',
        jsonEncode({
          'plan_id': 'v1-plan',
          'expires_at': DateTime.now()
              .toUtc()
              .add(const Duration(days: 7))
              .toIso8601String(),
          'drills': <Object>[],
        }),
        expires,
        100,
      ],
    );
    final rows = [
      [
        1,
        'duplicate-hash',
        jsonEncode({'winner': 'lower-attempts'}),
        2,
        100,
      ],
      [
        2,
        'duplicate-hash',
        jsonEncode({'winner': 'later-created-at'}),
        5,
        200,
      ],
      [
        3,
        'duplicate-hash',
        jsonEncode({'winner': 'attempts-then-created-at'}),
        5,
        150,
      ],
      [
        4,
        'unique-hash',
        jsonEncode({
          'request': {'winner': 'unique-envelope'},
          'last_error_code': 'timeout',
          'next_retry_at': null,
        }),
        1,
        120,
      ],
    ];
    for (final row in rows) {
      raw.execute(
        'INSERT INTO pending_reviews '
        '(id, hand_hash, payload, attempts, created_at) VALUES (?, ?, ?, ?, ?)',
        row,
      );
    }
    raw.userVersion = userVersion;
  } finally {
    raw.close();
  }
}
