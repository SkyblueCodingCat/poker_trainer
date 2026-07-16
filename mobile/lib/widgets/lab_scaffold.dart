import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:flutter/services.dart';

import '../app.dart';
import '../core/cloud_sync.dart';
import '../core/build_flags.dart';
import '../core/providers.dart';

class LabScaffold extends ConsumerWidget {
  const LabScaffold({
    super.key,
    required this.index,
    required this.body,
    this.title,
  });

  final int index;
  final Widget body;
  final String? title;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cloud = ref.watch(cloudStatusProvider);
    final pending = ref
        .watch(pendingReviewCountProvider)
        .when(data: (value) => value, error: (_, _) => 0, loading: () => 0);
    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: false,
        backgroundColor: labBlack.withValues(alpha: .96),
        surfaceTintColor: Colors.transparent,
        titleSpacing: 20,
        title: Row(
          children: [
            Container(
              width: 34,
              height: 34,
              alignment: Alignment.center,
              color: labAcid,
              child: const Text(
                'P♠',
                style: TextStyle(
                  color: labBlack,
                  fontWeight: FontWeight.w900,
                  fontSize: 15,
                ),
              ),
            ),
            const SizedBox(width: 10),
            Text(
              title ?? 'POKER TRAINER',
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w900,
                letterSpacing: 1.7,
              ),
            ),
          ],
        ),
        actions: [
          if (purchasesEnabled)
            TextButton(
              onPressed: () => context.push('/pro'),
              child: const Text(
                'PRO  \$9.99',
                style: TextStyle(
                  color: labAcid,
                  fontFamily: 'monospace',
                  fontSize: 10,
                ),
              ),
            )
          else
            TextButton(
              onPressed: () => _showInternalIdentity(context, ref),
              child: const Text(
                'INTERNAL',
                style: TextStyle(
                  color: labMuted,
                  fontFamily: 'monospace',
                  fontSize: 8,
                  letterSpacing: 1.1,
                ),
              ),
            ),
          const SizedBox(width: 8),
        ],
      ),
      body: Column(
        children: [
          _CloudRail(
            status: cloud,
            pending: pending,
            onRetry: pending == 0 || cloud.syncing
                ? null
                : () async {
                    await ref
                        .read(cloudSyncServiceProvider)
                        .retryPending(force: true);
                    ref.invalidate(dashboardProvider);
                  },
          ),
          Expanded(child: body),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: index,
        backgroundColor: labBlack,
        indicatorColor: labAcid.withValues(alpha: .14),
        onDestinationSelected: (next) {
          if (next == 0) context.go('/');
          if (next == 1) context.go('/train');
          if (next == 2) context.go('/report');
        },
        destinations: const [
          NavigationDestination(icon: Icon(Icons.radar), label: 'Dashboard'),
          NavigationDestination(
            icon: Icon(Icons.grid_view_rounded),
            label: 'Train',
          ),
          NavigationDestination(icon: Icon(Icons.auto_graph), label: 'Report'),
        ],
      ),
    );
  }
}

Future<void> _showInternalIdentity(BuildContext context, WidgetRef ref) async {
  final installationId = ref.read(installationIdProvider);
  final apiUrl = ref.read(apiEnvironmentProvider).baseUrl;
  await showDialog<void>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: const Text('INTERNAL CLOUD ACCESS'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Grant this installation on the server CLI. This ID is not a model key and cannot unlock another device.',
          ),
          const SizedBox(height: 16),
          const Text('INSTALLATION ID', style: TextStyle(color: labAcid)),
          const SizedBox(height: 6),
          SelectableText(
            installationId,
            style: const TextStyle(fontFamily: 'monospace', fontSize: 11),
          ),
          const SizedBox(height: 16),
          const Text('CLOUD ENDPOINT', style: TextStyle(color: labAcid)),
          const SizedBox(height: 6),
          SelectableText(
            apiUrl,
            style: const TextStyle(fontFamily: 'monospace', fontSize: 11),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: installationId));
            if (dialogContext.mounted) Navigator.of(dialogContext).pop();
            if (context.mounted) {
              ScaffoldMessenger.of(context)
                ..hideCurrentSnackBar()
                ..showSnackBar(
                  const SnackBar(content: Text('Installation ID copied.')),
                );
            }
          },
          child: const Text('COPY ID'),
        ),
        FilledButton(
          onPressed: () => Navigator.of(dialogContext).pop(),
          child: const Text('DONE'),
        ),
      ],
    ),
  );
}

class _CloudRail extends StatelessWidget {
  const _CloudRail({
    required this.status,
    required this.pending,
    required this.onRetry,
  });

  final CloudStatus status;
  final int pending;
  final Future<void> Function()? onRetry;

  @override
  Widget build(BuildContext context) {
    final cloudLabel = switch (status.mode) {
      CloudMode.checking => 'CLOUD CHECKING',
      CloudMode.online => 'CLOUD READY',
      CloudMode.offline => 'OFFLINE',
      CloudMode.blocked => 'CLOUD LIMITED',
    };
    final cloudColor = switch (status.mode) {
      CloudMode.online => labAcid,
      CloudMode.checking => labMuted,
      CloudMode.offline => const Color(0xFFFFA76C),
      CloudMode.blocked => const Color(0xFFFFD36C),
    };
    return Semantics(
      container: true,
      label:
          'Local engine available. $cloudLabel. ${pending == 0 ? 'No queued reviews.' : '$pending reviews queued.'}',
      child: Container(
        height: 36,
        padding: const EdgeInsets.only(left: 16, right: 8),
        decoration: const BoxDecoration(
          color: Color(0xFF0E1312),
          border: Border(bottom: BorderSide(color: labLine)),
        ),
        child: Row(
          children: [
            const _RailChip(label: 'LOCAL', color: labAcid),
            const SizedBox(width: 8),
            _RailChip(label: cloudLabel, color: cloudColor),
            const Spacer(),
            if (pending > 0)
              TextButton.icon(
                onPressed: onRetry,
                icon: status.syncing
                    ? const SizedBox(
                        width: 11,
                        height: 11,
                        child: CircularProgressIndicator(strokeWidth: 1.5),
                      )
                    : const Icon(Icons.sync, size: 14),
                label: Text('$pending QUEUED'),
                style: TextButton.styleFrom(
                  foregroundColor: labText,
                  textStyle: const TextStyle(
                    fontFamily: 'monospace',
                    fontSize: 8,
                    fontWeight: FontWeight.w800,
                    letterSpacing: .8,
                  ),
                ),
              )
            else
              const Text(
                'QUEUE 0',
                style: TextStyle(
                  color: labMuted,
                  fontFamily: 'monospace',
                  fontSize: 8,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _RailChip extends StatelessWidget {
  const _RailChip({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Container(
        width: 5,
        height: 5,
        decoration: BoxDecoration(color: color, shape: BoxShape.circle),
      ),
      const SizedBox(width: 5),
      Text(
        label,
        style: TextStyle(
          color: color,
          fontFamily: 'monospace',
          fontSize: 8,
          fontWeight: FontWeight.w900,
          letterSpacing: .8,
        ),
      ),
    ],
  );
}
