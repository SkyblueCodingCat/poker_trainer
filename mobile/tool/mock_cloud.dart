import 'dart:convert';
import 'dart:io';

Future<void> main() async {
  final server = await HttpServer.bind(InternetAddress.anyIPv4, 8765);
  Map<String, dynamic>? savedPlan;
  stdout.writeln('Mobile validation cloud listening on 0.0.0.0:8765');
  await for (final request in server) {
    request.response.headers.contentType = ContentType.json;
    final path = request.uri.path;
    if (request.method == 'GET' && path == '/health') {
      _json(request, {'status': 'ok'});
    } else if (request.method == 'GET' && path == '/v1/dashboard') {
      _json(request, {
        'profile': {
          'sample_size': 0,
          'baseline_target': 30,
          'leak_scores': <Object>[],
        },
        'plan': savedPlan,
        'entitlement': {
          'tier': 'internal',
          'deep_reviews_remaining': 20,
          'director_plans_remaining': 5,
        },
      });
    } else if (request.method == 'POST' && path == '/v1/director/plans') {
      final requestBody = jsonDecode(await utf8.decoder.bind(request).join());
      final profile = requestBody is Map ? requestBody['player_profile'] : null;
      if (profile is! Map || profile['source'] != 'mobile-local-profile-v1') {
        request.response.statusCode = HttpStatus.unprocessableEntity;
        _json(request, {'detail': 'mobile local profile required'});
        continue;
      }
      stdout.writeln(
        'Director received ${profile['sample_size']} local completed hand(s).',
      );
      savedPlan = {
        'plan_id': 'mobile-validation-plan',
        'expires_at': DateTime.now()
            .toUtc()
            .add(const Duration(days: 7))
            .toIso8601String(),
        'drills': [
          {
            'scenario_id': 'validation-scenario',
            'template_id': 'excessive_limp',
            'day': 1,
            'title': 'Attack unopened pots',
            'feedback_focus': 'Choose a raise-or-fold range before acting.',
            'estimated_minutes': 8,
            'game_config': {'stack_bb': 150},
          },
        ],
      };
      _json(request, savedPlan);
    } else if (request.method == 'POST' && path == '/v1/reviews') {
      await utf8.decoder.bind(request).join();
      _json(request, {
        'verdict': 'Decision reviewed',
        'explanation':
            'The saved action sequence reached the cloud review path.',
        'recommendation': 'Compare your action with the target range.',
        'cached': false,
      });
    } else {
      request.response.statusCode = HttpStatus.notFound;
      _json(request, {'detail': 'not found'});
    }
  }
}

void _json(HttpRequest request, Map<String, dynamic> body) {
  request.response.write(jsonEncode(body));
  request.response.close();
}
