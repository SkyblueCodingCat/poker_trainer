import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'features/dashboard/dashboard_screen.dart';
import 'features/report/report_screen.dart';
import 'features/subscription/subscription_screen.dart';
import 'features/training/training_screen.dart';
import 'core/providers.dart';

const labBlack = Color(0xFF0B0E0E);
const labPanel = Color(0xFF121817);
const labLine = Color(0xFF303633);
const labAcid = Color(0xFFE7FF4F);
const labText = Color(0xFFF0F2EB);
const labMuted = Color(0xFF8E9893);

final routerProvider = Provider<GoRouter>(
  (ref) => GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => const DashboardScreen()),
      GoRoute(
        path: '/train',
        builder: (_, state) => TrainingScreen(
          baseline: state.uri.queryParameters['mode'] == 'baseline',
        ),
      ),
      GoRoute(path: '/report', builder: (_, _) => const ReportScreen()),
      GoRoute(path: '/pro', builder: (_, _) => const SubscriptionScreen()),
    ],
  ),
);

class PokerTrainerApp extends ConsumerWidget {
  const PokerTrainerApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(
      title: 'Poker Trainer AI',
      debugShowCheckedModeBanner: false,
      routerConfig: ref.watch(routerProvider),
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: labBlack,
        colorScheme: const ColorScheme.dark(
          primary: labAcid,
          surface: labPanel,
          onPrimary: labBlack,
        ),
        fontFamily: 'Avenir',
        textTheme: const TextTheme(
          displayLarge: TextStyle(
            fontFamily: 'Georgia',
            fontSize: 58,
            height: .92,
            letterSpacing: -2.5,
            color: labText,
          ),
          headlineLarge: TextStyle(
            fontFamily: 'Georgia',
            fontSize: 34,
            height: 1,
            color: labText,
          ),
          titleMedium: TextStyle(
            fontWeight: FontWeight.w800,
            letterSpacing: 1.4,
            color: labText,
          ),
          bodyMedium: TextStyle(height: 1.55, color: labMuted),
          labelSmall: TextStyle(
            fontFamily: 'monospace',
            fontSize: 10,
            letterSpacing: 1.5,
            color: labMuted,
          ),
        ),
        dividerColor: labLine,
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: labAcid,
            foregroundColor: labBlack,
            shape: const RoundedRectangleBorder(),
            minimumSize: const Size.fromHeight(52),
            textStyle: const TextStyle(
              fontFamily: 'monospace',
              fontSize: 11,
              fontWeight: FontWeight.w900,
              letterSpacing: 1.2,
            ),
          ),
        ),
      ),
    );
  }
}

class CloudRecoveryHost extends ConsumerStatefulWidget {
  const CloudRecoveryHost({super.key, required this.child});

  final Widget child;

  @override
  ConsumerState<CloudRecoveryHost> createState() => _CloudRecoveryHostState();
}

class _CloudRecoveryHostState extends ConsumerState<CloudRecoveryHost>
    with WidgetsBindingObserver {
  Timer? _retryTimer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) => _retry());
    _retryTimer = Timer.periodic(const Duration(seconds: 45), (_) => _retry());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _retry(force: true);
  }

  Future<void> _retry({bool force = false}) async {
    if (!mounted) return;
    final pending = await ref.read(databaseProvider).pendingReviewCount();
    final cloud = ref.read(cloudSyncServiceProvider);
    if (pending == 0) {
      await cloud.probe();
      return;
    }
    await cloud.retryPending(force: force);
  }

  @override
  void dispose() {
    _retryTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.child;
}

class ConfigurationFailureApp extends StatelessWidget {
  const ConfigurationFailureApp({super.key, required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    theme: ThemeData.dark(useMaterial3: true),
    home: Scaffold(
      backgroundColor: labBlack,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                color: labAcid,
                child: const Text(
                  'P♠  INTERNAL BUILD',
                  style: TextStyle(
                    color: labBlack,
                    fontWeight: FontWeight.w900,
                    letterSpacing: 1.4,
                  ),
                ),
              ),
              const Spacer(),
              const Text(
                'CLOUD CONFIGURATION REQUIRED',
                style: TextStyle(
                  color: labAcid,
                  fontFamily: 'monospace',
                  fontWeight: FontWeight.w900,
                  letterSpacing: 1.5,
                ),
              ),
              const SizedBox(height: 18),
              Text(message, style: const TextStyle(fontSize: 18, height: 1.5)),
              const SizedBox(height: 18),
              const Text(
                'No model key belongs in the APK. Rebuild with an authorized HTTPS API_BASE_URL.',
                style: TextStyle(color: labMuted, height: 1.5),
              ),
              const Spacer(),
            ],
          ),
        ),
      ),
    ),
  );
}
