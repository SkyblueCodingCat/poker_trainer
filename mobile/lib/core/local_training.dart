import 'dart:collection';
import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';

const _leakNames = <String, String>{
  'excessive_limp': 'Passive preflop entries',
  'loose_ep_open': 'Loose early-position opens',
  'late_under_open': 'Missed late-position opens',
  'cold_call_open': 'Cold-calling opens too often',
  'call_three_bet': 'Calling 3-bets too wide',
  'overfold_three_bet': 'Over-folding versus 3-bets',
  'excessive_flop_cbet': 'C-betting too many flops',
  'missed_flop_cbet': 'Missing profitable flop c-bets',
  'overcall_big_bet': 'Calling large bets too often',
  'river_under_value': 'Missing river value',
  'multiway_bluff': 'Bluffing too often multiway',
  'station_sizing': 'Betting too small versus calling stations',
};

const localProfileVersion = 'mobile-local-profile-v1';
const supportedLocalLeakIds = <String>{
  'excessive_limp',
  'late_under_open',
  'cold_call_open',
  'call_three_bet',
  'overfold_three_bet',
};

String stableHandHash(Map<String, dynamic> hand) {
  final stable = <String, dynamic>{
    'schema': 'mobile-hand-v1',
    'hand_number': hand['hand_number'],
    'button': hand['button'],
    'board': hand['board'],
    'hero_cards': hand['hero_cards'],
    'result': hand['result'],
    'pot_bb': hand['pot_bb'],
    'actions': hand['actions'],
  };
  final canonical = jsonEncode(_canonicalize(stable));
  return sha256.convert(utf8.encode(canonical)).toString();
}

dynamic _canonicalize(dynamic value) {
  if (value is Map) {
    final sorted = SplayTreeMap<String, dynamic>();
    for (final entry in value.entries) {
      sorted[entry.key.toString()] = _canonicalize(entry.value);
    }
    return sorted;
  }
  if (value is List) return value.map(_canonicalize).toList(growable: false);
  return value;
}

Map<String, dynamic> buildLocalTrainingProfile(
  Iterable<Map<String, dynamic>> hands,
) {
  final rows = hands.toList(growable: false);
  final counters = {for (final id in _leakNames.keys) id: _LeakCounter()};
  var preflopDecisions = 0;
  var unopenedSpots = 0;
  var facedOpen = 0;
  var facedThreeBet = 0;

  for (final hand in rows) {
    final actions = (hand['actions'] as List<dynamic>? ?? const [])
        .whereType<Map>()
        .map((item) => Map<String, dynamic>.from(item))
        .where((item) => item['street'] == 'preflop')
        .toList(growable: false);
    var raisesBefore = 0;
    var heroDecisionsThisHand = 0;
    for (final action in actions) {
      final name = action['action'] as String? ?? '';
      final seat = (action['seat'] as num?)?.toInt() ?? -1;
      final forced = name == 'post-sb' || name == 'post-bb';
      if (seat == 0 && !forced) {
        preflopDecisions += 1;
        final firstHeroDecision = heroDecisionsThisHand++ == 0;
        if (firstHeroDecision && raisesBefore == 0) {
          unopenedSpots += 1;
          counters['excessive_limp']!.opportunity(name == 'call');
          if (_isLatePosition(hand) && _isPlayableLateHand(hand)) {
            counters['late_under_open']!.opportunity(name == 'fold');
          }
        } else if (firstHeroDecision && raisesBefore == 1) {
          facedOpen += 1;
          counters['cold_call_open']!.opportunity(name == 'call');
        }
        if (raisesBefore >= 2) {
          facedThreeBet += 1;
          counters['call_three_bet']!.opportunity(name == 'call');
          counters['overfold_three_bet']!.opportunity(
            name == 'fold' && _isPremiumContinue(hand),
          );
        }
      }
      if (name == 'raise' || name == 'bet') raisesBefore += 1;
    }
  }

  final leakScores = <Map<String, dynamic>>[];
  for (final entry in _leakNames.entries) {
    final counter = counters[entry.key]!;
    final rate = counter.opportunities == 0
        ? 0.0
        : counter.errors / counter.opportunities;
    leakScores.add({
      'leak_id': entry.key,
      'name': entry.value,
      'opportunity_count': counter.opportunities,
      'error_count': counter.errors,
      'severity': (rate * 100).round(),
      'confidence': counter.opportunities == 0
          ? 0.0
          : 1 - exp(-counter.opportunities / 8),
      'supported_locally': supportedLocalLeakIds.contains(entry.key),
    });
  }

  return {
    'source': localProfileVersion,
    'sample_size': rows.length,
    'baseline_target': 30,
    'supported_leak_ids': supportedLocalLeakIds.toList()..sort(),
    'decision_aggregates': {
      'completed_hands': rows.length,
      'preflop_hero_decisions': preflopDecisions,
      'unopened_spots': unopenedSpots,
      'faced_open': facedOpen,
      'faced_three_bet': facedThreeBet,
    },
    'leak_scores': leakScores,
  };
}

bool _isLatePosition(Map<String, dynamic> hand) {
  final button = (hand['button'] as num?)?.toInt();
  return button == 0 || button == 1;
}

bool _isPlayableLateHand(Map<String, dynamic> hand) {
  final ranks = _heroRanks(hand);
  if (ranks.length != 2) return false;
  if (ranks[0] == ranks[1]) return ranks[0] >= 7;
  return max(ranks[0], ranks[1]) >= 12 && min(ranks[0], ranks[1]) >= 9;
}

bool _isPremiumContinue(Map<String, dynamic> hand) {
  final ranks = _heroRanks(hand);
  if (ranks.length != 2) return false;
  if (ranks[0] == ranks[1]) return ranks[0] >= 11;
  final high = max(ranks[0], ranks[1]);
  final low = min(ranks[0], ranks[1]);
  return high == 14 && low >= 12;
}

List<int> _heroRanks(Map<String, dynamic> hand) =>
    (hand['hero_cards'] as List<dynamic>? ?? const [])
        .map((value) => value.toString())
        .where((value) => value.length >= 2)
        .map(
          (value) => switch (value[0]) {
            'A' => 14,
            'K' => 13,
            'Q' => 12,
            'J' => 11,
            'T' => 10,
            _ => int.tryParse(value[0]) ?? 0,
          },
        )
        .where((rank) => rank > 0)
        .toList(growable: false);

class _LeakCounter {
  int opportunities = 0;
  int errors = 0;

  void opportunity(bool error) {
    opportunities += 1;
    if (error) errors += 1;
  }
}
