import 'dart:math';

enum Street { preflop, flop, turn, river, handOver }

class Card {
  const Card(this.rank, this.suit);

  final int rank;
  final String suit;

  String get label {
    const ranks = {14: 'A', 13: 'K', 12: 'Q', 11: 'J', 10: 'T'};
    return '${ranks[rank] ?? rank}$suit';
  }
}

class PlayerState {
  PlayerState({
    required this.seat,
    required this.name,
    required this.human,
    required this.stack,
  });

  final int seat;
  final String name;
  final bool human;
  int stack;
  int investedStreet = 0;
  int investedHand = 0;
  bool folded = false;
  bool allIn = false;
  List<Card> hole = [];
}

class LegalMoves {
  const LegalMoves({
    required this.canFold,
    required this.canCheck,
    required this.callAmount,
    this.minRaiseTo,
    this.maxRaiseTo,
  });

  final bool canFold;
  final bool canCheck;
  final int callAmount;
  final int? minRaiseTo;
  final int? maxRaiseTo;
}

class ActionLog {
  const ActionLog(this.street, this.seat, this.action, this.amount);
  final Street street;
  final int seat;
  final String action;
  final int amount;
}

class PokerGame {
  PokerGame({
    int seed = 1,
    this.startingStack = 300,
    this.bigBlind = 2,
    this.autoAdvanceBots = true,
  }) : _random = Random(seed) {
    players = List.generate(
      8,
      (seat) => PlayerState(
        seat: seat,
        name: const [
          'You',
          'Croc',
          'Turtle',
          'Shark',
          'Big Fish',
          'Wolf',
          'Stone',
          'Mako',
        ][seat],
        human: seat == 0,
        stack: startingStack,
      ),
    );
    startHand();
  }

  final Random _random;
  final int startingStack;
  final int bigBlind;
  final bool autoAdvanceBots;
  late final List<PlayerState> players;
  List<Card> deck = [];
  List<Card> board = [];
  List<ActionLog> history = [];
  Set<int> _needsAction = {};
  final Map<int, int> _actedBetLevels = {};
  int button = 7;
  int handNumber = 0;
  int toAct = 0;
  int currentBet = 0;
  int minRaise = 2;
  int lastPot = 0;
  Street street = Street.preflop;
  String result = '';

  int get pot =>
      players.fold<int>(0, (sum, player) => sum + player.investedHand);
  PlayerState get hero => players[0];
  bool get isHeroTurn => street != Street.handOver && toAct == 0;

  void startHand() {
    for (final player in players) {
      if (!player.human && player.stack < bigBlind * 20) {
        player.stack = startingStack;
      }
      player
        ..investedStreet = 0
        ..investedHand = 0
        ..folded = player.stack <= 0
        ..allIn = false
        ..hole = [];
    }
    handNumber += 1;
    button = _nextSeat(button, (player) => player.stack > 0);
    board = [];
    history = [];
    result = '';
    lastPot = 0;
    street = Street.preflop;
    currentBet = bigBlind;
    minRaise = bigBlind;
    _actedBetLevels.clear();
    deck = [
      for (var rank = 2; rank <= 14; rank++)
        for (final suit in const ['s', 'h', 'd', 'c']) Card(rank, suit),
    ]..shuffle(_random);
    for (var round = 0; round < 2; round++) {
      for (final player in players.where((player) => !player.folded)) {
        player.hole = [...player.hole, deck.removeLast()];
      }
    }
    final sb = _nextSeat(button, (player) => !player.folded);
    final bb = _nextSeat(sb, (player) => !player.folded);
    _commit(players[sb], bigBlind ~/ 2);
    _commit(players[bb], bigBlind);
    history.add(ActionLog(street, sb, 'post-sb', bigBlind ~/ 2));
    history.add(ActionLog(street, bb, 'post-bb', bigBlind));
    _needsAction = players.where(_canAct).map((player) => player.seat).toSet();
    toAct = _nextSeat(bb, _canAct);
    if (autoAdvanceBots) advanceBots();
  }

  LegalMoves legalMoves() {
    final player = players[toAct];
    final owed = min(currentBet - player.investedStreet, player.stack);
    final maxTo = player.investedStreet + player.stack;
    final minimum = currentBet + minRaise;
    final canRaise = _raiseReopened(toAct);
    return LegalMoves(
      canFold: owed > 0,
      canCheck: owed == 0,
      callAmount: max(0, owed),
      minRaiseTo: canRaise && maxTo > currentBet ? min(minimum, maxTo) : null,
      maxRaiseTo: canRaise && maxTo > currentBet ? maxTo : null,
    );
  }

  void act(String action, [int amount = 0]) {
    if (street == Street.handOver) {
      throw StateError('The hand is complete');
    }
    final player = players[toAct];
    final seat = toAct;
    final legal = legalMoves();
    if (action == 'fold') {
      if (!legal.canFold) {
        throw ArgumentError('Cannot fold when checking is free');
      }
      player.folded = true;
      history.add(ActionLog(street, seat, action, 0));
      _needsAction.remove(seat);
    } else if (action == 'check') {
      if (!legal.canCheck) throw ArgumentError('Cannot check facing a bet');
      history.add(ActionLog(street, seat, action, 0));
      _needsAction.remove(seat);
    } else if (action == 'call') {
      if (legal.callAmount <= 0) throw ArgumentError('Nothing to call');
      _commit(player, legal.callAmount);
      history.add(ActionLog(street, seat, action, legal.callAmount));
      _needsAction.remove(seat);
    } else if (action == 'raise') {
      if (!_raiseReopened(seat)) {
        throw ArgumentError('Betting has not been reopened for this player');
      }
      final minTo = legal.minRaiseTo;
      final maxTo = legal.maxRaiseTo;
      if (maxTo == null ||
          amount > maxTo ||
          (minTo != null && amount < minTo)) {
        throw ArgumentError('Raise must be within the legal range');
      }
      final previous = currentBet;
      _commit(player, amount - player.investedStreet);
      currentBet = max(currentBet, amount);
      final raiseSize = currentBet - previous;
      if (raiseSize >= minRaise) {
        minRaise = raiseSize;
        _needsAction = players
            .where((other) => _canAct(other) && other.seat != seat)
            .map((other) => other.seat)
            .toSet();
      } else {
        _needsAction.remove(seat);
        _needsAction.addAll(
          players
              .where(
                (other) =>
                    other.seat != seat &&
                    _canAct(other) &&
                    other.investedStreet < currentBet,
              )
              .map((other) => other.seat),
        );
      }
      history.add(ActionLog(street, seat, action, amount));
    } else {
      throw ArgumentError('Unknown action $action');
    }
    _actedBetLevels[seat] = currentBet;
    _settleOrMove(seat);
  }

  bool _raiseReopened(int seat) {
    final lastActionLevel = _actedBetLevels[seat];
    if (lastActionLevel == null) return true;
    return currentBet - lastActionLevel >= minRaise;
  }

  void advanceBots() {
    var safety = 0;
    while (street != Street.handOver && !isHeroTurn && safety++ < 100) {
      _botAction();
    }
    if (safety >= 100) throw StateError('Bot action loop did not settle');
  }

  void _botAction() {
    final legal = legalMoves();
    final player = players[toAct];
    final roll = _random.nextDouble();
    if (street == Street.preflop) {
      final score = _preflopScore(player.hole);
      if (legal.callAmount > 0 && score < 5 && roll < .68) {
        act('fold');
      } else if (legal.minRaiseTo != null && score >= 9 && roll < .42) {
        act('raise', legal.minRaiseTo!);
      } else if (legal.canCheck) {
        act('check');
      } else {
        act('call');
      }
      return;
    }
    final category = handRank([...player.hole, ...board]).first;
    if (legal.callAmount > 0 && category <= 1 && roll < .62) {
      act('fold');
    } else if (legal.minRaiseTo != null && category >= 2 && roll < .4) {
      act('raise', min(legal.maxRaiseTo!, legal.minRaiseTo! + pot ~/ 2));
    } else if (legal.canCheck) {
      act('check');
    } else {
      act('call');
    }
  }

  void _settleOrMove(int actedSeat) {
    _needsAction.removeWhere((seat) => !_canAct(players[seat]));
    final live = players
        .where(
          (player) =>
              !player.folded && (player.investedHand > 0 || player.stack > 0),
        )
        .toList();
    if (live.length == 1) {
      lastPot = pot;
      live.single.stack += pot;
      result = '${live.single.name} wins ${formatBb(lastPot)} uncontested';
      for (final player in players) {
        player.investedHand = 0;
      }
      street = Street.handOver;
      return;
    }
    if (_needsAction.isEmpty) {
      _advanceStreet();
      return;
    }
    toAct = _nextSeat(
      actedSeat,
      (player) => _needsAction.contains(player.seat),
    );
  }

  void _advanceStreet() {
    for (final player in players) {
      player.investedStreet = 0;
    }
    currentBet = 0;
    minRaise = bigBlind;
    _actedBetLevels.clear();
    if (street == Street.preflop) {
      street = Street.flop;
      board.addAll([deck.removeLast(), deck.removeLast(), deck.removeLast()]);
    } else if (street == Street.flop) {
      street = Street.turn;
      board.add(deck.removeLast());
    } else if (street == Street.turn) {
      street = Street.river;
      board.add(deck.removeLast());
    } else {
      _showdown();
      return;
    }
    _needsAction = players.where(_canAct).map((player) => player.seat).toSet();
    if (_needsAction.length <= 1) {
      _advanceStreet();
      return;
    }
    toAct = _nextSeat(button, (player) => _needsAction.contains(player.seat));
  }

  void _showdown() {
    lastPot = pot;
    final levels =
        players
            .map((player) => player.investedHand)
            .where((value) => value > 0)
            .toSet()
            .toList()
          ..sort();
    var previous = 0;
    final winners = <String>{};
    for (final level in levels) {
      final contributors = players
          .where((player) => player.investedHand >= level)
          .toList();
      final contenders = contributors
          .where((player) => !player.folded)
          .toList();
      final sidePot = (level - previous) * contributors.length;
      previous = level;
      if (contenders.isEmpty || sidePot == 0) continue;
      contenders.sort(
        (a, b) => compareRanks(
          handRank([...b.hole, ...board]),
          handRank([...a.hole, ...board]),
        ),
      );
      final best = handRank([...contenders.first.hole, ...board]);
      final tied = contenders
          .where(
            (player) =>
                compareRanks(handRank([...player.hole, ...board]), best) == 0,
          )
          .toList();
      final share = sidePot ~/ tied.length;
      var odd = sidePot % tied.length;
      for (final winner in tied) {
        winner.stack += share + (odd-- > 0 ? 1 : 0);
        winners.add(winner.name);
      }
    }
    for (final player in players) {
      player.investedHand = 0;
    }
    result = '${winners.join(' + ')} wins at showdown';
    street = Street.handOver;
  }

  void _commit(PlayerState player, int amount) {
    final paid = min(player.stack, max(0, amount));
    player.stack -= paid;
    player.investedStreet += paid;
    player.investedHand += paid;
    player.allIn = player.stack == 0;
  }

  bool _canAct(PlayerState player) =>
      !player.folded && !player.allIn && player.stack > 0;

  int _nextSeat(int from, bool Function(PlayerState) accept) {
    for (var offset = 1; offset <= players.length; offset++) {
      final seat = (from + offset) % players.length;
      if (accept(players[seat])) return seat;
    }
    throw StateError('No eligible seat');
  }

  int _preflopScore(List<Card> cards) {
    final high = max(cards[0].rank, cards[1].rank);
    final low = min(cards[0].rank, cards[1].rank);
    if (high == low) return 7 + high ~/ 3;
    var score = (high + low) ~/ 3;
    if (cards[0].suit == cards[1].suit) score += 1;
    if (high - low <= 2) score += 1;
    return score;
  }

  Map<String, dynamic> summary() => {
    'hand_number': handNumber,
    'button': button,
    'board': board.map((card) => card.label).toList(),
    'result': result,
    'pot_bb': lastPot / bigBlind,
    'hero_cards': hero.hole.map((card) => card.label).toList(),
    'actions': history
        .map(
          (action) => {
            'street': action.street.name,
            'seat': action.seat,
            'action': action.action,
            'amount_bb': action.amount / bigBlind,
          },
        )
        .toList(),
  };

  String formatBb(int chips) {
    final value = chips / bigBlind;
    return '${value == value.roundToDouble() ? value.toInt() : value.toStringAsFixed(1)} BB';
  }
}

int compareRanks(List<int> a, List<int> b) {
  for (var index = 0; index < min(a.length, b.length); index++) {
    if (a[index] != b[index]) return a[index].compareTo(b[index]);
  }
  return a.length.compareTo(b.length);
}

List<int> handRank(List<Card> cards) {
  if (cards.length < 5) return [0];
  List<int>? best;
  for (var a = 0; a < cards.length - 4; a++) {
    for (var b = a + 1; b < cards.length - 3; b++) {
      for (var c = b + 1; c < cards.length - 2; c++) {
        for (var d = c + 1; d < cards.length - 1; d++) {
          for (var e = d + 1; e < cards.length; e++) {
            final rank = _rankFive([
              cards[a],
              cards[b],
              cards[c],
              cards[d],
              cards[e],
            ]);
            if (best == null || compareRanks(rank, best) > 0) best = rank;
          }
        }
      }
    }
  }
  return best!;
}

List<int> _rankFive(List<Card> cards) {
  final ranks = cards.map((card) => card.rank).toList()
    ..sort((a, b) => b.compareTo(a));
  final counts = <int, int>{};
  for (final rank in ranks) {
    counts[rank] = (counts[rank] ?? 0) + 1;
  }
  final flush = cards.every((card) => card.suit == cards.first.suit);
  final unique = ranks.toSet().toList()..sort((a, b) => b.compareTo(a));
  if (unique.contains(14)) unique.add(1);
  var straightHigh = 0;
  for (var index = 0; index <= unique.length - 5; index++) {
    if (unique[index] - unique[index + 4] == 4) {
      straightHigh = unique[index];
      break;
    }
  }
  if (flush && straightHigh > 0) return [8, straightHigh];
  final groups = counts.entries.toList()
    ..sort(
      (a, b) => a.value == b.value
          ? b.key.compareTo(a.key)
          : b.value.compareTo(a.value),
    );
  if (groups.first.value == 4) return [7, groups.first.key, groups[1].key];
  if (groups.first.value == 3 && groups[1].value == 2) {
    return [6, groups.first.key, groups[1].key];
  }
  if (flush) return [5, ...ranks];
  if (straightHigh > 0) return [4, straightHigh];
  if (groups.first.value == 3) {
    final kickers =
        groups
            .where((entry) => entry.value == 1)
            .map((entry) => entry.key)
            .toList()
          ..sort((a, b) => b.compareTo(a));
    return [3, groups.first.key, ...kickers];
  }
  final pairs =
      groups
          .where((entry) => entry.value == 2)
          .map((entry) => entry.key)
          .toList()
        ..sort((a, b) => b.compareTo(a));
  if (pairs.length >= 2) {
    final kicker = groups
        .where((entry) => entry.value == 1)
        .map((entry) => entry.key)
        .reduce(max);
    return [2, pairs[0], pairs[1], kicker];
  }
  if (pairs.length == 1) {
    final kickers =
        groups
            .where((entry) => entry.value == 1)
            .map((entry) => entry.key)
            .toList()
          ..sort((a, b) => b.compareTo(a));
    return [1, pairs.first, ...kickers];
  }
  return [0, ...ranks];
}
