import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../app.dart';
import '../../core/api_client.dart';
import '../../core/models.dart';
import '../../core/providers.dart';
import '../../widgets/lab_scaffold.dart';

class DashboardScreen extends ConsumerWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(dashboardProvider);
    return LabScaffold(
      index: 0,
      body: RefreshIndicator(
        onRefresh: () async => ref.refresh(dashboardProvider.future),
        child: data.when(
          loading: () =>
              const Center(child: CircularProgressIndicator(color: labAcid)),
          error: (error, _) =>
              _ErrorState(retry: () => ref.invalidate(dashboardProvider)),
          data: (dashboard) => _DashboardBody(data: dashboard),
        ),
      ),
    );
  }
}

class _DashboardBody extends ConsumerStatefulWidget {
  const _DashboardBody({required this.data});
  final DashboardData data;

  @override
  ConsumerState<_DashboardBody> createState() => _DashboardBodyState();
}

class _DashboardBodyState extends ConsumerState<_DashboardBody> {
  bool buildingPlan = false;
  bool planQuotaBlocked = false;

  @override
  Widget build(BuildContext context) {
    final data = widget.data;
    final leak = data.primaryLeak;
    final drill = data.plan?.drills.firstOrNull;
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 28, 20, 32),
      children: [
        Row(
          children: [
            const Text(
              'PERSONAL TRAINING LOG / TODAY',
              style: TextStyle(
                fontFamily: 'monospace',
                color: labMuted,
                fontSize: 9,
                letterSpacing: 1.5,
              ),
            ),
            const Spacer(),
            if (data.offline) const _Chip(label: 'OFFLINE'),
          ],
        ),
        const SizedBox(height: 17),
        Text(
          'Find the leak.\n',
          style: Theme.of(context).textTheme.displayLarge,
        ),
        Transform.translate(
          offset: const Offset(0, -16),
          child: Text(
            'Train the decision.',
            style: Theme.of(context).textTheme.displayLarge?.copyWith(
              color: labAcid,
              fontStyle: FontStyle.italic,
            ),
          ),
        ),
        const Text(
          'A private 8-max live cash lab that watches decision patterns—not short-term results.',
        ),
        const SizedBox(height: 30),
        _BaselineProgress(
          current: data.sampleSize,
          target: data.baselineTarget,
        ),
        const SizedBox(height: 18),
        _SignalCard(
          index: '01',
          kicker: 'NEXT SIGNAL',
          title: leak?.name ?? 'Build your baseline',
          body: leak == null
              ? 'Play 30 hands so the coach can separate costly patterns from one-off mistakes.'
              : '${leak.errors} flags across ${leak.opportunities} observed decisions · ${_confidence(leak.confidence)} confidence',
          trailing: leak == null
              ? null
              : '${leak.severity.toString().padLeft(2, '0')}/100',
          button: 'START 8-MAX BASELINE',
          onPressed: () => context.go('/train?mode=baseline'),
        ),
        const SizedBox(height: 12),
        _SignalCard(
          index: '02',
          kicker: "TODAY'S WORK",
          title: drill?.title ?? 'No plan assigned',
          body:
              drill?.focus ??
              'Generate a seven-day plan from the decisions already on file.',
          trailing: drill == null ? 'D0' : 'D${drill.day}',
          button: buildingPlan
              ? 'BUILDING PLAN…'
              : drill != null
              ? "START TODAY'S DRILL"
              : data.entitlement.plansLeft == 0 || planQuotaBlocked
              ? 'PLAN LIMIT REACHED'
              : 'BUILD MY PLAN',
          onPressed:
              buildingPlan ||
                  (drill == null &&
                      (data.entitlement.plansLeft == 0 || planQuotaBlocked))
              ? null
              : () async {
                  if (drill != null) {
                    ref.read(activeDrillProvider.notifier).select(drill);
                    if (context.mounted) context.go('/train');
                    return;
                  }
                  setState(() => buildingPlan = true);
                  try {
                    final plan = await ref
                        .read(apiClientProvider)
                        .createPlan(data.profile);
                    await ref.read(databaseProvider).cachePlan(plan);
                    ref
                        .read(cloudSyncServiceProvider)
                        .markOnline('Plan saved locally');
                    ref.invalidate(dashboardProvider);
                  } on ApiFailure catch (failure) {
                    ref.read(cloudSyncServiceProvider).markFailure(failure);
                    if (failure.kind == ApiFailureKind.quota && mounted) {
                      setState(() => planQuotaBlocked = true);
                    }
                    if (context.mounted) {
                      _safeNotice(context, failure.publicMessage);
                    }
                  } catch (_) {
                    if (context.mounted) {
                      _safeNotice(
                        context,
                        'The plan could not be saved. Local training remains available.',
                      );
                    }
                  } finally {
                    if (mounted) setState(() => buildingPlan = false);
                  }
                },
        ),
        if (data.profile['source'] == 'mobile-local-profile-v1') ...[
          const SizedBox(height: 12),
          const _LocalProfileBoundary(),
        ],
        const SizedBox(height: 12),
        _ProofCard(data: data),
      ],
    );
  }
}

String _confidence(double confidence) => confidence >= .75
    ? 'high'
    : confidence >= .4
    ? 'building'
    : 'early';

class _BaselineProgress extends StatelessWidget {
  const _BaselineProgress({required this.current, required this.target});
  final int current;
  final int target;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(border: Border.all(color: labLine)),
    child: Row(
      children: [
        SizedBox(
          width: 62,
          height: 62,
          child: CircularProgressIndicator(
            value: (current / target).clamp(0, 1),
            color: labAcid,
            backgroundColor: labLine,
            strokeWidth: 5,
          ),
        ),
        const SizedBox(width: 18),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$current / $target HANDS',
              style: const TextStyle(
                fontFamily: 'monospace',
                fontWeight: FontWeight.w900,
                letterSpacing: 1,
              ),
            ),
            const SizedBox(height: 5),
            const Text(
              'BASELINE PROGRESS',
              style: TextStyle(
                color: labAcid,
                fontFamily: 'monospace',
                fontSize: 9,
                letterSpacing: 1.3,
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

class _SignalCard extends StatelessWidget {
  const _SignalCard({
    required this.index,
    required this.kicker,
    required this.title,
    required this.body,
    required this.button,
    required this.onPressed,
    this.trailing,
  });
  final String index;
  final String kicker;
  final String title;
  final String body;
  final String button;
  final String? trailing;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(22),
    decoration: BoxDecoration(
      color: labPanel,
      border: Border.all(color: labLine),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Text(
              index,
              style: const TextStyle(
                color: labAcid,
                fontFamily: 'monospace',
                fontSize: 10,
              ),
            ),
            const SizedBox(width: 10),
            Text(kicker, style: Theme.of(context).textTheme.labelSmall),
            const Spacer(),
            if (trailing != null)
              Text(
                trailing!,
                style: const TextStyle(
                  fontFamily: 'Georgia',
                  fontSize: 29,
                  color: labText,
                ),
              ),
          ],
        ),
        const SizedBox(height: 30),
        Text(title, style: Theme.of(context).textTheme.headlineLarge),
        const SizedBox(height: 10),
        Text(body),
        const SizedBox(height: 28),
        FilledButton(onPressed: onPressed, child: Text(button)),
      ],
    ),
  );
}

class _ProofCard extends ConsumerWidget {
  const _ProofCard({required this.data});
  final DashboardData data;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final vault = ref.watch(localVaultProvider).value;
    final reviews = data.entitlement.reviewsLeft < 0
        ? '—'
        : '${data.entitlement.reviewsLeft}';
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(border: Border.all(color: labLine)),
      child: Column(
        children: [
          const Align(
            alignment: Alignment.centerLeft,
            child: Text(
              '03   PROOF OF WORK',
              style: TextStyle(
                fontFamily: 'monospace',
                color: labMuted,
                fontSize: 10,
                letterSpacing: 1.4,
              ),
            ),
          ),
          const SizedBox(height: 20),
          _ProofRow(label: 'DECISIONS LOGGED', value: '${data.sampleSize}'),
          const _ProofRow(label: 'LEAKS TRACKED', value: '12'),
          _ProofRow(label: 'DEEP REVIEWS LEFT', value: reviews),
          _ProofRow(
            label: 'REVIEWS SAVED LOCAL',
            value: '${vault?.reviewedHands ?? 0}',
          ),
          _ProofRow(
            label: 'REVIEW QUEUE',
            value: '${vault?.pendingReviews ?? 0}',
          ),
        ],
      ),
    );
  }
}

class _LocalProfileBoundary extends StatelessWidget {
  const _LocalProfileBoundary();

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: labAcid.withValues(alpha: .045),
      border: Border.all(color: labLine),
    ),
    child: const Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.science_outlined, color: labAcid, size: 18),
        SizedBox(width: 11),
        Expanded(
          child: Text(
            'LOCAL PROFILE V1 · Five explainable preflop signals are scored from saved decisions. The other seven leak categories remain unscored until richer local facts are available.',
            style: TextStyle(
              color: labMuted,
              fontFamily: 'monospace',
              fontSize: 9,
              height: 1.55,
            ),
          ),
        ),
      ],
    ),
  );
}

class _ProofRow extends StatelessWidget {
  const _ProofRow({required this.label, required this.value});
  final String label;
  final String value;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(vertical: 13),
    decoration: const BoxDecoration(
      border: Border(top: BorderSide(color: labLine)),
    ),
    child: Row(
      children: [
        Text(label, style: Theme.of(context).textTheme.labelSmall),
        const Spacer(),
        Text(
          value,
          style: const TextStyle(
            fontFamily: 'monospace',
            fontWeight: FontWeight.w900,
          ),
        ),
      ],
    ),
  );
}

class _Chip extends StatelessWidget {
  const _Chip({required this.label});
  final String label;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
    decoration: BoxDecoration(border: Border.all(color: labLine)),
    child: Text(label, style: Theme.of(context).textTheme.labelSmall),
  );
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.retry});
  final VoidCallback retry;
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(32),
    children: [
      const Icon(Icons.cloud_off, size: 42, color: labMuted),
      const SizedBox(height: 20),
      const Text('Training cloud unavailable', textAlign: TextAlign.center),
      const SizedBox(height: 10),
      const Text(
        'Your local hands are safe. Retry the cloud connection when ready.',
        textAlign: TextAlign.center,
      ),
      const SizedBox(height: 20),
      FilledButton(onPressed: retry, child: const Text('RETRY')),
    ],
  );
}

void _safeNotice(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}
