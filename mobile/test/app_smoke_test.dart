import 'package:drift/native.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:poker_trainer_ai/core/api_environment.dart';
import 'package:poker_trainer_ai/core/app_database.dart';
import 'package:poker_trainer_ai/core/providers.dart';
import 'package:poker_trainer_ai/widgets/lab_scaffold.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets(
    'internal shell exposes local/cloud state and copyable identity',
    (tester) async {
      SharedPreferences.setMockInitialValues({
        'installation_id': 'mobile-widget-installation-0001',
      });
      final preferences = await SharedPreferences.getInstance();
      final database = AppDatabase(NativeDatabase.memory());
      addTearDown(database.close);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(preferences),
            databaseProvider.overrideWithValue(database),
            apiEnvironmentProvider.overrideWithValue(
              const ApiEnvironment(
                baseUrl: 'https://mobile.example.test',
                release: true,
              ),
            ),
          ],
          child: const MaterialApp(
            home: LabScaffold(
              index: 0,
              body: Center(child: Text('LOCAL TABLE READY')),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('LOCAL'), findsOneWidget);
      expect(find.text('CLOUD CHECKING'), findsOneWidget);
      expect(find.text('QUEUE 0'), findsOneWidget);
      expect(find.text('INTERNAL'), findsOneWidget);

      await tester.tap(find.text('INTERNAL'));
      await tester.pumpAndSettle();
      expect(find.text('INTERNAL CLOUD ACCESS'), findsOneWidget);
      expect(find.text('mobile-widget-installation-0001'), findsOneWidget);
      expect(find.text('https://mobile.example.test'), findsOneWidget);
      expect(find.text('COPY ID'), findsOneWidget);
    },
  );
}
