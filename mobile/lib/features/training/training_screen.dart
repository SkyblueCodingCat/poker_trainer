import 'dart:math';

import 'package:flutter/material.dart' hide Card;
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../app.dart';
import '../../core/api_client.dart';
import '../../core/local_training.dart';
import '../../core/providers.dart';
import '../../poker_core/poker_engine.dart';
import '../../widgets/lab_scaffold.dart';

class TrainingScreen extends ConsumerStatefulWidget {
  const TrainingScreen({super.key, this.baseline = false});
  final bool baseline;

  @override
  ConsumerState<TrainingScreen> createState() => _TrainingScreenState();
}

class _TrainingScreenState extends ConsumerState<TrainingScreen>
    with SingleTickerProviderStateMixin {
  late PokerGame game;
  late AnimationController pulse;
  bool saved = false;
  bool saving = false;
  bool reviewing = false;
  String? completedHash;
  String? reviewText;

  @override
  void initState() {
    super.initState();
    game = PokerGame(seed: DateTime.now().millisecondsSinceEpoch);
    pulse = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 900),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    pulse.dispose();
    super.dispose();
  }

  Future<void> _act(String action, [int amount = 0]) async {
    setState(() {
      game.act(action, amount);
      game.advanceBots();
    });
    await _saveIfComplete();
  }

  Future<void> _saveIfComplete() async {
    if (game.street != Street.handOver || saved || saving) return;
    if (mounted) setState(() => saving = true);
    final summary = game.summary();
    final hash = stableHandHash(summary);
    final drill = ref.read(activeDrillProvider);
    try {
      await ref
          .read(databaseProvider)
          .saveHand(
            hash: hash,
            payload: summary,
            targetLeak: drill?.templateId,
          );
      if (!mounted) return;
      setState(() {
        saved = true;
        completedHash = hash;
        reviewText = null;
      });
      ref.invalidate(dashboardProvider);
      ref.invalidate(localTrainingProfileProvider);
      ref.invalidate(localVaultProvider);
    } catch (_) {
      if (mounted) {
        setState(
          () => reviewText =
              'This completed hand could not be saved. Retry before starting the next hand.',
        );
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Future<void> _deepReview() async {
    if (completedHash == null || reviewing) return;
    final drill = ref.read(activeDrillProvider);
    final payload = <String, dynamic>{
      'hand_hash': completedHash,
      'hand': game.summary(),
      'engine_facts': {
        'result': game.result,
        'pot_bb': game.lastPot / game.bigBlind,
        'street_reached': game.board.length == 5
            ? 'river'
            : game.board.length == 4
            ? 'turn'
            : game.board.length == 3
            ? 'flop'
            : 'preflop',
      },
      'target_leak': drill?.templateId,
      'deep': true,
    };
    setState(() => reviewing = true);
    try {
      final submission = await ref
          .read(cloudSyncServiceProvider)
          .submitReview(handHash: completedHash!, payload: payload);
      if (!mounted) return;
      final review = submission.review;
      setState(
        () => reviewText = review == null
            ? '${submission.failure?.publicMessage ?? 'Cloud review is unavailable.'} The saved hand is queued for retry.'
            : _reviewSummary(review),
      );
      ref.invalidate(dashboardProvider);
    } on ApiFailure catch (failure) {
      if (mounted) setState(() => reviewText = failure.publicMessage);
    } catch (_) {
      if (mounted) {
        setState(
          () => reviewText =
              'The review could not be prepared. Your completed hand is still saved locally.',
        );
      }
    } finally {
      if (mounted) setState(() => reviewing = false);
    }
  }

  void _nextHand() {
    setState(() {
      saved = false;
      completedHash = null;
      reviewText = null;
      game.startHand();
    });
  }

  @override
  Widget build(BuildContext context) {
    final drill = ref.watch(activeDrillProvider);
    final dashboard = ref.watch(dashboardProvider).value;
    final legal = game.isHeroTurn ? game.legalMoves() : null;
    return LabScaffold(
      index: 1,
      title: widget.baseline
          ? 'BASELINE / ${game.handNumber}'
          : drill?.title.toUpperCase() ?? 'QUICK TRAINING',
      body: SafeArea(
        top: false,
        child: Column(
          children: [
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
              decoration: const BoxDecoration(
                border: Border(bottom: BorderSide(color: labLine)),
              ),
              child: Row(
                children: [
                  Container(
                    width: 6,
                    height: 6,
                    decoration: const BoxDecoration(
                      color: labAcid,
                      shape: BoxShape.circle,
                    ),
                  ),
                  const SizedBox(width: 8),
                  const Text(
                    '8-MAX · 150 BB · LOCAL ENGINE',
                    style: TextStyle(
                      fontFamily: 'monospace',
                      fontSize: 9,
                      letterSpacing: 1.2,
                    ),
                  ),
                  const Spacer(),
                  if (drill != null)
                    Flexible(
                      child: Text(
                        'TARGET / ${drill.templateId.replaceAll('_', ' ').toUpperCase()}',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: labAcid,
                          fontFamily: 'monospace',
                          fontSize: 8,
                        ),
                      ),
                    ),
                ],
              ),
            ),
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  return Stack(
                    children: [
                      Positioned.fill(
                        child: CustomPaint(painter: _TablePainter()),
                      ),
                      ...game.players.map(
                        (player) => _seat(player, constraints.biggest),
                      ),
                      Align(
                        alignment: const Alignment(0, -.08),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              'POT  ${game.formatBb(game.street == Street.handOver ? game.lastPot : game.pot)}',
                              style: const TextStyle(
                                color: labAcid,
                                fontFamily: 'monospace',
                                fontWeight: FontWeight.w900,
                                letterSpacing: 1.4,
                              ),
                            ),
                            const SizedBox(height: 7),
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                for (final card in game.board)
                                  Padding(
                                    padding: const EdgeInsets.only(right: 3),
                                    child: _PlayingCard(card: card),
                                  ),
                              ],
                            ),
                            const SizedBox(height: 6),
                            Text(
                              game.street.name.toUpperCase(),
                              style: const TextStyle(
                                color: labMuted,
                                fontFamily: 'monospace',
                                fontSize: 8,
                                letterSpacing: 2,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
            if (game.street == Street.handOver)
              _CompleteBar(
                result: game.result,
                templateFeedback:
                    drill?.focus ??
                    'Name the range reason for your largest decision before moving on.',
                reviewText: reviewText,
                reviewing: reviewing,
                saving: saving,
                saved: saved,
                reviewsLeft: dashboard?.entitlement.reviewsLeft ?? -1,
                onDeepReview: dashboard?.entitlement.reviewsLeft == 0
                    ? null
                    : _deepReview,
                onRetrySave: _saveIfComplete,
                onNext: saved ? _nextHand : null,
              )
            else
              _ActionBar(game: game, legal: legal, onAction: _act),
          ],
        ),
      ),
    );
  }

  Widget _seat(PlayerState player, Size size) {
    const alignments = [
      Alignment(0, .88),
      Alignment(-.72, .58),
      Alignment(-.92, 0),
      Alignment(-.65, -.62),
      Alignment(0, -.82),
      Alignment(.65, -.62),
      Alignment(.92, 0),
      Alignment(.72, .58),
    ];
    final alignment = alignments[player.seat];
    final width = min(88.0, size.width * .24);
    final left = (alignment.x + 1) / 2 * (size.width - width);
    final top = (alignment.y + 1) / 2 * (size.height - 70);
    return Positioned(
      left: left,
      top: top,
      width: width,
      child: AnimatedBuilder(
        animation: pulse,
        builder: (_, child) => Container(
          padding: const EdgeInsets.symmetric(vertical: 5, horizontal: 4),
          decoration: BoxDecoration(
            color: labBlack.withValues(alpha: .88),
            border: Border.all(
              color: player.seat == game.toAct
                  ? labAcid.withValues(alpha: .55 + pulse.value * .45)
                  : labLine,
            ),
          ),
          child: child,
        ),
        child: Column(
          children: [
            Text(
              player.name,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 8,
                color: player.folded ? labMuted : labText,
                fontWeight: FontWeight.w800,
              ),
            ),
            Text(
              game.formatBb(player.stack),
              style: const TextStyle(
                fontFamily: 'monospace',
                fontSize: 7,
                color: labMuted,
              ),
            ),
            if (player.human)
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  for (final card in player.hole) _MiniCard(card: card),
                ],
              )
            else if (!player.folded)
              const Text(
                '▧ ▧',
                style: TextStyle(color: labMuted, fontSize: 12),
              ),
          ],
        ),
      ),
    );
  }
}

class _ActionBar extends StatelessWidget {
  const _ActionBar({
    required this.game,
    required this.legal,
    required this.onAction,
  });
  final PokerGame game;
  final LegalMoves? legal;
  final Future<void> Function(String, [int]) onAction;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.fromLTRB(12, 9, 12, 12),
    decoration: const BoxDecoration(
      color: labPanel,
      border: Border(top: BorderSide(color: labLine)),
    ),
    child: Row(
      children: [
        Expanded(
          child: OutlinedButton(
            onPressed: legal?.canFold == true ? () => onAction('fold') : null,
            child: const Text('FOLD'),
          ),
        ),
        const SizedBox(width: 7),
        Expanded(
          child: OutlinedButton(
            onPressed: legal == null
                ? null
                : legal!.canCheck
                ? () => onAction('check')
                : () => onAction('call'),
            child: Text(
              legal?.canCheck == true
                  ? 'CHECK'
                  : 'CALL ${legal == null ? '' : game.formatBb(legal!.callAmount)}',
            ),
          ),
        ),
        const SizedBox(width: 7),
        Expanded(
          child: FilledButton(
            onPressed: legal?.minRaiseTo == null
                ? null
                : () => onAction('raise', legal!.minRaiseTo!),
            child: Text(
              legal?.minRaiseTo == null
                  ? 'RAISE'
                  : 'TO ${game.formatBb(legal!.minRaiseTo!)}',
            ),
          ),
        ),
      ],
    ),
  );
}

class _CompleteBar extends StatelessWidget {
  const _CompleteBar({
    required this.result,
    required this.templateFeedback,
    required this.reviewText,
    required this.reviewing,
    required this.saving,
    required this.saved,
    required this.reviewsLeft,
    required this.onDeepReview,
    required this.onRetrySave,
    required this.onNext,
  });
  final String result;
  final String templateFeedback;
  final String? reviewText;
  final bool reviewing;
  final bool saving;
  final bool saved;
  final int reviewsLeft;
  final Future<void> Function()? onDeepReview;
  final Future<void> Function() onRetrySave;
  final VoidCallback? onNext;
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: const BoxDecoration(
      color: labPanel,
      border: Border(top: BorderSide(color: labLine)),
    ),
    child: Column(
      children: [
        Text(
          result,
          textAlign: TextAlign.center,
          style: const TextStyle(color: labText, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        Text(
          reviewText ?? templateFeedback,
          textAlign: TextAlign.center,
          maxLines: 3,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            color: labMuted,
            fontFamily: 'monospace',
            fontSize: 10,
          ),
        ),
        const SizedBox(height: 9),
        Row(
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: saving
                    ? null
                    : !saved
                    ? onRetrySave
                    : reviewing || onDeepReview == null
                    ? null
                    : onDeepReview,
                child: Text(
                  saving
                      ? 'SAVING…'
                      : !saved
                      ? 'RETRY SAVE'
                      : reviewing
                      ? 'REVIEWING…'
                      : reviewsLeft == 0
                      ? 'REVIEW LIMIT REACHED'
                      : reviewsLeft < 0
                      ? 'DEEP REVIEW'
                      : 'DEEP REVIEW · $reviewsLeft LEFT',
                ),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: FilledButton(
                onPressed: onNext,
                child: const Text('NEXT HAND →'),
              ),
            ),
          ],
        ),
      ],
    ),
  );
}

String _reviewSummary(Map<String, dynamic> review) => [
  review['verdict'],
  review['explanation'],
  review['recommendation'],
].whereType<String>().where((text) => text.trim().isNotEmpty).join(' — ');

class _PlayingCard extends StatelessWidget {
  const _PlayingCard({required this.card});
  final Card card;
  @override
  Widget build(BuildContext context) {
    final red = card.suit == 'h' || card.suit == 'd';
    return Container(
      width: 34,
      height: 48,
      alignment: Alignment.center,
      color: labText,
      child: Text(
        _cardText(card),
        style: TextStyle(
          color: red ? const Color(0xFFC8334A) : labBlack,
          fontWeight: FontWeight.w900,
        ),
      ),
    );
  }
}

class _MiniCard extends StatelessWidget {
  const _MiniCard({required this.card});
  final Card card;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(top: 3, right: 2),
    padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 1),
    color: labText,
    child: Text(
      _cardText(card),
      style: TextStyle(
        color: card.suit == 'h' || card.suit == 'd'
            ? const Color(0xFFC8334A)
            : labBlack,
        fontSize: 8,
        fontWeight: FontWeight.w900,
      ),
    ),
  );
}

String _cardText(Card card) =>
    '${card.label.substring(0, card.label.length - 1)}${const {'s': '♠', 'h': '♥', 'd': '♦', 'c': '♣'}[card.suit]}';

class _TablePainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final rect = Rect.fromCenter(
      center: Offset(size.width / 2, size.height / 2),
      width: size.width * .84,
      height: size.height * .62,
    );
    canvas.drawOval(rect, Paint()..color = const Color(0xFF151D1B));
    canvas.drawOval(
      rect,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 8
        ..color = const Color(0xFF2A302D),
    );
    canvas.drawOval(
      rect.deflate(13),
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1
        ..color = labAcid.withValues(alpha: .25),
    );
    final grid = Paint()
      ..color = labAcid.withValues(alpha: .035)
      ..strokeWidth = 1;
    for (var x = rect.left; x < rect.right; x += 28) {
      canvas.drawLine(Offset(x, rect.top), Offset(x, rect.bottom), grid);
    }
    for (var y = rect.top; y < rect.bottom; y += 28) {
      canvas.drawLine(Offset(rect.left, y), Offset(rect.right, y), grid);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
