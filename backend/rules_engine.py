"""Rule-based poker AI — offline, zero-cost opponent decision engine.

4 personalities × 3 difficulty levels (12 archetypes).
Returns same {action, amount, reasoning} dict as the LLM path.
"""
from __future__ import annotations

import random
from game import GameState, Street, best_hand

RANKS = "23456789TJQKA"

_PAIR_TIER = {"A":1,"K":1,"Q":2,"J":3,"T":4,"9":5,"8":6,"7":7,"6":8,"5":8,"4":9,"3":9,"2":9}

# Non-pair hand tiers: (hi_card, lo_card) → tier. 1=premium, 10=garbage.
# Covers "big card" combos; suited connectors handled separately.
_BROADWAY_TIER = {
    ("A","K"):2, ("A","Q"):3, ("A","J"):5, ("A","T"):6, ("A","9"):7, ("A","8"):8, ("A","7"):8, ("A","6"):8, ("A","5"):8, ("A","4"):8, ("A","3"):8, ("A","2"):8,
    ("K","Q"):4, ("K","J"):5, ("K","T"):6, ("K","9"):7, ("K","8"):8, ("K","7"):9,
    ("Q","J"):6, ("Q","T"):6, ("Q","9"):7, ("Q","8"):8, ("Q","7"):9,
    ("J","T"):6, ("J","9"):7, ("J","8"):8, ("J","7"):9,
    ("T","9"):7, ("T","8"):8, ("T","7"):9,
    ("9","8"):8, ("9","7"):9,
    ("8","7"):8, ("8","6"):9,
    ("7","6"):9, ("6","5"):9, ("5","4"):9,
}

def _preflop_rank(card1: str, card2: str) -> int:
    r1, r2 = card1[0], card2[0]
    suited = card1[1] == card2[1]

    # Pairs
    if r1 == r2:
        return _PAIR_TIER.get(r1, 10)

    # Sort high-low for lookup
    hi, lo = (r1, r2) if RANKS.index(r1) >= RANKS.index(r2) else (r2, r1)
    tier = _BROADWAY_TIER.get((hi, lo))
    if tier is not None:
        return tier

    # Suited connectors/gappers not in the broadway table
    gap = RANKS.index(hi) - RANKS.index(lo)
    if suited and gap <= 2:
        return 9
    if suited:
        return 10
    # Offsuit unlisted = pure garbage
    return 10

# ---- personality thresholds ----

CFG = {
    "nit": {
        "easy":   {"open":5, "call":4, "3bet":3, "cbet":0.45, "barrel":0.15, "bluff":0.0,  "size":"standard"},
        "medium": {"open":6, "call":5, "3bet":4, "cbet":0.55, "barrel":0.2,  "bluff":0.03, "size":"standard"},
        "hard":   {"open":7, "call":6, "3bet":4, "cbet":0.6,  "barrel":0.25, "bluff":0.05, "size":"mixed"},
        "live":   {"open":6, "call":4, "3bet":3, "cbet":0.65, "barrel":0.3,  "bluff":0.08, "size":"live"},
    },
    "gto": {
        "easy":   {"open":8, "call":7, "3bet":5, "cbet":0.55, "barrel":0.3,  "bluff":0.08, "size":"standard"},
        "medium": {"open":9, "call":8, "3bet":5, "cbet":0.65, "barrel":0.35, "bluff":0.12, "size":"mixed"},
        "hard":   {"open":10,"call":9, "3bet":6, "cbet":0.7,  "barrel":0.45, "bluff":0.18, "size":"mixed"},
        "live":   {"open":7, "call":6, "3bet":5, "cbet":0.75, "barrel":0.5,  "bluff":0.2,  "size":"live"},
    },
    "lag": {
        "easy":   {"open":9, "call":8, "3bet":6, "cbet":0.7,  "barrel":0.35, "bluff":0.12, "size":"big"},
        "medium": {"open":10,"call":9, "3bet":7, "cbet":0.75, "barrel":0.5,  "bluff":0.18, "size":"big"},
        "hard":   {"open":10,"call":10,"3bet":8, "cbet":0.8,  "barrel":0.6,  "bluff":0.22, "size":"mixed"},
        "live":   {"open":9, "call":8, "3bet":7, "cbet":0.8,  "barrel":0.6,  "bluff":0.28, "size":"live"},
    },
    "station": {
        "easy":   {"open":9, "call":10,"3bet":2, "cbet":0.15, "barrel":0.05, "bluff":0.0,  "size":"small"},
        "medium": {"open":9, "call":10,"3bet":2, "cbet":0.25, "barrel":0.08, "bluff":0.02, "size":"small"},
        "hard":   {"open":10,"call":10,"3bet":2, "cbet":0.3,  "barrel":0.12, "bluff":0.04, "size":"standard"},
        "live":   {"open":8, "call":10,"3bet":3, "cbet":0.3,  "barrel":0.15, "bluff":0.05, "size":"live"},
    },
}

# ---- voice templates ----

VOICE = {
    "nit": {
        "open":           ["standard open", "inside the range", "open"],
        "call":           ["enough strength to call", "continue once"],
        "fold":           ["outside the range", "bottom of range, fold"],
        "fold_bet":       ["missed the board", "not enough equity"],
        "3bet":           ["value 3-bet", "premium hand"],
        "cbet":           ["connected, c-bet", "top pair, value"],
        "check":          ["missed, check", "control the pot"],
        "value":          ["strong value", "value bet", "top pair, bet"],
    },
    "gto": {
        "open":           ["raise inside range", "standard open"],
        "call":           ["enough equity", "price supports a call"],
        "fold":           ["outside the range", "release the margin"],
        "fold_bet":       ["insufficient equity", "weak bluff-catcher"],
        "3bet":           ["polarized 3-bet", "value 3-bet"],
        "cbet":           ["range advantage", "favourable board"],
        "check":          ["control the pot", "retain equity"],
        "value":          ["value extraction", "bet the range"],
    },
    "lag": {
        "open":           ["open wide", "apply pressure"],
        "call":           ["enough equity to continue"],
        "fold":           ["bottom of range"],
        "fold_bet":       ["pressure failed, release"],
        "3bet":           ["pressure 3-bet", "polarized 3-bet", "bluff 3-bet"],
        "cbet":           ["large c-bet", "start the barrel"],
        "check":          ["slow down this street"],
        "value":          ["overbet", "size value up"],
    },
    "station": {
        "open":           ["playable enough to open"],
        "call":           ["pair, call", "draw, call", "continue", "even a gutshot continues"],
        "fold":           ["too weak to continue"],
        "fold_bet":       ["completely missed"],
        "3bet":           ["a real hand, raise"],
        "cbet":           ["connected, small bet"],
        "check":          ["missed, check"],
        "value":          ["pair, value bet"],
    },
}

def _say(personality: str, key: str, live: bool = False,
         rng: random.Random | None = None) -> str:
    rng = rng or random.Random()
    if live and personality in VOICE_LIVE and key in VOICE_LIVE[personality]:
        return rng.choice(VOICE_LIVE[personality][key])
    return rng.choice(VOICE.get(personality, VOICE["gto"]).get(key, ["..."]))

# ---- sizing ----

def _raise_size(current_bet: int, sizing: str, threebet: bool = False,
                 max_stack: int = 999999,
                 rng: random.Random | None = None) -> int:
    rng = rng or random.Random()
    if sizing == "small":
        mult = 2.2 if threebet else 2.5
    elif sizing == "big":
        mult = 3.5 if threebet else 3.0
    elif sizing == "live":
        if threebet:
            raw = int(current_bet * 3.5)
        else:
            raw = int(current_bet * (11 + rng.randint(0, 4)))
        return min(raw, max_stack)
    else:
        mult = 3.0 if threebet else 2.8
    return min(max(current_bet * 3, int(current_bet * mult)), max_stack)

# ========= main entry =========

def rules_decide(state: GameState, seat: int, difficulty: str = "medium",
                 rng: random.Random | None = None) -> dict:
    """Rule-based decision. Personality is read from the player.

    Thresholds are calibrated for 3-4 players and scaled down for larger tables.
    """
    rng = rng or random.Random()
    p = state.player(seat)
    n_players = len(state.players)
    raw = p.personality or "gto"
    # Standalone live_* personalities map to their base type
    if raw.startswith("live_"):
        base = raw.replace("live_", "").replace("_rules", "")
    else:
        base = raw.replace("_live_rules", "").replace("_rules", "").replace("_live", "")

    raw_cfg = CFG.get(base, CFG["gto"]).get(difficulty, CFG["gto"]["medium"])

    # Scale thresholds for player count. Default CFG is tuned for 3-4 handed;
    # for larger tables we tighten open/call ranges (not 3bet — those stay narrow).
    # Live difficulty uses gentler scaling since real players stay loose even at 8+ handed.
    scale = _player_scale(n_players, is_live=(difficulty == "live"))
    thresh = dict(raw_cfg)
    thresh["open"] = max(2, int(raw_cfg["open"] * scale + 0.5))
    thresh["call"] = max(2, int(raw_cfg["call"] * scale + 0.5))
    # 3bet threshold doesn't scale — it's already very tight (3-9 depending on personality)

    rank = _preflop_rank(str(p.hole_cards[0]), str(p.hole_cards[1]))

    if state.street == Street.PREFLOP:
        return _preflop(state, seat, rank, base, thresh, rng)
    return _postflop(state, seat, base, thresh, rng)


def _player_scale(n: int, is_live: bool = False) -> float:
    """Return a multiplier for CFG open/call thresholds based on table size.
    Live games are looser — scaling is much gentler."""
    if is_live:
        # Live — people don't tighten up nearly as much
        if n <= 4:  return 1.0
        if n <= 6:  return 0.90
        if n <= 8:  return 0.82
        return 0.78
    # Standard
    if n <= 4:      return 1.0
    if n <= 6:      return 0.75
    if n <= 8:      return 0.58
    return 0.50

# ===== preflop =====

def _preflop(state, seat, rank, pers, t, rng):
    p = state.player(seat)
    bb = state.big_blind
    to_call = state.current_bet - p.invested_this_street
    n = len(state.players)
    live = t["size"] == "live"
    unopened = state.current_bet == bb  # nobody has raised yet

    # live-mode late position squeeze: BTN only
    is_late = (seat == state.button)
    cap = p.stack  # can't bet more than we have (the engine adds invested_this_street)

    if live and unopened and is_late and rank <= t["open"] and rng.random() < 0.15:
        huge = min(int(bb * rng.randint(75, 100)), cap)
        return {"action":"raise","amount":huge,"reasoning":"后位 overbet 收池","reasoning_key":"reason.overbet"}

    if unopened:
        if rank <= t["open"]:
            return {"action":"raise","amount":_raise_size(bb, t["size"], max_stack=cap, rng=rng),
                    "reasoning":_say(pers,"open",live,rng),"reasoning_key":"reason.open"}
        return {"action":"fold","amount":0,"reasoning":_say(pers,"fold",live,rng),"reasoning_key":"reason.fold"}

    if rank <= t["3bet"]:
        return {"action":"raise","amount":_raise_size(state.current_bet, t["size"], True, cap, rng),
                "reasoning":_say(pers,"3bet",live,rng),"reasoning_key":"reason.threeBet"}
    if rank <= t["call"]:
        return {"action":"call","amount":to_call,"reasoning":_say(pers,"call",live,rng),"reasoning_key":"reason.call"}
    return {"action":"fold","amount":0,"reasoning":_say(pers,"fold_bet",live,rng),"reasoning_key":"reason.foldBet"}

# ===== postflop =====

def _postflop(state, seat, pers, t, rng):
    p = state.player(seat)
    bb = state.big_blind
    to_call = state.current_bet - p.invested_this_street
    pot = state.pot
    live = t["size"] == "live"

    # hand strength from engine
    all_cards = p.hole_cards + state.board
    if len(all_cards) >= 5:
        rank_tuple, _ = best_hand(all_cards)
        strength = rank_tuple[0]
    else:
        strength = 1

    preflop_agg = any(h.seat == seat and h.action in ("bet","raise")
                       for h in state.history if h.street == Street.PREFLOP)

    # flop c-bet
    if len(state.board) == 3 and preflop_agg and to_call == 0 and rng.random() < t["cbet"]:
        if live:
            pct = rng.choice([0.66, 0.75, 1.0])
        else:
            pct = 0.33 if t["size"]=="small" else (0.66 if t["size"]=="big" else 0.5)
        amt = int(max(bb, pot * pct))
        return {"action":"bet","amount":p.invested_this_street+amt,"reasoning":_say(pers,"cbet",live,rng),"reasoning_key":"reason.cbet"}

    if to_call > 0:
        if strength >= 3:
            return {"action":"call","amount":min(to_call,p.stack),"reasoning":_say(pers,"call",live,rng),"reasoning_key":"reason.call"}
        if strength == 2:
            if pers == "station" or rng.random() < 0.35:
                if to_call <= p.stack:
                    return {"action":"call","amount":to_call,"reasoning":_say(pers,"call",live,rng),"reasoning_key":"reason.call"}
        if pers == "lag" and rng.random() < t["bluff"]:
            amt = int(pot * (1.5 if live else 0.75))
            return {"action":"raise","amount":p.invested_this_street+amt,"reasoning":"极化 raise 施压","reasoning_key":"reason.polarizedRaise"}
        return {"action":"fold","amount":0,"reasoning":_say(pers,"fold_bet",live,rng),"reasoning_key":"reason.foldBet"}

    if strength >= 3 and rng.random() < 0.65:
        pct = 0.75 if live else 0.5
        amt = int(max(bb, pot * pct))
        return {"action":"bet","amount":p.invested_this_street+amt,"reasoning":_say(pers,"value",live,rng),"reasoning_key":"reason.value"}
    if pers == "lag" and rng.random() < t["barrel"]:
        amt = int(pot * 0.66)
        return {"action":"bet","amount":p.invested_this_street+amt,"reasoning":"barrel 继续施压","reasoning_key":"reason.barrel"}

    return {"action":"check","amount":0,"reasoning":_say(pers,"check",live,rng),"reasoning_key":"reason.check"}

DIFFICULTIES = {"easy":"简单","medium":"中等","hard":"困难","live":"线下激进"}

# live-mode extra voice lines (merged at runtime)
VOICE_LIVE = {
    "nit": {
        "open":  ["open", "a hand worth playing live", "raise"],
        "3bet":  ["large value 3-bet", "premium, size up"],
        "cbet":  ["large c-bet", "connected, bet heavy"],
        "value": ["size value up", "pot-sized value"],
    },
    "gto": {
        "open":  ["live-size open", "standard live open"],
        "3bet":  ["large 3-bet", "match the oversized open"],
        "cbet":  ["large c-bet", "favourable board, large bet"],
        "value": ["value extraction", "pot-percentage value"],
    },
    "lag": {
        "open":  ["attack late position", "oversized open", "claim the dead money"],
        "3bet":  ["large pressure 3-bet", "aggressive raise"],
        "cbet":  ["overbet c-bet", "keep applying pressure"],
        "value": ["pot-sized value", "heavy value pressure"],
    },
    "station": {
        "open":  ["raise this one", "playable hand, size up"],
        "3bet":  ["strong hand, large raise"],
        "cbet":  ["connected, bet once"],
        "value": ["pair, bet once"],
    },
}
