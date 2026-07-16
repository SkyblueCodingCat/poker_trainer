// GENERATED CODE - DO NOT MODIFY BY HAND

part of 'app_database.dart';

// ignore_for_file: type=lint
class $LocalHandsTable extends LocalHands
    with TableInfo<$LocalHandsTable, LocalHand> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $LocalHandsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _idMeta = const VerificationMeta('id');
  @override
  late final GeneratedColumn<int> id = GeneratedColumn<int>(
    'id',
    aliasedName,
    false,
    hasAutoIncrement: true,
    type: DriftSqlType.int,
    requiredDuringInsert: false,
    defaultConstraints: GeneratedColumn.constraintIsAlways(
      'PRIMARY KEY AUTOINCREMENT',
    ),
  );
  static const VerificationMeta _handHashMeta = const VerificationMeta(
    'handHash',
  );
  @override
  late final GeneratedColumn<String> handHash = GeneratedColumn<String>(
    'hand_hash',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
    defaultConstraints: GeneratedColumn.constraintIsAlways('UNIQUE'),
  );
  static const VerificationMeta _payloadMeta = const VerificationMeta(
    'payload',
  );
  @override
  late final GeneratedColumn<String> payload = GeneratedColumn<String>(
    'payload',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _targetLeakMeta = const VerificationMeta(
    'targetLeak',
  );
  @override
  late final GeneratedColumn<String> targetLeak = GeneratedColumn<String>(
    'target_leak',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _completedAtMeta = const VerificationMeta(
    'completedAt',
  );
  @override
  late final GeneratedColumn<DateTime> completedAt = GeneratedColumn<DateTime>(
    'completed_at',
    aliasedName,
    false,
    type: DriftSqlType.dateTime,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [
    id,
    handHash,
    payload,
    targetLeak,
    completedAt,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'local_hands';
  @override
  VerificationContext validateIntegrity(
    Insertable<LocalHand> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('id')) {
      context.handle(_idMeta, id.isAcceptableOrUnknown(data['id']!, _idMeta));
    }
    if (data.containsKey('hand_hash')) {
      context.handle(
        _handHashMeta,
        handHash.isAcceptableOrUnknown(data['hand_hash']!, _handHashMeta),
      );
    } else if (isInserting) {
      context.missing(_handHashMeta);
    }
    if (data.containsKey('payload')) {
      context.handle(
        _payloadMeta,
        payload.isAcceptableOrUnknown(data['payload']!, _payloadMeta),
      );
    } else if (isInserting) {
      context.missing(_payloadMeta);
    }
    if (data.containsKey('target_leak')) {
      context.handle(
        _targetLeakMeta,
        targetLeak.isAcceptableOrUnknown(data['target_leak']!, _targetLeakMeta),
      );
    }
    if (data.containsKey('completed_at')) {
      context.handle(
        _completedAtMeta,
        completedAt.isAcceptableOrUnknown(
          data['completed_at']!,
          _completedAtMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_completedAtMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {id};
  @override
  LocalHand map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return LocalHand(
      id: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}id'],
      )!,
      handHash: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}hand_hash'],
      )!,
      payload: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}payload'],
      )!,
      targetLeak: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}target_leak'],
      ),
      completedAt: attachedDatabase.typeMapping.read(
        DriftSqlType.dateTime,
        data['${effectivePrefix}completed_at'],
      )!,
    );
  }

  @override
  $LocalHandsTable createAlias(String alias) {
    return $LocalHandsTable(attachedDatabase, alias);
  }
}

class LocalHand extends DataClass implements Insertable<LocalHand> {
  final int id;
  final String handHash;
  final String payload;
  final String? targetLeak;
  final DateTime completedAt;
  const LocalHand({
    required this.id,
    required this.handHash,
    required this.payload,
    this.targetLeak,
    required this.completedAt,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['id'] = Variable<int>(id);
    map['hand_hash'] = Variable<String>(handHash);
    map['payload'] = Variable<String>(payload);
    if (!nullToAbsent || targetLeak != null) {
      map['target_leak'] = Variable<String>(targetLeak);
    }
    map['completed_at'] = Variable<DateTime>(completedAt);
    return map;
  }

  LocalHandsCompanion toCompanion(bool nullToAbsent) {
    return LocalHandsCompanion(
      id: Value(id),
      handHash: Value(handHash),
      payload: Value(payload),
      targetLeak: targetLeak == null && nullToAbsent
          ? const Value.absent()
          : Value(targetLeak),
      completedAt: Value(completedAt),
    );
  }

  factory LocalHand.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return LocalHand(
      id: serializer.fromJson<int>(json['id']),
      handHash: serializer.fromJson<String>(json['handHash']),
      payload: serializer.fromJson<String>(json['payload']),
      targetLeak: serializer.fromJson<String?>(json['targetLeak']),
      completedAt: serializer.fromJson<DateTime>(json['completedAt']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'id': serializer.toJson<int>(id),
      'handHash': serializer.toJson<String>(handHash),
      'payload': serializer.toJson<String>(payload),
      'targetLeak': serializer.toJson<String?>(targetLeak),
      'completedAt': serializer.toJson<DateTime>(completedAt),
    };
  }

  LocalHand copyWith({
    int? id,
    String? handHash,
    String? payload,
    Value<String?> targetLeak = const Value.absent(),
    DateTime? completedAt,
  }) => LocalHand(
    id: id ?? this.id,
    handHash: handHash ?? this.handHash,
    payload: payload ?? this.payload,
    targetLeak: targetLeak.present ? targetLeak.value : this.targetLeak,
    completedAt: completedAt ?? this.completedAt,
  );
  LocalHand copyWithCompanion(LocalHandsCompanion data) {
    return LocalHand(
      id: data.id.present ? data.id.value : this.id,
      handHash: data.handHash.present ? data.handHash.value : this.handHash,
      payload: data.payload.present ? data.payload.value : this.payload,
      targetLeak: data.targetLeak.present
          ? data.targetLeak.value
          : this.targetLeak,
      completedAt: data.completedAt.present
          ? data.completedAt.value
          : this.completedAt,
    );
  }

  @override
  String toString() {
    return (StringBuffer('LocalHand(')
          ..write('id: $id, ')
          ..write('handHash: $handHash, ')
          ..write('payload: $payload, ')
          ..write('targetLeak: $targetLeak, ')
          ..write('completedAt: $completedAt')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode =>
      Object.hash(id, handHash, payload, targetLeak, completedAt);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is LocalHand &&
          other.id == this.id &&
          other.handHash == this.handHash &&
          other.payload == this.payload &&
          other.targetLeak == this.targetLeak &&
          other.completedAt == this.completedAt);
}

class LocalHandsCompanion extends UpdateCompanion<LocalHand> {
  final Value<int> id;
  final Value<String> handHash;
  final Value<String> payload;
  final Value<String?> targetLeak;
  final Value<DateTime> completedAt;
  const LocalHandsCompanion({
    this.id = const Value.absent(),
    this.handHash = const Value.absent(),
    this.payload = const Value.absent(),
    this.targetLeak = const Value.absent(),
    this.completedAt = const Value.absent(),
  });
  LocalHandsCompanion.insert({
    this.id = const Value.absent(),
    required String handHash,
    required String payload,
    this.targetLeak = const Value.absent(),
    required DateTime completedAt,
  }) : handHash = Value(handHash),
       payload = Value(payload),
       completedAt = Value(completedAt);
  static Insertable<LocalHand> custom({
    Expression<int>? id,
    Expression<String>? handHash,
    Expression<String>? payload,
    Expression<String>? targetLeak,
    Expression<DateTime>? completedAt,
  }) {
    return RawValuesInsertable({
      if (id != null) 'id': id,
      if (handHash != null) 'hand_hash': handHash,
      if (payload != null) 'payload': payload,
      if (targetLeak != null) 'target_leak': targetLeak,
      if (completedAt != null) 'completed_at': completedAt,
    });
  }

  LocalHandsCompanion copyWith({
    Value<int>? id,
    Value<String>? handHash,
    Value<String>? payload,
    Value<String?>? targetLeak,
    Value<DateTime>? completedAt,
  }) {
    return LocalHandsCompanion(
      id: id ?? this.id,
      handHash: handHash ?? this.handHash,
      payload: payload ?? this.payload,
      targetLeak: targetLeak ?? this.targetLeak,
      completedAt: completedAt ?? this.completedAt,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (id.present) {
      map['id'] = Variable<int>(id.value);
    }
    if (handHash.present) {
      map['hand_hash'] = Variable<String>(handHash.value);
    }
    if (payload.present) {
      map['payload'] = Variable<String>(payload.value);
    }
    if (targetLeak.present) {
      map['target_leak'] = Variable<String>(targetLeak.value);
    }
    if (completedAt.present) {
      map['completed_at'] = Variable<DateTime>(completedAt.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('LocalHandsCompanion(')
          ..write('id: $id, ')
          ..write('handHash: $handHash, ')
          ..write('payload: $payload, ')
          ..write('targetLeak: $targetLeak, ')
          ..write('completedAt: $completedAt')
          ..write(')'))
        .toString();
  }
}

class $CachedPlansTable extends CachedPlans
    with TableInfo<$CachedPlansTable, CachedPlan> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $CachedPlansTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _planIdMeta = const VerificationMeta('planId');
  @override
  late final GeneratedColumn<String> planId = GeneratedColumn<String>(
    'plan_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _payloadMeta = const VerificationMeta(
    'payload',
  );
  @override
  late final GeneratedColumn<String> payload = GeneratedColumn<String>(
    'payload',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _expiresAtMeta = const VerificationMeta(
    'expiresAt',
  );
  @override
  late final GeneratedColumn<DateTime> expiresAt = GeneratedColumn<DateTime>(
    'expires_at',
    aliasedName,
    false,
    type: DriftSqlType.dateTime,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _cachedAtMeta = const VerificationMeta(
    'cachedAt',
  );
  @override
  late final GeneratedColumn<DateTime> cachedAt = GeneratedColumn<DateTime>(
    'cached_at',
    aliasedName,
    false,
    type: DriftSqlType.dateTime,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [planId, payload, expiresAt, cachedAt];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'cached_plans';
  @override
  VerificationContext validateIntegrity(
    Insertable<CachedPlan> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('plan_id')) {
      context.handle(
        _planIdMeta,
        planId.isAcceptableOrUnknown(data['plan_id']!, _planIdMeta),
      );
    } else if (isInserting) {
      context.missing(_planIdMeta);
    }
    if (data.containsKey('payload')) {
      context.handle(
        _payloadMeta,
        payload.isAcceptableOrUnknown(data['payload']!, _payloadMeta),
      );
    } else if (isInserting) {
      context.missing(_payloadMeta);
    }
    if (data.containsKey('expires_at')) {
      context.handle(
        _expiresAtMeta,
        expiresAt.isAcceptableOrUnknown(data['expires_at']!, _expiresAtMeta),
      );
    } else if (isInserting) {
      context.missing(_expiresAtMeta);
    }
    if (data.containsKey('cached_at')) {
      context.handle(
        _cachedAtMeta,
        cachedAt.isAcceptableOrUnknown(data['cached_at']!, _cachedAtMeta),
      );
    } else if (isInserting) {
      context.missing(_cachedAtMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {planId};
  @override
  CachedPlan map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return CachedPlan(
      planId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}plan_id'],
      )!,
      payload: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}payload'],
      )!,
      expiresAt: attachedDatabase.typeMapping.read(
        DriftSqlType.dateTime,
        data['${effectivePrefix}expires_at'],
      )!,
      cachedAt: attachedDatabase.typeMapping.read(
        DriftSqlType.dateTime,
        data['${effectivePrefix}cached_at'],
      )!,
    );
  }

  @override
  $CachedPlansTable createAlias(String alias) {
    return $CachedPlansTable(attachedDatabase, alias);
  }
}

class CachedPlan extends DataClass implements Insertable<CachedPlan> {
  final String planId;
  final String payload;
  final DateTime expiresAt;
  final DateTime cachedAt;
  const CachedPlan({
    required this.planId,
    required this.payload,
    required this.expiresAt,
    required this.cachedAt,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['plan_id'] = Variable<String>(planId);
    map['payload'] = Variable<String>(payload);
    map['expires_at'] = Variable<DateTime>(expiresAt);
    map['cached_at'] = Variable<DateTime>(cachedAt);
    return map;
  }

  CachedPlansCompanion toCompanion(bool nullToAbsent) {
    return CachedPlansCompanion(
      planId: Value(planId),
      payload: Value(payload),
      expiresAt: Value(expiresAt),
      cachedAt: Value(cachedAt),
    );
  }

  factory CachedPlan.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return CachedPlan(
      planId: serializer.fromJson<String>(json['planId']),
      payload: serializer.fromJson<String>(json['payload']),
      expiresAt: serializer.fromJson<DateTime>(json['expiresAt']),
      cachedAt: serializer.fromJson<DateTime>(json['cachedAt']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'planId': serializer.toJson<String>(planId),
      'payload': serializer.toJson<String>(payload),
      'expiresAt': serializer.toJson<DateTime>(expiresAt),
      'cachedAt': serializer.toJson<DateTime>(cachedAt),
    };
  }

  CachedPlan copyWith({
    String? planId,
    String? payload,
    DateTime? expiresAt,
    DateTime? cachedAt,
  }) => CachedPlan(
    planId: planId ?? this.planId,
    payload: payload ?? this.payload,
    expiresAt: expiresAt ?? this.expiresAt,
    cachedAt: cachedAt ?? this.cachedAt,
  );
  CachedPlan copyWithCompanion(CachedPlansCompanion data) {
    return CachedPlan(
      planId: data.planId.present ? data.planId.value : this.planId,
      payload: data.payload.present ? data.payload.value : this.payload,
      expiresAt: data.expiresAt.present ? data.expiresAt.value : this.expiresAt,
      cachedAt: data.cachedAt.present ? data.cachedAt.value : this.cachedAt,
    );
  }

  @override
  String toString() {
    return (StringBuffer('CachedPlan(')
          ..write('planId: $planId, ')
          ..write('payload: $payload, ')
          ..write('expiresAt: $expiresAt, ')
          ..write('cachedAt: $cachedAt')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(planId, payload, expiresAt, cachedAt);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is CachedPlan &&
          other.planId == this.planId &&
          other.payload == this.payload &&
          other.expiresAt == this.expiresAt &&
          other.cachedAt == this.cachedAt);
}

class CachedPlansCompanion extends UpdateCompanion<CachedPlan> {
  final Value<String> planId;
  final Value<String> payload;
  final Value<DateTime> expiresAt;
  final Value<DateTime> cachedAt;
  final Value<int> rowid;
  const CachedPlansCompanion({
    this.planId = const Value.absent(),
    this.payload = const Value.absent(),
    this.expiresAt = const Value.absent(),
    this.cachedAt = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  CachedPlansCompanion.insert({
    required String planId,
    required String payload,
    required DateTime expiresAt,
    required DateTime cachedAt,
    this.rowid = const Value.absent(),
  }) : planId = Value(planId),
       payload = Value(payload),
       expiresAt = Value(expiresAt),
       cachedAt = Value(cachedAt);
  static Insertable<CachedPlan> custom({
    Expression<String>? planId,
    Expression<String>? payload,
    Expression<DateTime>? expiresAt,
    Expression<DateTime>? cachedAt,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (planId != null) 'plan_id': planId,
      if (payload != null) 'payload': payload,
      if (expiresAt != null) 'expires_at': expiresAt,
      if (cachedAt != null) 'cached_at': cachedAt,
      if (rowid != null) 'rowid': rowid,
    });
  }

  CachedPlansCompanion copyWith({
    Value<String>? planId,
    Value<String>? payload,
    Value<DateTime>? expiresAt,
    Value<DateTime>? cachedAt,
    Value<int>? rowid,
  }) {
    return CachedPlansCompanion(
      planId: planId ?? this.planId,
      payload: payload ?? this.payload,
      expiresAt: expiresAt ?? this.expiresAt,
      cachedAt: cachedAt ?? this.cachedAt,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (planId.present) {
      map['plan_id'] = Variable<String>(planId.value);
    }
    if (payload.present) {
      map['payload'] = Variable<String>(payload.value);
    }
    if (expiresAt.present) {
      map['expires_at'] = Variable<DateTime>(expiresAt.value);
    }
    if (cachedAt.present) {
      map['cached_at'] = Variable<DateTime>(cachedAt.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('CachedPlansCompanion(')
          ..write('planId: $planId, ')
          ..write('payload: $payload, ')
          ..write('expiresAt: $expiresAt, ')
          ..write('cachedAt: $cachedAt, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $PendingReviewsTable extends PendingReviews
    with TableInfo<$PendingReviewsTable, PendingReview> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $PendingReviewsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _idMeta = const VerificationMeta('id');
  @override
  late final GeneratedColumn<int> id = GeneratedColumn<int>(
    'id',
    aliasedName,
    false,
    hasAutoIncrement: true,
    type: DriftSqlType.int,
    requiredDuringInsert: false,
    defaultConstraints: GeneratedColumn.constraintIsAlways(
      'PRIMARY KEY AUTOINCREMENT',
    ),
  );
  static const VerificationMeta _handHashMeta = const VerificationMeta(
    'handHash',
  );
  @override
  late final GeneratedColumn<String> handHash = GeneratedColumn<String>(
    'hand_hash',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
    defaultConstraints: GeneratedColumn.constraintIsAlways('UNIQUE'),
  );
  static const VerificationMeta _payloadMeta = const VerificationMeta(
    'payload',
  );
  @override
  late final GeneratedColumn<String> payload = GeneratedColumn<String>(
    'payload',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _attemptsMeta = const VerificationMeta(
    'attempts',
  );
  @override
  late final GeneratedColumn<int> attempts = GeneratedColumn<int>(
    'attempts',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: false,
    defaultValue: const Constant(0),
  );
  static const VerificationMeta _createdAtMeta = const VerificationMeta(
    'createdAt',
  );
  @override
  late final GeneratedColumn<DateTime> createdAt = GeneratedColumn<DateTime>(
    'created_at',
    aliasedName,
    false,
    type: DriftSqlType.dateTime,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [
    id,
    handHash,
    payload,
    attempts,
    createdAt,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'pending_reviews';
  @override
  VerificationContext validateIntegrity(
    Insertable<PendingReview> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('id')) {
      context.handle(_idMeta, id.isAcceptableOrUnknown(data['id']!, _idMeta));
    }
    if (data.containsKey('hand_hash')) {
      context.handle(
        _handHashMeta,
        handHash.isAcceptableOrUnknown(data['hand_hash']!, _handHashMeta),
      );
    } else if (isInserting) {
      context.missing(_handHashMeta);
    }
    if (data.containsKey('payload')) {
      context.handle(
        _payloadMeta,
        payload.isAcceptableOrUnknown(data['payload']!, _payloadMeta),
      );
    } else if (isInserting) {
      context.missing(_payloadMeta);
    }
    if (data.containsKey('attempts')) {
      context.handle(
        _attemptsMeta,
        attempts.isAcceptableOrUnknown(data['attempts']!, _attemptsMeta),
      );
    }
    if (data.containsKey('created_at')) {
      context.handle(
        _createdAtMeta,
        createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta),
      );
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {id};
  @override
  PendingReview map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return PendingReview(
      id: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}id'],
      )!,
      handHash: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}hand_hash'],
      )!,
      payload: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}payload'],
      )!,
      attempts: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}attempts'],
      )!,
      createdAt: attachedDatabase.typeMapping.read(
        DriftSqlType.dateTime,
        data['${effectivePrefix}created_at'],
      )!,
    );
  }

  @override
  $PendingReviewsTable createAlias(String alias) {
    return $PendingReviewsTable(attachedDatabase, alias);
  }
}

class PendingReview extends DataClass implements Insertable<PendingReview> {
  final int id;
  final String handHash;
  final String payload;
  final int attempts;
  final DateTime createdAt;
  const PendingReview({
    required this.id,
    required this.handHash,
    required this.payload,
    required this.attempts,
    required this.createdAt,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['id'] = Variable<int>(id);
    map['hand_hash'] = Variable<String>(handHash);
    map['payload'] = Variable<String>(payload);
    map['attempts'] = Variable<int>(attempts);
    map['created_at'] = Variable<DateTime>(createdAt);
    return map;
  }

  PendingReviewsCompanion toCompanion(bool nullToAbsent) {
    return PendingReviewsCompanion(
      id: Value(id),
      handHash: Value(handHash),
      payload: Value(payload),
      attempts: Value(attempts),
      createdAt: Value(createdAt),
    );
  }

  factory PendingReview.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return PendingReview(
      id: serializer.fromJson<int>(json['id']),
      handHash: serializer.fromJson<String>(json['handHash']),
      payload: serializer.fromJson<String>(json['payload']),
      attempts: serializer.fromJson<int>(json['attempts']),
      createdAt: serializer.fromJson<DateTime>(json['createdAt']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'id': serializer.toJson<int>(id),
      'handHash': serializer.toJson<String>(handHash),
      'payload': serializer.toJson<String>(payload),
      'attempts': serializer.toJson<int>(attempts),
      'createdAt': serializer.toJson<DateTime>(createdAt),
    };
  }

  PendingReview copyWith({
    int? id,
    String? handHash,
    String? payload,
    int? attempts,
    DateTime? createdAt,
  }) => PendingReview(
    id: id ?? this.id,
    handHash: handHash ?? this.handHash,
    payload: payload ?? this.payload,
    attempts: attempts ?? this.attempts,
    createdAt: createdAt ?? this.createdAt,
  );
  PendingReview copyWithCompanion(PendingReviewsCompanion data) {
    return PendingReview(
      id: data.id.present ? data.id.value : this.id,
      handHash: data.handHash.present ? data.handHash.value : this.handHash,
      payload: data.payload.present ? data.payload.value : this.payload,
      attempts: data.attempts.present ? data.attempts.value : this.attempts,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
    );
  }

  @override
  String toString() {
    return (StringBuffer('PendingReview(')
          ..write('id: $id, ')
          ..write('handHash: $handHash, ')
          ..write('payload: $payload, ')
          ..write('attempts: $attempts, ')
          ..write('createdAt: $createdAt')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(id, handHash, payload, attempts, createdAt);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is PendingReview &&
          other.id == this.id &&
          other.handHash == this.handHash &&
          other.payload == this.payload &&
          other.attempts == this.attempts &&
          other.createdAt == this.createdAt);
}

class PendingReviewsCompanion extends UpdateCompanion<PendingReview> {
  final Value<int> id;
  final Value<String> handHash;
  final Value<String> payload;
  final Value<int> attempts;
  final Value<DateTime> createdAt;
  const PendingReviewsCompanion({
    this.id = const Value.absent(),
    this.handHash = const Value.absent(),
    this.payload = const Value.absent(),
    this.attempts = const Value.absent(),
    this.createdAt = const Value.absent(),
  });
  PendingReviewsCompanion.insert({
    this.id = const Value.absent(),
    required String handHash,
    required String payload,
    this.attempts = const Value.absent(),
    required DateTime createdAt,
  }) : handHash = Value(handHash),
       payload = Value(payload),
       createdAt = Value(createdAt);
  static Insertable<PendingReview> custom({
    Expression<int>? id,
    Expression<String>? handHash,
    Expression<String>? payload,
    Expression<int>? attempts,
    Expression<DateTime>? createdAt,
  }) {
    return RawValuesInsertable({
      if (id != null) 'id': id,
      if (handHash != null) 'hand_hash': handHash,
      if (payload != null) 'payload': payload,
      if (attempts != null) 'attempts': attempts,
      if (createdAt != null) 'created_at': createdAt,
    });
  }

  PendingReviewsCompanion copyWith({
    Value<int>? id,
    Value<String>? handHash,
    Value<String>? payload,
    Value<int>? attempts,
    Value<DateTime>? createdAt,
  }) {
    return PendingReviewsCompanion(
      id: id ?? this.id,
      handHash: handHash ?? this.handHash,
      payload: payload ?? this.payload,
      attempts: attempts ?? this.attempts,
      createdAt: createdAt ?? this.createdAt,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (id.present) {
      map['id'] = Variable<int>(id.value);
    }
    if (handHash.present) {
      map['hand_hash'] = Variable<String>(handHash.value);
    }
    if (payload.present) {
      map['payload'] = Variable<String>(payload.value);
    }
    if (attempts.present) {
      map['attempts'] = Variable<int>(attempts.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<DateTime>(createdAt.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('PendingReviewsCompanion(')
          ..write('id: $id, ')
          ..write('handHash: $handHash, ')
          ..write('payload: $payload, ')
          ..write('attempts: $attempts, ')
          ..write('createdAt: $createdAt')
          ..write(')'))
        .toString();
  }
}

abstract class _$AppDatabase extends GeneratedDatabase {
  _$AppDatabase(QueryExecutor e) : super(e);
  $AppDatabaseManager get managers => $AppDatabaseManager(this);
  late final $LocalHandsTable localHands = $LocalHandsTable(this);
  late final $CachedPlansTable cachedPlans = $CachedPlansTable(this);
  late final $PendingReviewsTable pendingReviews = $PendingReviewsTable(this);
  @override
  Iterable<TableInfo<Table, Object?>> get allTables =>
      allSchemaEntities.whereType<TableInfo<Table, Object?>>();
  @override
  List<DatabaseSchemaEntity> get allSchemaEntities => [
    localHands,
    cachedPlans,
    pendingReviews,
  ];
}

typedef $$LocalHandsTableCreateCompanionBuilder =
    LocalHandsCompanion Function({
      Value<int> id,
      required String handHash,
      required String payload,
      Value<String?> targetLeak,
      required DateTime completedAt,
    });
typedef $$LocalHandsTableUpdateCompanionBuilder =
    LocalHandsCompanion Function({
      Value<int> id,
      Value<String> handHash,
      Value<String> payload,
      Value<String?> targetLeak,
      Value<DateTime> completedAt,
    });

class $$LocalHandsTableFilterComposer
    extends Composer<_$AppDatabase, $LocalHandsTable> {
  $$LocalHandsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<int> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get handHash => $composableBuilder(
    column: $table.handHash,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get targetLeak => $composableBuilder(
    column: $table.targetLeak,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<DateTime> get completedAt => $composableBuilder(
    column: $table.completedAt,
    builder: (column) => ColumnFilters(column),
  );
}

class $$LocalHandsTableOrderingComposer
    extends Composer<_$AppDatabase, $LocalHandsTable> {
  $$LocalHandsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<int> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get handHash => $composableBuilder(
    column: $table.handHash,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get targetLeak => $composableBuilder(
    column: $table.targetLeak,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<DateTime> get completedAt => $composableBuilder(
    column: $table.completedAt,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$LocalHandsTableAnnotationComposer
    extends Composer<_$AppDatabase, $LocalHandsTable> {
  $$LocalHandsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<int> get id =>
      $composableBuilder(column: $table.id, builder: (column) => column);

  GeneratedColumn<String> get handHash =>
      $composableBuilder(column: $table.handHash, builder: (column) => column);

  GeneratedColumn<String> get payload =>
      $composableBuilder(column: $table.payload, builder: (column) => column);

  GeneratedColumn<String> get targetLeak => $composableBuilder(
    column: $table.targetLeak,
    builder: (column) => column,
  );

  GeneratedColumn<DateTime> get completedAt => $composableBuilder(
    column: $table.completedAt,
    builder: (column) => column,
  );
}

class $$LocalHandsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $LocalHandsTable,
          LocalHand,
          $$LocalHandsTableFilterComposer,
          $$LocalHandsTableOrderingComposer,
          $$LocalHandsTableAnnotationComposer,
          $$LocalHandsTableCreateCompanionBuilder,
          $$LocalHandsTableUpdateCompanionBuilder,
          (
            LocalHand,
            BaseReferences<_$AppDatabase, $LocalHandsTable, LocalHand>,
          ),
          LocalHand,
          PrefetchHooks Function()
        > {
  $$LocalHandsTableTableManager(_$AppDatabase db, $LocalHandsTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$LocalHandsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$LocalHandsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$LocalHandsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<int> id = const Value.absent(),
                Value<String> handHash = const Value.absent(),
                Value<String> payload = const Value.absent(),
                Value<String?> targetLeak = const Value.absent(),
                Value<DateTime> completedAt = const Value.absent(),
              }) => LocalHandsCompanion(
                id: id,
                handHash: handHash,
                payload: payload,
                targetLeak: targetLeak,
                completedAt: completedAt,
              ),
          createCompanionCallback:
              ({
                Value<int> id = const Value.absent(),
                required String handHash,
                required String payload,
                Value<String?> targetLeak = const Value.absent(),
                required DateTime completedAt,
              }) => LocalHandsCompanion.insert(
                id: id,
                handHash: handHash,
                payload: payload,
                targetLeak: targetLeak,
                completedAt: completedAt,
              ),
          withReferenceMapper: (p0) => p0
              .map((e) => (e.readTable(table), BaseReferences(db, table, e)))
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$LocalHandsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $LocalHandsTable,
      LocalHand,
      $$LocalHandsTableFilterComposer,
      $$LocalHandsTableOrderingComposer,
      $$LocalHandsTableAnnotationComposer,
      $$LocalHandsTableCreateCompanionBuilder,
      $$LocalHandsTableUpdateCompanionBuilder,
      (LocalHand, BaseReferences<_$AppDatabase, $LocalHandsTable, LocalHand>),
      LocalHand,
      PrefetchHooks Function()
    >;
typedef $$CachedPlansTableCreateCompanionBuilder =
    CachedPlansCompanion Function({
      required String planId,
      required String payload,
      required DateTime expiresAt,
      required DateTime cachedAt,
      Value<int> rowid,
    });
typedef $$CachedPlansTableUpdateCompanionBuilder =
    CachedPlansCompanion Function({
      Value<String> planId,
      Value<String> payload,
      Value<DateTime> expiresAt,
      Value<DateTime> cachedAt,
      Value<int> rowid,
    });

class $$CachedPlansTableFilterComposer
    extends Composer<_$AppDatabase, $CachedPlansTable> {
  $$CachedPlansTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get planId => $composableBuilder(
    column: $table.planId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<DateTime> get expiresAt => $composableBuilder(
    column: $table.expiresAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<DateTime> get cachedAt => $composableBuilder(
    column: $table.cachedAt,
    builder: (column) => ColumnFilters(column),
  );
}

class $$CachedPlansTableOrderingComposer
    extends Composer<_$AppDatabase, $CachedPlansTable> {
  $$CachedPlansTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get planId => $composableBuilder(
    column: $table.planId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<DateTime> get expiresAt => $composableBuilder(
    column: $table.expiresAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<DateTime> get cachedAt => $composableBuilder(
    column: $table.cachedAt,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$CachedPlansTableAnnotationComposer
    extends Composer<_$AppDatabase, $CachedPlansTable> {
  $$CachedPlansTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get planId =>
      $composableBuilder(column: $table.planId, builder: (column) => column);

  GeneratedColumn<String> get payload =>
      $composableBuilder(column: $table.payload, builder: (column) => column);

  GeneratedColumn<DateTime> get expiresAt =>
      $composableBuilder(column: $table.expiresAt, builder: (column) => column);

  GeneratedColumn<DateTime> get cachedAt =>
      $composableBuilder(column: $table.cachedAt, builder: (column) => column);
}

class $$CachedPlansTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $CachedPlansTable,
          CachedPlan,
          $$CachedPlansTableFilterComposer,
          $$CachedPlansTableOrderingComposer,
          $$CachedPlansTableAnnotationComposer,
          $$CachedPlansTableCreateCompanionBuilder,
          $$CachedPlansTableUpdateCompanionBuilder,
          (
            CachedPlan,
            BaseReferences<_$AppDatabase, $CachedPlansTable, CachedPlan>,
          ),
          CachedPlan,
          PrefetchHooks Function()
        > {
  $$CachedPlansTableTableManager(_$AppDatabase db, $CachedPlansTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$CachedPlansTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$CachedPlansTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$CachedPlansTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> planId = const Value.absent(),
                Value<String> payload = const Value.absent(),
                Value<DateTime> expiresAt = const Value.absent(),
                Value<DateTime> cachedAt = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => CachedPlansCompanion(
                planId: planId,
                payload: payload,
                expiresAt: expiresAt,
                cachedAt: cachedAt,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String planId,
                required String payload,
                required DateTime expiresAt,
                required DateTime cachedAt,
                Value<int> rowid = const Value.absent(),
              }) => CachedPlansCompanion.insert(
                planId: planId,
                payload: payload,
                expiresAt: expiresAt,
                cachedAt: cachedAt,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map((e) => (e.readTable(table), BaseReferences(db, table, e)))
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$CachedPlansTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $CachedPlansTable,
      CachedPlan,
      $$CachedPlansTableFilterComposer,
      $$CachedPlansTableOrderingComposer,
      $$CachedPlansTableAnnotationComposer,
      $$CachedPlansTableCreateCompanionBuilder,
      $$CachedPlansTableUpdateCompanionBuilder,
      (
        CachedPlan,
        BaseReferences<_$AppDatabase, $CachedPlansTable, CachedPlan>,
      ),
      CachedPlan,
      PrefetchHooks Function()
    >;
typedef $$PendingReviewsTableCreateCompanionBuilder =
    PendingReviewsCompanion Function({
      Value<int> id,
      required String handHash,
      required String payload,
      Value<int> attempts,
      required DateTime createdAt,
    });
typedef $$PendingReviewsTableUpdateCompanionBuilder =
    PendingReviewsCompanion Function({
      Value<int> id,
      Value<String> handHash,
      Value<String> payload,
      Value<int> attempts,
      Value<DateTime> createdAt,
    });

class $$PendingReviewsTableFilterComposer
    extends Composer<_$AppDatabase, $PendingReviewsTable> {
  $$PendingReviewsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<int> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get handHash => $composableBuilder(
    column: $table.handHash,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get attempts => $composableBuilder(
    column: $table.attempts,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<DateTime> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnFilters(column),
  );
}

class $$PendingReviewsTableOrderingComposer
    extends Composer<_$AppDatabase, $PendingReviewsTable> {
  $$PendingReviewsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<int> get id => $composableBuilder(
    column: $table.id,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get handHash => $composableBuilder(
    column: $table.handHash,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get payload => $composableBuilder(
    column: $table.payload,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get attempts => $composableBuilder(
    column: $table.attempts,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<DateTime> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$PendingReviewsTableAnnotationComposer
    extends Composer<_$AppDatabase, $PendingReviewsTable> {
  $$PendingReviewsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<int> get id =>
      $composableBuilder(column: $table.id, builder: (column) => column);

  GeneratedColumn<String> get handHash =>
      $composableBuilder(column: $table.handHash, builder: (column) => column);

  GeneratedColumn<String> get payload =>
      $composableBuilder(column: $table.payload, builder: (column) => column);

  GeneratedColumn<int> get attempts =>
      $composableBuilder(column: $table.attempts, builder: (column) => column);

  GeneratedColumn<DateTime> get createdAt =>
      $composableBuilder(column: $table.createdAt, builder: (column) => column);
}

class $$PendingReviewsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $PendingReviewsTable,
          PendingReview,
          $$PendingReviewsTableFilterComposer,
          $$PendingReviewsTableOrderingComposer,
          $$PendingReviewsTableAnnotationComposer,
          $$PendingReviewsTableCreateCompanionBuilder,
          $$PendingReviewsTableUpdateCompanionBuilder,
          (
            PendingReview,
            BaseReferences<_$AppDatabase, $PendingReviewsTable, PendingReview>,
          ),
          PendingReview,
          PrefetchHooks Function()
        > {
  $$PendingReviewsTableTableManager(
    _$AppDatabase db,
    $PendingReviewsTable table,
  ) : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$PendingReviewsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$PendingReviewsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$PendingReviewsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<int> id = const Value.absent(),
                Value<String> handHash = const Value.absent(),
                Value<String> payload = const Value.absent(),
                Value<int> attempts = const Value.absent(),
                Value<DateTime> createdAt = const Value.absent(),
              }) => PendingReviewsCompanion(
                id: id,
                handHash: handHash,
                payload: payload,
                attempts: attempts,
                createdAt: createdAt,
              ),
          createCompanionCallback:
              ({
                Value<int> id = const Value.absent(),
                required String handHash,
                required String payload,
                Value<int> attempts = const Value.absent(),
                required DateTime createdAt,
              }) => PendingReviewsCompanion.insert(
                id: id,
                handHash: handHash,
                payload: payload,
                attempts: attempts,
                createdAt: createdAt,
              ),
          withReferenceMapper: (p0) => p0
              .map((e) => (e.readTable(table), BaseReferences(db, table, e)))
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$PendingReviewsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $PendingReviewsTable,
      PendingReview,
      $$PendingReviewsTableFilterComposer,
      $$PendingReviewsTableOrderingComposer,
      $$PendingReviewsTableAnnotationComposer,
      $$PendingReviewsTableCreateCompanionBuilder,
      $$PendingReviewsTableUpdateCompanionBuilder,
      (
        PendingReview,
        BaseReferences<_$AppDatabase, $PendingReviewsTable, PendingReview>,
      ),
      PendingReview,
      PrefetchHooks Function()
    >;

class $AppDatabaseManager {
  final _$AppDatabase _db;
  $AppDatabaseManager(this._db);
  $$LocalHandsTableTableManager get localHands =>
      $$LocalHandsTableTableManager(_db, _db.localHands);
  $$CachedPlansTableTableManager get cachedPlans =>
      $$CachedPlansTableTableManager(_db, _db.cachedPlans);
  $$PendingReviewsTableTableManager get pendingReviews =>
      $$PendingReviewsTableTableManager(_db, _db.pendingReviews);
}
