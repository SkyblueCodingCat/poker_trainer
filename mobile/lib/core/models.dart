class LeakScore {
  const LeakScore({
    required this.id,
    required this.name,
    required this.opportunities,
    required this.errors,
    required this.severity,
    required this.confidence,
  });

  factory LeakScore.fromJson(Map<String, dynamic> json) => LeakScore(
    id: json['leak_id'] as String,
    name: json['name'] as String,
    opportunities: (json['opportunity_count'] as num?)?.toInt() ?? 0,
    errors: (json['error_count'] as num?)?.toInt() ?? 0,
    severity: (json['severity'] as num?)?.toInt() ?? 0,
    confidence: (json['confidence'] as num?)?.toDouble() ?? 0,
  );

  final String id;
  final String name;
  final int opportunities;
  final int errors;
  final int severity;
  final double confidence;
}

class DrillScenario {
  const DrillScenario({
    required this.id,
    required this.templateId,
    required this.day,
    required this.title,
    required this.focus,
    required this.minutes,
    this.stackBb = 150,
  });

  factory DrillScenario.fromJson(Map<String, dynamic> json) => DrillScenario(
    id: json['scenario_id'] as String,
    templateId: json['template_id'] as String,
    day: (json['day'] as num).toInt(),
    title: json['title'] as String,
    focus: json['feedback_focus'] as String,
    minutes: (json['estimated_minutes'] as num).toInt(),
    stackBb:
        ((json['game_config'] as Map?)?['stack_bb'] as num?)?.toInt() ?? 150,
  );

  final String id;
  final String templateId;
  final int day;
  final String title;
  final String focus;
  final int minutes;
  final int stackBb;
}

class TrainingPlan {
  const TrainingPlan({
    required this.id,
    required this.expiresAt,
    required this.drills,
  });

  factory TrainingPlan.fromJson(Map<String, dynamic> json) => TrainingPlan(
    id: json['plan_id'] as String,
    expiresAt: DateTime.parse(json['expires_at'] as String),
    drills: (json['drills'] as List<dynamic>? ?? const [])
        .map(
          (item) =>
              DrillScenario.fromJson(Map<String, dynamic>.from(item as Map)),
        )
        .toList(),
  );

  final String id;
  final DateTime expiresAt;
  final List<DrillScenario> drills;
}

class Entitlement {
  const Entitlement({
    required this.tier,
    required this.reviewsLeft,
    required this.plansLeft,
  });

  factory Entitlement.fromJson(Map<String, dynamic> json) => Entitlement(
    tier: json['tier'] as String? ?? 'free',
    reviewsLeft: (json['deep_reviews_remaining'] as num?)?.toInt() ?? 3,
    plansLeft: (json['director_plans_remaining'] as num?)?.toInt() ?? 1,
  );

  final String tier;
  final int reviewsLeft;
  final int plansLeft;

  static const unknown = Entitlement(
    tier: 'unknown',
    reviewsLeft: -1,
    plansLeft: -1,
  );
}

class DashboardData {
  const DashboardData({
    required this.sampleSize,
    required this.baselineTarget,
    required this.leaks,
    required this.entitlement,
    required this.profile,
    this.plan,
    this.offline = false,
  });

  factory DashboardData.fromJson(Map<String, dynamic> json) {
    final profile = Map<String, dynamic>.from(json['profile'] as Map);
    return DashboardData(
      sampleSize: (profile['sample_size'] as num?)?.toInt() ?? 0,
      baselineTarget: (profile['baseline_target'] as num?)?.toInt() ?? 30,
      leaks: (profile['leak_scores'] as List<dynamic>? ?? const [])
          .map(
            (item) =>
                LeakScore.fromJson(Map<String, dynamic>.from(item as Map)),
          )
          .toList(),
      plan: json['plan'] == null
          ? null
          : TrainingPlan.fromJson(
              Map<String, dynamic>.from(json['plan'] as Map),
            ),
      entitlement: Entitlement.fromJson(
        Map<String, dynamic>.from(json['entitlement'] as Map? ?? const {}),
      ),
      profile: profile,
    );
  }

  final int sampleSize;
  final int baselineTarget;
  final List<LeakScore> leaks;
  final TrainingPlan? plan;
  final Entitlement entitlement;
  final Map<String, dynamic> profile;
  final bool offline;

  factory DashboardData.local({
    required Map<String, dynamic> profile,
    required Entitlement entitlement,
    TrainingPlan? plan,
  }) => DashboardData(
    sampleSize: (profile['sample_size'] as num?)?.toInt() ?? 0,
    baselineTarget: (profile['baseline_target'] as num?)?.toInt() ?? 30,
    leaks: _leaksFromProfile(profile),
    entitlement: entitlement,
    profile: profile,
    plan: plan,
    offline: true,
  );

  DashboardData withLocalProfile(Map<String, dynamic> localProfile) {
    final localSample = (localProfile['sample_size'] as num?)?.toInt() ?? 0;
    if (localSample == 0) return this;
    return DashboardData(
      sampleSize: localSample,
      baselineTarget:
          (localProfile['baseline_target'] as num?)?.toInt() ?? baselineTarget,
      leaks: _leaksFromProfile(localProfile),
      entitlement: entitlement,
      profile: localProfile,
      plan: plan,
      offline: offline,
    );
  }

  DashboardData withPlanFallback(TrainingPlan? cachedPlan) {
    if (plan != null || cachedPlan == null) return this;
    return DashboardData(
      sampleSize: sampleSize,
      baselineTarget: baselineTarget,
      leaks: leaks,
      entitlement: entitlement,
      profile: profile,
      plan: cachedPlan,
      offline: offline,
    );
  }

  LeakScore? get primaryLeak =>
      leaks.where((leak) => leak.errors > 0).firstOrNull;
}

List<LeakScore> _leaksFromProfile(Map<String, dynamic> profile) =>
    (profile['leak_scores'] as List<dynamic>? ?? const [])
        .whereType<Map>()
        .map((item) => LeakScore.fromJson(Map<String, dynamic>.from(item)))
        .toList(growable: false);

extension FirstOrNull<T> on Iterable<T> {
  T? get firstOrNull => isEmpty ? null : first;
}
