import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app.dart';
import 'core/app_database.dart';
import 'core/api_environment.dart';
import 'core/providers.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  late final ApiEnvironment apiEnvironment;
  try {
    apiEnvironment = ApiEnvironment.fromBuild();
  } on ApiConfigurationException catch (error) {
    runApp(ConfigurationFailureApp(message: error.publicMessage));
    return;
  }
  final preferences = await SharedPreferences.getInstance();
  try {
    await ensureStableInstallationId(preferences);
  } catch (_) {
    runApp(
      const ConfigurationFailureApp(
        message:
            'Local training storage could not be initialized. Clear space and restart this internal build.',
      ),
    );
    return;
  }
  final database = AppDatabase();
  runApp(
    ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(preferences),
        databaseProvider.overrideWithValue(database),
        apiEnvironmentProvider.overrideWithValue(apiEnvironment),
      ],
      child: const CloudRecoveryHost(child: PokerTrainerApp()),
    ),
  );
}
