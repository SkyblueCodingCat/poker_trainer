import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app.dart';
import '../../core/providers.dart';
import '../../widgets/lab_scaffold.dart';

class ReportScreen extends ConsumerWidget {
  const ReportScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dashboard = ref.watch(dashboardProvider);
    final vault = ref.watch(localVaultProvider).value;
    return LabScaffold(
      index: 2,
      title: 'WEEKLY REPORT',
      body: dashboard.when(
        loading: () =>
            const Center(child: CircularProgressIndicator(color: labAcid)),
        error: (_, _) => const Center(
          child: Padding(
            padding: EdgeInsets.all(28),
            child: Text(
              'The cloud report is unavailable. Your local hands remain saved.',
              textAlign: TextAlign.center,
            ),
          ),
        ),
        data: (data) => ListView(
          padding: const EdgeInsets.fromLTRB(20, 28, 20, 32),
          children: [
            const Text(
              'WEEKLY REVIEW / PRIVATE',
              style: TextStyle(
                color: labAcid,
                fontFamily: 'monospace',
                fontSize: 9,
                letterSpacing: 1.4,
              ),
            ),
            const SizedBox(height: 15),
            Text(
              'Your decision\nprofile',
              style: Theme.of(context).textTheme.displayLarge,
            ),
            const SizedBox(height: 15),
            const Text(
              'Confidence grows with observed opportunities, not wins or losses.',
            ),
            const SizedBox(height: 30),
            if (vault?.latestReview != null) ...[
              _LatestReview(review: vault!.latestReview!),
              const SizedBox(height: 24),
            ],
            if (data.leaks.isEmpty)
              Container(
                padding: const EdgeInsets.all(24),
                decoration: BoxDecoration(border: Border.all(color: labLine)),
                child: const Text(
                  'Complete local baseline hands to build the mobile profile. Five preflop signals are scored in this internal candidate; richer postflop categories remain unscored.',
                ),
              )
            else
              for (var index = 0; index < data.leaks.length; index++)
                Container(
                  padding: const EdgeInsets.symmetric(vertical: 17),
                  decoration: const BoxDecoration(
                    border: Border(bottom: BorderSide(color: labLine)),
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: 34,
                        child: Text(
                          '${index + 1}'.padLeft(2, '0'),
                          style: const TextStyle(
                            color: labAcid,
                            fontFamily: 'monospace',
                            fontSize: 9,
                          ),
                        ),
                      ),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              data.leaks[index].name,
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                color: labText,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '${data.leaks[index].errors} flags / ${data.leaks[index].opportunities} opportunities',
                              style: const TextStyle(fontSize: 10),
                            ),
                          ],
                        ),
                      ),
                      Text(
                        '${data.leaks[index].severity}',
                        style: const TextStyle(
                          fontFamily: 'Georgia',
                          fontSize: 28,
                        ),
                      ),
                    ],
                  ),
                ),
          ],
        ),
      ),
    );
  }
}

class _LatestReview extends StatelessWidget {
  const _LatestReview({required this.review});

  final Map<String, dynamic> review;

  @override
  Widget build(BuildContext context) {
    final lines = [
      review['verdict'],
      review['explanation'],
      review['recommendation'],
    ].whereType<String>().where((line) => line.trim().isNotEmpty).toList();
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: labPanel,
        border: Border.all(color: labLine),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'LATEST DEEP REVIEW · SAVED LOCAL',
            style: TextStyle(
              color: labAcid,
              fontFamily: 'monospace',
              fontSize: 9,
              letterSpacing: 1.2,
            ),
          ),
          const SizedBox(height: 12),
          Text(
            lines.isEmpty
                ? 'The review is saved, but this server response has no display summary.'
                : lines.join(' — '),
          ),
        ],
      ),
    );
  }
}
