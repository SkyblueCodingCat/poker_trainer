"""Per-hand stats inference.

Given a finished GameState, walk the action history and produce each player's
contribution to the standard tracking stats. The web layer accumulates these
into session totals.

All stats are tracked as (numerator, denominator) pairs so they compose
across hands by simple addition.

The inference function is type-agnostic — it only reads .players, .history,
.board, .revealed_cards. So we have two entry points:
  - compute_hand_stats(GameState, ...): live path, called when a hand ends.
  - compute_hand_stats_from_record(hand_dict, actions_list): replay path,
    called when reconstructing stats from the SQLite DB.
The replay path uses _StateView shims to look like a GameState.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, List

from game import GameState, Street


@dataclass
class PlayerHandStats:
    """One hand's contribution to a single player's running totals."""
    seat: int
    name: str
    personality: str  # "human", "nit", "gto", etc

    # counts (numerator/denominator pairs sum across hands)
    hands_dealt: int = 0          # 1 if dealt cards, 0 if sitting out
    vpip_num: int = 0             # voluntarily put $ in preflop
    pfr_num: int = 0              # was a preflop raiser
    three_bet_num: int = 0
    three_bet_opp: int = 0        # had a chance to 3bet (faced an open before any 3bet, hadn't acted voluntarily yet)
    faced_three_bet: int = 0
    folded_to_three_bet: int = 0
    cbet_flop_num: int = 0
    cbet_flop_opp: int = 0        # was last preflop aggressor + saw flop
    saw_flop: int = 0
    went_to_showdown: int = 0
    chips_won: int = 0            # +/- chips this hand (final stack delta)


def compute_hand_stats(state: GameState, starting_stacks: List[int]) -> List[PlayerHandStats]:
    """Walk the history of a finished hand and produce per-player stats.

    starting_stacks[i] = chips player i had at the start of the hand (before
    blinds). Used to compute chips_won.
    """
    n = len(state.players)
    out = [
        PlayerHandStats(
            seat=i,
            name=state.players[i].name,
            personality=state.players[i].personality or "human",
        )
        for i in range(n)
    ]

    # everyone dealt-in and chips delta
    for i, p in enumerate(state.players):
        out[i].hands_dealt = 1
        out[i].chips_won = p.stack - starting_stacks[i]

    # ------ preflop pass: VPIP, PFR, 3Bet ------
    pf_actions = [h for h in state.history if h.street == Street.PREFLOP and not h.action.startswith("post-")]

    # detect: who was first voluntary aggressor (open raiser),
    # then who 3bet (next raise after an open).
    first_raiser = None  # seat
    second_raiser = None  # 3bet
    raise_count_pf = 0
    seats_facing_open_before_acting: set = set()  # seats that had a chance to 3bet but didn't yet

    # Walk preflop actions in order
    voluntarily_acted: set = set()
    for h in pf_actions:
        seat = h.seat
        # before this seat acts, did they face an open raise (and no 3bet yet)?
        if first_raiser is not None and second_raiser is None and seat not in voluntarily_acted and seat != first_raiser:
            out[seat].three_bet_opp += 1

        if h.action == "fold":
            voluntarily_acted.add(seat)
            # facing 3bet?
            if second_raiser is not None and seat != second_raiser:
                if seat == first_raiser:
                    out[seat].folded_to_three_bet += 1
            continue

        # check is voluntary but doesn't put $ in (only the BB checking option preflop)
        # call/bet/raise = puts chips in voluntarily
        if h.action in ("call", "bet", "raise"):
            out[seat].vpip_num = 1  # max once per hand
        voluntarily_acted.add(seat)

        if h.action in ("bet", "raise"):
            raise_count_pf += 1
            out[seat].pfr_num = 1
            if first_raiser is None:
                first_raiser = seat
            elif second_raiser is None:
                second_raiser = seat
                out[seat].three_bet_num = 1
                # the original raiser is now facing a 3bet
                if first_raiser is not None:
                    out[first_raiser].faced_three_bet = 1
                # also any other player who already called the open and now faces a 3bet
                # (we don't track squeeze separately here)

    # ------ flop pass: c-bet & saw flop ------
    if any(h.street == Street.FLOP for h in state.history) or state.board:
        # seats that didn't fold preflop saw the flop
        # however our state already has folded set — but we want "saw flop in this hand"
        # easier: any non-folded player at start-of-flop who isn't all-in-without-flop
        # Simpler approximation: anyone whose last preflop action wasn't fold and they have hole cards
        non_folded_pf = set(range(n))
        for h in pf_actions:
            if h.action == "fold":
                non_folded_pf.discard(h.seat)
        for s in non_folded_pf:
            out[s].saw_flop = 1

        # c-bet opportunity: last preflop aggressor (if exists) + saw flop
        last_pf_aggressor = second_raiser if second_raiser is not None else first_raiser
        if last_pf_aggressor is not None and last_pf_aggressor in non_folded_pf:
            out[last_pf_aggressor].cbet_flop_opp = 1
            # did they bet/raise on the flop as the first action?
            flop_actions = [h for h in state.history if h.street == Street.FLOP]
            for h in flop_actions:
                if h.seat == last_pf_aggressor:
                    if h.action in ("bet", "raise"):
                        out[last_pf_aggressor].cbet_flop_num = 1
                    break  # only first action by them counts
                if h.action in ("bet", "raise"):
                    # someone donk-bet into them; c-bet opp lost
                    break

    # ------ showdown ------
    if state.revealed_cards:
        for seat in state.revealed_cards.keys():
            out[seat].went_to_showdown = 1

    return out


@dataclass
class CumulativeStats:
    """Session-level totals for a single player. All fields are cumulative
    counters; percentages are derived on read."""
    seat: int
    name: str
    personality: str
    hands: int = 0
    vpip_num: int = 0
    pfr_num: int = 0
    three_bet_num: int = 0
    three_bet_opp: int = 0
    faced_three_bet: int = 0
    folded_to_three_bet: int = 0
    cbet_flop_num: int = 0
    cbet_flop_opp: int = 0
    saw_flop: int = 0
    went_to_showdown: int = 0
    chips_won: int = 0  # cumulative chip delta from starting stacks across hands

    def add(self, h: PlayerHandStats) -> None:
        self.hands += h.hands_dealt
        self.vpip_num += h.vpip_num
        self.pfr_num += h.pfr_num
        self.three_bet_num += h.three_bet_num
        self.three_bet_opp += h.three_bet_opp
        self.faced_three_bet += h.faced_three_bet
        self.folded_to_three_bet += h.folded_to_three_bet
        self.cbet_flop_num += h.cbet_flop_num
        self.cbet_flop_opp += h.cbet_flop_opp
        self.saw_flop += h.saw_flop
        self.went_to_showdown += h.went_to_showdown
        self.chips_won += h.chips_won

    def to_dict(self, big_blind: int = 2) -> dict:
        def pct(num: int, den: int) -> float | None:
            if den == 0:
                return None
            return round(100.0 * num / den, 1)
        bb_per_100 = None
        if self.hands > 0 and big_blind > 0:
            bb_per_100 = round(100.0 * self.chips_won / (self.hands * big_blind), 1)
        return {
            "key": f"seat:{self.seat}",
            "seat": self.seat,
            "name": self.name,
            "personality": self.personality,
            "hands": self.hands,
            "chips_won": self.chips_won,
            "bb_per_100": bb_per_100,
            "vpip": pct(self.vpip_num, self.hands),
            "pfr": pct(self.pfr_num, self.hands),
            "three_bet": pct(self.three_bet_num, self.three_bet_opp),
            "fold_to_three_bet": pct(self.folded_to_three_bet, self.faced_three_bet),
            "cbet_flop": pct(self.cbet_flop_num, self.cbet_flop_opp),
            "wtsd": pct(self.went_to_showdown, self.saw_flop),
            "raw": {
                "vpip_num": self.vpip_num,
                "pfr_num": self.pfr_num,
                "three_bet_num": self.three_bet_num,
                "three_bet_opp": self.three_bet_opp,
                "faced_three_bet": self.faced_three_bet,
                "folded_to_three_bet": self.folded_to_three_bet,
                "cbet_flop_num": self.cbet_flop_num,
                "cbet_flop_opp": self.cbet_flop_opp,
                "saw_flop": self.saw_flop,
                "went_to_showdown": self.went_to_showdown,
            },
        }


class StatsTracker:
    """Session container — tracks cumulative stats by stable seat identity.

    The dealer button rotates, but players keep their seats for a session.
    Names are display labels and may repeat, so they are not valid identities.
    """
    def __init__(self) -> None:
        self.players: Dict[int, CumulativeStats] = {}
        # timeline: per-hand snapshot of every player. Each entry is
        # {"hand": int, "snapshots": {"seat:N" -> {chips_won, vpip, pfr, ...}}}
        # The student (human) timeline is what the chart uses, but we store all.
        self.timeline: List[dict] = []

    def record_hand(self, hand_stats: List[PlayerHandStats]) -> None:
        for h in hand_stats:
            cum = self.players.setdefault(
                h.seat,
                CumulativeStats(
                    seat=h.seat, name=h.name, personality=h.personality,
                ),
            )
            cum.add(h)
        # take a snapshot now (after applying this hand)
        snap = {}
        for seat, cum in self.players.items():
            snap[f"seat:{seat}"] = {
                "chips_won": cum.chips_won,
                "vpip": _safe_pct(cum.vpip_num, cum.hands),
                "pfr": _safe_pct(cum.pfr_num, cum.hands),
                "wtsd": _safe_pct(cum.went_to_showdown, cum.saw_flop),
            }
        hand_idx = max((cum.hands for cum in self.players.values()), default=0)
        self.timeline.append({"hand": hand_idx, "snapshots": snap})

    def reset(self) -> None:
        self.players.clear()
        self.timeline.clear()

    def snapshot(self, big_blind: int = 2) -> dict:
        return {
            "players": [
                self.players[seat].to_dict(big_blind) for seat in sorted(self.players)
            ],
            # API callers may mutate/serialize this after releasing a runtime
            # lock, so never expose the tracker's live list or nested entries.
            "timeline": copy.deepcopy(self.timeline),
        }


def _safe_pct(num: int, den: int) -> float | None:
    if den == 0:
        return None
    return round(100.0 * num / den, 1)


# ===== replay path: reconstruct stats from DB records =====

@dataclass
class _PlayerView:
    name: str
    personality: str
    stack: int  # = ending_stack (for chips_won calc compatibility)


@dataclass
class _ActionView:
    seat: int
    name: str
    street: Street
    action: str


@dataclass
class _StateView:
    """Looks like just enough of GameState that compute_hand_stats can chew it."""
    players: list
    history: list
    board: list
    revealed_cards: dict


def compute_hand_stats_from_record(hand: dict, actions: list[dict]) -> List[PlayerHandStats]:
    """Reconstruct per-player stats contribution from a DB hand record.

    `hand` is a row from the `hands` table (with `seats` and `winners` already
    JSON-decoded). `actions` is the matching list from the `actions` table.
    """
    # Build players in seat order. The DB stores seats as a list of dicts
    # with {seat, name, personality, hole_cards, starting_stack, ending_stack, chips_won}.
    seats_sorted = sorted(hand["seats"], key=lambda s: s["seat"])
    players = [
        _PlayerView(
            name=s["name"],
            personality=s["personality"] or "human",
            stack=s["ending_stack"],
        )
        for s in seats_sorted
    ]
    starting_stacks = [s["starting_stack"] for s in seats_sorted]

    # Build history with Street enum
    history = []
    for a in actions:
        try:
            street = Street(a["street"])
        except ValueError:
            continue  # unknown street tag
        history.append(_ActionView(
            seat=a["seat"], name=a["name"], street=street, action=a["action"],
        ))

    # Revealed cards: any seat in the showdown (those with non-empty hole_cards
    # at hand end AND not folded — we approximate by "has hole_cards in seats AND
    # is in winners or made it to showdown"). Simpler: replay state.revealed_cards
    # is set when there was a showdown — we infer from board length + non-folded
    # players. The action history tells us who folded.
    folded_seats = {a["seat"] for a in actions if a["action"] == "fold"}
    non_folded = {s["seat"] for s in seats_sorted if s["seat"] not in folded_seats}
    revealed = {}
    if len(non_folded) >= 2 and hand["board"] and len(hand["board"]) >= 3:
        # genuine showdown
        for s in seats_sorted:
            if s["seat"] in non_folded and s.get("hole_cards"):
                revealed[s["seat"]] = s["hole_cards"]

    state = _StateView(
        players=players,
        history=history,
        board=hand["board"] or [],
        revealed_cards=revealed,
    )
    return compute_hand_stats(state, starting_stacks)
