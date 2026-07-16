import 'package:flutter_test/flutter_test.dart';
import 'package:poker_trainer_ai/poker_core/poker_engine.dart';

void main() {
  test('incomplete all-in requires calls without reopening raises', () {
    final game = PokerGame(seed: 19, autoAdvanceBots: false);

    // Button is seat 0, blinds are seats 1/2, and seats 3-7 act first.
    for (var seat = 3; seat <= 7; seat++) {
      expect(game.toAct, seat);
      game.act('fold');
    }
    game.players[2].stack = 3; // BB has 5 chips total, below a full raise to 6.
    expect(game.toAct, 0);
    game.act('raise', 4);
    game.act('call');
    game.act('raise', 5); // incomplete +1 all-in; a full raise is +2

    expect(game.toAct, 0);
    expect(game.legalMoves().minRaiseTo, isNull);
    game.act('call');

    expect(game.toAct, 1);
    final legal = game.legalMoves();
    expect(legal.callAmount, 1);
    expect(legal.minRaiseTo, isNull);
    expect(() => game.act('raise', 7), throwsA(isA<ArgumentError>()));
  });

  test('cumulative incomplete all-ins can reopen a raise', () {
    final game = PokerGame(seed: 20, autoAdvanceBots: false);
    for (var seat = 3; seat <= 7; seat++) {
      game.act('fold');
    }
    game.players[1].stack = 4; // SB cap: 5
    game.players[2].stack = 4; // BB cap: 6
    game.act('raise', 4);
    game.act('raise', 5); // incomplete +1
    game.act('raise', 6); // cumulative increase is now a complete +2

    expect(game.toAct, 0);
    expect(game.legalMoves().minRaiseTo, 8);
  });

  test('local engine terminates and conserves chips over seeded hands', () {
    final game = PokerGame(seed: 20260714);
    for (var hand = 0; hand < 100; hand++) {
      // Offline opponents may auto-top-up between hands. Within a hand, the
      // stack total plus committed pot must remain exactly conserved.
      final tableTotal =
          game.players.fold<int>(0, (sum, player) => sum + player.stack) +
          game.pot;
      var actions = 0;
      while (game.street != Street.handOver) {
        if (game.isHeroTurn) {
          final legal = game.legalMoves();
          if (legal.canCheck) {
            game.act('check');
          } else if (legal.callAmount <= game.bigBlind * 2) {
            game.act('call');
          } else {
            game.act('fold');
          }
        }
        game.advanceBots();
        expect(actions++, lessThan(300));
      }
      expect(
        game.players.fold<int>(0, (sum, player) => sum + player.stack),
        tableTotal,
      );
      game.startHand();
    }
  });

  test(
    'hand evaluator orders straight flush above quads and handles wheel',
    () {
      Card c(String value) {
        const ranks = {'A': 14, 'K': 13, 'Q': 12, 'J': 11, 'T': 10};
        return Card(ranks[value[0]] ?? int.parse(value[0]), value[1]);
      }

      final straightFlush = ['As', '2s', '3s', '4s', '5s'].map(c).toList();
      final quads = ['Ah', 'Ad', 'Ac', 'As', 'Kd'].map(c).toList();
      expect(
        compareRanks(handRank(straightFlush), handRank(quads)),
        greaterThan(0),
      );
      expect(handRank(straightFlush), [8, 5]);
    },
  );
}
