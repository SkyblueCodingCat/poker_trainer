"""Personalised training domain for Poker Trainer AI.

This module deliberately has no FastAPI dependencies.  It turns persisted hand
records into a compact leak profile, creates deterministic fallback training
plans, and produces safe template reviews when the cloud model is unavailable.
The same JSON contracts are mirrored by the Flutter client.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from game import Card, best_hand


LEAK_CATALOG: tuple[dict[str, str], ...] = (
    {"id": "excessive_limp", "name": "Passive preflop entries", "short": "Over-limping"},
    {"id": "loose_ep_open", "name": "Loose early-position opens", "short": "Loose EP opens"},
    {"id": "late_under_open", "name": "Missed late-position opens", "short": "Under-opening late"},
    {"id": "cold_call_open", "name": "Cold-calling opens too often", "short": "Cold-calling"},
    {"id": "call_three_bet", "name": "Calling 3-bets too wide", "short": "Wide 3-bet calls"},
    {"id": "overfold_three_bet", "name": "Over-folding versus 3-bets", "short": "3-bet over-fold"},
    {"id": "excessive_flop_cbet", "name": "C-betting too many flops", "short": "Excessive c-bet"},
    {"id": "missed_flop_cbet", "name": "Missing profitable flop c-bets", "short": "Missed c-bet"},
    {"id": "overcall_big_bet", "name": "Calling large bets too often", "short": "Big-bet overcall"},
    {"id": "river_under_value", "name": "Missing river value", "short": "River under-value"},
    {"id": "multiway_bluff", "name": "Bluffing too often multiway", "short": "Multiway bluffing"},
    {"id": "station_sizing", "name": "Betting too small versus calling stations", "short": "Station sizing"},
)

LEAK_BY_ID = {item["id"]: item for item in LEAK_CATALOG}

# The denominator and target error rate are intentionally conservative.  They
# are heuristics for training prioritisation, not claims of solver-optimal play.
LEAK_TARGETS: dict[str, tuple[int, float]] = {
    "excessive_limp": (8, 0.18),
    "loose_ep_open": (8, 0.12),
    "late_under_open": (8, 0.20),
    "cold_call_open": (8, 0.22),
    "call_three_bet": (5, 0.25),
    "overfold_three_bet": (5, 0.65),
    "excessive_flop_cbet": (8, 0.72),
    "missed_flop_cbet": (8, 0.45),
    "overcall_big_bet": (6, 0.28),
    "river_under_value": (5, 0.20),
    "multiway_bluff": (5, 0.18),
    "station_sizing": (5, 0.20),
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def hand_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _hole_class(cards: Iterable[str]) -> tuple[int, int, bool] | None:
    cards = list(cards)
    if len(cards) != 2:
        return None
    ranks = "23456789TJQKA"
    try:
        a, b = ranks.index(cards[0][0]) + 2, ranks.index(cards[1][0]) + 2
    except (ValueError, IndexError):
        return None
    return max(a, b), min(a, b), cards[0][1] == cards[1][1]


def _playable_late(cards: Iterable[str]) -> bool:
    hand = _hole_class(cards)
    if not hand:
        return False
    hi, lo, suited = hand
    return hi == lo or hi >= 12 or (suited and hi >= 10) or (suited and hi - lo <= 2 and hi >= 8)


def _too_loose_early(cards: Iterable[str]) -> bool:
    hand = _hole_class(cards)
    if not hand:
        return False
    hi, lo, suited = hand
    strong = hi == lo and hi >= 7
    strong = strong or hi == 14 and lo >= 10
    strong = strong or suited and ((hi == 13 and lo >= 11) or (hi == 12 and lo >= 11))
    return not strong


def _position(seat: int, button: int, player_count: int) -> str:
    distance = (seat - button) % player_count
    if distance == 0:
        return "BTN"
    if distance == 1:
        return "SB"
    if distance == 2:
        return "BB"
    if distance == player_count - 1:
        return "CO"
    if distance in (3, 4):
        return "EP"
    return "MP"


def _human_seat(hand: dict[str, Any]) -> dict[str, Any] | None:
    seats = hand.get("seats", [])
    return next((seat for seat in seats if seat.get("seat") == 0 or seat.get("name") == "You"), None)


def _rank_strength(hole: list[str], board: list[str]) -> int:
    if len(hole) != 2 or len(board) < 3:
        return 0
    try:
        rank, _ = best_hand([Card(c[0], c[1]) for c in hole + board])
        return rank[0]
    except (ValueError, IndexError):
        return 0


def analyse_hands(records: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> dict[str, dict[str, int]]:
    """Return {leak_id: {opportunities, errors}} from saved hands.

    The detector only scores decisions it can establish from recorded facts.
    Ambiguous spots are skipped instead of manufacturing certainty.
    """
    counts = {item["id"]: {"opportunities": 0, "errors": 0} for item in LEAK_CATALOG}
    for hand, actions in records:
        hero = _human_seat(hand)
        if not hero:
            continue
        hero_seat = int(hero.get("seat", 0))
        player_count = max(2, len(hand.get("seats", [])))
        position = _position(hero_seat, int(hand.get("button_seat", 0)), player_count)
        hole = hero.get("hole_cards") or []
        board = hand.get("board") or []
        pre = [a for a in actions if a.get("street") == "preflop"]
        voluntary = [a for a in pre if not str(a.get("action", "")).startswith("post-")]
        hero_pre = [a for a in voluntary if int(a.get("seat", -1)) == hero_seat]
        first_hero = hero_pre[0] if hero_pre else None
        prior = []
        if first_hero:
            prior = voluntary[:voluntary.index(first_hero)]
        prior_raises = sum(a.get("action") in ("bet", "raise") for a in prior)

        if first_hero and prior_raises == 0:
            counts["excessive_limp"]["opportunities"] += 1
            counts["excessive_limp"]["errors"] += first_hero.get("action") == "call"
            if position == "EP":
                counts["loose_ep_open"]["opportunities"] += 1
                counts["loose_ep_open"]["errors"] += (
                    first_hero.get("action") in ("bet", "raise") and _too_loose_early(hole)
                )
            if position in ("CO", "BTN"):
                counts["late_under_open"]["opportunities"] += 1
                counts["late_under_open"]["errors"] += (
                    first_hero.get("action") == "fold" and _playable_late(hole)
                )

        if first_hero and prior_raises == 1:
            counts["cold_call_open"]["opportunities"] += 1
            counts["cold_call_open"]["errors"] += first_hero.get("action") == "call"
        if first_hero and prior_raises >= 2:
            counts["call_three_bet"]["opportunities"] += 1
            counts["call_three_bet"]["errors"] += first_hero.get("action") == "call"

        hero_open_index = next((i for i, a in enumerate(voluntary)
                                if int(a.get("seat", -1)) == hero_seat
                                and a.get("action") in ("bet", "raise")), None)
        if hero_open_index is not None:
            later = voluntary[hero_open_index + 1:]
            faced = next((i for i, a in enumerate(later)
                          if int(a.get("seat", -1)) != hero_seat
                          and a.get("action") == "raise"), None)
            if faced is not None:
                response = next((a for a in later[faced + 1:]
                                 if int(a.get("seat", -1)) == hero_seat), None)
                if response:
                    counts["overfold_three_bet"]["opportunities"] += 1
                    counts["overfold_three_bet"]["errors"] += response.get("action") == "fold"

        # Was hero the last preflop aggressor and did they see a flop?
        raises = [a for a in voluntary if a.get("action") in ("bet", "raise")]
        flop = [a for a in actions if a.get("street") == "flop"]
        hero_flop = [a for a in flop if int(a.get("seat", -1)) == hero_seat]
        if raises and int(raises[-1].get("seat", -1)) == hero_seat and hero_flop:
            first = hero_flop[0]
            if first.get("action") in ("check", "bet", "raise"):
                is_bet = first.get("action") in ("bet", "raise")
                counts["excessive_flop_cbet"]["opportunities"] += 1
                counts["excessive_flop_cbet"]["errors"] += is_bet
                counts["missed_flop_cbet"]["opportunities"] += 1
                counts["missed_flop_cbet"]["errors"] += not is_bet

        folded: set[int] = set()
        strength = _rank_strength(hole, board)
        station_seats = {
            int(s.get("seat", -1)) for s in hand.get("seats", [])
            if "station" in str(s.get("personality", ""))
        }
        for action in actions:
            seat = int(action.get("seat", -1))
            street = action.get("street")
            act = action.get("action")
            if act == "fold":
                folded.add(seat)
            if seat != hero_seat or street == "preflop":
                continue
            amount = int(action.get("amount", 0) or 0)
            pot_after = int(action.get("pot_after", 0) or 0)
            pot_before = max(1, pot_after - amount)
            if act == "call" and amount / pot_before >= 0.66:
                counts["overcall_big_bet"]["opportunities"] += 1
                counts["overcall_big_bet"]["errors"] += strength <= 1
            if street == "river" and act == "check" and strength >= 2:
                counts["river_under_value"]["opportunities"] += 1
                counts["river_under_value"]["errors"] += 1
            active = player_count - len(folded)
            if act in ("bet", "raise") and active >= 3:
                counts["multiway_bluff"]["opportunities"] += 1
                counts["multiway_bluff"]["errors"] += strength <= 1
            if act in ("bet", "raise") and station_seats - folded and strength >= 2:
                counts["station_sizing"]["opportunities"] += 1
                counts["station_sizing"]["errors"] += amount / pot_before < 0.5
    return counts


def build_leak_scores(records: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> list[dict[str, Any]]:
    counts = analyse_hands(records)
    scores: list[dict[str, Any]] = []
    for leak in LEAK_CATALOG:
        leak_id = leak["id"]
        opportunities = counts[leak_id]["opportunities"]
        errors = counts[leak_id]["errors"]
        min_sample, target_rate = LEAK_TARGETS[leak_id]
        observed = errors / opportunities if opportunities else 0.0
        confidence = min(1.0, opportunities / min_sample)
        excess = max(0.0, observed - target_rate)
        severity = min(100, round((excess / max(0.12, 1 - target_rate)) * 100 * confidence))
        # One observed error is still useful for early onboarding, but it is
        # explicitly marked low confidence.
        if errors and severity == 0:
            severity = min(12, round(12 * confidence))
        scores.append({
            "leak_id": leak_id,
            "name": leak["name"],
            "short_name": leak["short"],
            "opportunity_count": opportunities,
            "error_count": errors,
            "error_rate": round(observed, 3),
            "severity": severity,
            "confidence": round(confidence, 3),
            "trend": "insufficient_data",
            "last_tested_at": None,
        })
    return sorted(scores, key=lambda item: (item["severity"], item["error_count"]), reverse=True)


def build_profile(installation_id: str,
                  records: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> dict[str, Any]:
    sample_size = len(records)
    leaks = build_leak_scores(records)
    return {
        "installation_id": installation_id,
        "locale": "en-US",
        "sample_size": sample_size,
        "baseline_target": 30,
        "baseline_progress": min(1.0, round(sample_size / 30, 3)),
        "baseline_complete": sample_size >= 30,
        "game_config": {"variant": "NLHE", "players": 8, "stack_bb": 150, "currency": "BB"},
        "goals": ["Find costly leaks", "Build repeatable decisions", "Verify improvement"],
        "leak_scores": leaks,
    }


SCENARIO_LIBRARY: dict[str, dict[str, Any]] = {
    "excessive_limp": {"title": "Raise or release", "position": "MP", "focus": "Enter unopened pots with initiative."},
    "loose_ep_open": {"title": "Early-position discipline", "position": "UTG", "focus": "Protect your range when the whole table remains."},
    "late_under_open": {"title": "Claim the late seats", "position": "CO", "focus": "Recognise profitable unopened late-position spots."},
    "cold_call_open": {"title": "No comfortable middle", "position": "HJ", "focus": "Choose a clear 3-bet or fold response."},
    "call_three_bet": {"title": "Respect the re-raise", "position": "CO", "focus": "Defend versus a 3-bet with a disciplined range."},
    "overfold_three_bet": {"title": "Defend enough", "position": "BTN", "focus": "Keep robust hands in your continue range."},
    "excessive_flop_cbet": {"title": "Check the wrong boards", "position": "BTN", "focus": "Use board and range interaction before c-betting."},
    "missed_flop_cbet": {"title": "Take the clean stab", "position": "CO", "focus": "Identify high-fold-equity single-raised pots."},
    "overcall_big_bet": {"title": "Big bet, narrow range", "position": "BB", "focus": "Compare bluff-catchers with pot odds and blockers."},
    "river_under_value": {"title": "One more street", "position": "BTN", "focus": "Find thin value against worse made hands."},
    "multiway_bluff": {"title": "Multiway honesty", "position": "CO", "focus": "Reduce bluffs as ranges multiply."},
    "station_sizing": {"title": "Charge the caller", "position": "HJ", "focus": "Use larger value sizes versus inelastic callers."},
}


def generate_plan(profile: dict[str, Any], *, advanced: bool = False,
                  now: datetime | None = None) -> dict[str, Any]:
    now = now or utc_now()
    ranked = [leak for leak in profile.get("leak_scores", []) if leak["severity"] > 0]
    if not ranked:
        ranked = profile.get("leak_scores", [])[:3]
    targets = [item["leak_id"] for item in ranked[:3]] or ["excessive_limp"]
    drills = []
    for day in range(1, 8):
        leak_id = targets[(day - 1) % len(targets)]
        template = SCENARIO_LIBRARY[leak_id]
        drills.append({
            "scenario_id": f"{leak_id}-d{day}",
            "template_id": leak_id,
            "day": day,
            "title": template["title"],
            "game_config": {"players": 8, "stack_bb": 100 if day % 3 == 0 else 150, "currency": "BB"},
            "hero_position": template["position"],
            "hero_hand_class": "weighted target range",
            "opponent_profiles": ["live_lag_rules", "live_station_rules", "live_nit_rules"],
            "setup_constraints": ["training scenario", "decision appears within 3 hands"],
            "success_criteria": "Make 3 sound target decisions in a row",
            "feedback_focus": template["focus"],
            "estimated_minutes": 8 if advanced else 6,
        })
    digest = hashlib.sha1((profile["installation_id"] + iso(now)[:10] + ":".join(targets)).encode()).hexdigest()[:12]
    return {
        "plan_id": f"plan_{digest}",
        "version": "2026.07.1",
        "created_at": iso(now),
        "expires_at": iso(now + timedelta(days=7)),
        "target_leaks": targets,
        "drills": drills,
        "retest_rules": {"minimum_decisions": 12, "pass_error_reduction": 0.25, "retest_day": 7},
        "source": "adaptive_fallback",
    }


def template_review(payload: dict[str, Any], target_leak: str | None = None,
                    locale: str = "en") -> dict[str, Any]:
    facts = payload.get("engine_facts") or {}
    action = facts.get("hero_action") or "your decision"
    street = facts.get("street") or "the hand"
    leak = LEAK_BY_ID.get(target_leak or "")
    focus = SCENARIO_LIBRARY.get(target_leak or "", {}).get(
        "focus", "Compare the action with position, range strength and the price being offered."
    )
    verdict = "review" if not facts.get("verdict") else str(facts["verdict"])
    if locale == "zh-CN":
        action_names = {"fold": "弃牌", "check": "过牌", "call": "跟注", "bet": "下注", "raise": "加注"}
        street_names = {"preflop": "翻牌前", "flop": "翻牌", "turn": "转牌", "river": "河牌", "hand": "本手牌"}
        return {
            "facts": facts,
            "key_decision": f"{street_names.get(str(street), str(street))}：{action_names.get(str(action), str(action))}",
            "verdict": "复盘" if verdict == "review" else verdict,
            "explanation": (
                "这份模板复盘仅使用引擎事实。请结合位置、范围强度和当前价格评估该行动。"
                "它是训练启发，不是实时牌局答案。"
            ),
            "recommendation": "重放这个场景三次，并在行动前说出范围依据。",
            "confidence": 0.62 if facts else 0.35,
            "model_version": "template-2026.07.1",
            "prompt_version": "review-v1-zh-CN",
        }
    return {
        "facts": facts,
        "key_decision": f"{street.title()}: {action}",
        "verdict": verdict,
        "explanation": (
            f"This template review uses engine facts only. {focus} "
            "Treat the recommendation as a training heuristic, not a real-time answer."
        ),
        "recommendation": f"Replay this spot three times and verbalise the range reason before acting.{(' Focus: ' + leak['short']) if leak else ''}",
        "confidence": 0.62 if facts else 0.35,
        "model_version": "template-2026.07.1",
        "prompt_version": "review-v1",
    }


def quota_for(tier: str) -> dict[str, int]:
    if tier == "internal":
        return {
            "deep_reviews_monthly": 200,
            "director_plans_monthly": 100,
            "daily_drills": 999,
        }
    if tier == "pro":
        return {"deep_reviews_monthly": 30, "director_plans_monthly": 30, "daily_drills": 999}
    return {"deep_reviews_monthly": 3, "director_plans_monthly": 1, "daily_drills": 3}


def confidence_label(score: float) -> str:
    if score >= 0.75:
        return "high"
    if score >= 0.4:
        return "building"
    return "early signal"
