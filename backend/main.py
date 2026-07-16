"""FastAPI server for the per-installation poker trainer."""
from __future__ import annotations

import asyncio
import copy
import logging
import secrets
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)
except ImportError:
    pass

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai_player
import db
from cloud_api import resolve_installation, router as cloud_router
from game import (
    GameState, Player, Street, apply_action, legal_actions, start_new_hand, view_for,
)
from personalities import PERSONALITIES, PERSONALITY_LABELS
from runtime import (
    AiFlight, CoachFlight, CoachFlightFailure, RuntimeCapacityError,
    RuntimeConfig, RuntimeRegistry, TableRuntime, validate_single_worker_environment,
)
from stats import StatsTracker, compute_hand_stats, compute_hand_stats_from_record


HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent / "frontend"
DATA_DIR = HERE.parent / "data"
DB_PATH = DATA_DIR / "poker.db"
HUMAN_SEAT = 0
COACH_UNAVAILABLE_DETAIL = "Coach review temporarily unavailable"
INCOMPLETE_HAND_ERROR_CODE = "INCOMPLETE_HAND_CONFLICT"
COACH_LOGGER = logging.getLogger("poker_trainer.coach")

DEFAULT_LINEUPS = {
    4: ["nit", "gto", "lag"],
    6: ["live_lag", "live_station", "live_nit", "live_lag", "live_station"],
    8: [
        "live_lag_rules", "live_station_rules", "live_nit_rules", "gto_rules",
        "lag_rules", "station_rules", "nit_rules",
    ],
}

PUBLIC_SESSION_FIELDS = (
    "id", "started_at", "opponents", "small_blind", "big_blind",
    "starting_stack", "player_count", "train_mode", "hand_count",
    "you_chips_won", "last_stacks", "last_button_seat", "last_hand_number",
)


def _new_runtime(identity: Optional[str]) -> TableRuntime:
    runtime = TableRuntime(identity=identity)
    runtime.opponent_personalities = list(DEFAULT_LINEUPS[8])
    return runtime


_runtime_config = RuntimeConfig()
_registry = RuntimeRegistry(_runtime_config, runtime_factory=_new_runtime)

app = FastAPI(title="Poker Trainer")
app.include_router(cloud_router)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.on_event("startup")
def on_startup() -> None:
    global _runtime_config, _registry
    validate_single_worker_environment()
    config = RuntimeConfig.from_env()
    db.init(DB_PATH)
    _runtime_config = config
    _registry = RuntimeRegistry(config, runtime_factory=_new_runtime)


@app.on_event("shutdown")
def on_shutdown() -> None:
    _registry.clear()
    db.close()


def _reset_runtime_registry_for_tests(
    config: Optional[RuntimeConfig] = None,
) -> RuntimeRegistry:
    """Replace volatile state while retaining the current DB (restart simulation)."""
    global _runtime_config, _registry
    _runtime_config = config or RuntimeConfig()
    _registry = RuntimeRegistry(_runtime_config, runtime_factory=_new_runtime)
    return _registry


def _api_identity(raw: Optional[str]) -> Optional[str]:
    return resolve_installation(raw, required=False)


@contextmanager
def _borrow_runtime(
    identity: Optional[str], *, create: bool = True,
) -> Iterator[Optional[TableRuntime]]:
    try:
        with _registry.borrow(identity, create=create) as runtime:
            yield runtime
    except RuntimeCapacityError as exc:
        raise HTTPException(503, str(exc)) from exc


def _public_session_payload(session: dict) -> dict:
    return {field: session[field] for field in PUBLIC_SESSION_FIELDS if field in session}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _coach_internal_failure(stage: str, exc: BaseException) -> CoachFlightFailure:
    """Log one sanitized leader-side event and return the stable public error."""
    COACH_LOGGER.error(
        "event=coach_review_failure stage=%s error_type=%s correlation_id=%s",
        stage,
        type(exc).__name__,
        secrets.token_hex(8),
    )
    return CoachFlightFailure(500, COACH_UNAVAILABLE_DETAIL)


def _stats_for_session(
    session_id: int, identity: Optional[str],
) -> Optional[StatsTracker]:
    records = db.all_hands_with_actions_for_session_owner(session_id, identity)
    if records is None:
        return None
    tracker = StatsTracker()
    for hand, actions in records:
        try:
            tracker.record_hand(compute_hand_stats_from_record(hand, actions))
        except Exception as exc:
            print(f"[stats replay] skipping hand {hand.get('id')}: {exc!r}")
    return tracker


def _reject_ai_in_flight(runtime: TableRuntime) -> None:
    if runtime.ai_in_flight is not None:
        raise HTTPException(409, "An AI decision is already in progress for this table")


def _make_players(
    runtime: TableRuntime,
    stacks: Optional[list[int]] = None,
    opponents: Optional[list[str]] = None,
) -> list[Player]:
    opponent_keys = opponents or runtime.opponent_personalities
    count = len(opponent_keys) + 1
    stack_values = stacks or ([runtime.starting_stack_amount] * count)
    if len(stack_values) < count:
        stack_values = [runtime.starting_stack_amount] * count
    for personality in opponent_keys:
        if personality not in PERSONALITIES:
            raise ValueError(f"unknown personality {personality!r}")
    players = [Player(name="You", is_human=True, personality=None, stack=stack_values[0])]
    for index, personality in enumerate(opponent_keys):
        players.append(Player(
            name=PERSONALITY_LABELS[personality]["name"],
            is_human=False,
            personality=personality,
            stack=stack_values[index + 1],
        ))
    return players


def _auto_rebuy_ai(runtime: TableRuntime, stacks: list[int]) -> list[int]:
    return [
        stack if (seat == HUMAN_SEAT or stack > 0) else runtime.starting_stack_amount
        for seat, stack in enumerate(stacks)
    ]


def _ensure_state_locked(runtime: TableRuntime) -> None:
    if runtime.state is not None:
        return
    had_persisted_session = db.has_sessions_for_owner(runtime.identity)
    if runtime.session_id is None:
        runtime.session_id = db.create_session(
            opponents=list(runtime.opponent_personalities),
            small_blind=10,
            big_blind=20,
            starting_stack=runtime.starting_stack_amount,
            player_count=runtime.player_count,
            train_mode=runtime.train_mode,
            installation_id=runtime.identity,
        )
    if had_persisted_session and runtime.runtime_notice is None:
        runtime.runtime_notice = {
            "reason": "process_restart",
            "incomplete_hand_discarded": None,
            "completed_hands_preserved": True,
        }
    players = _make_players(runtime)
    runtime.starting_stacks = [player.stack for player in players]
    runtime.hand_started_at = _now()
    runtime.state = start_new_hand(
        players, button=runtime.button, hand_number=1, rng=runtime.rng,
    )
    runtime.mutation_version += 1


def _record_completed_hand_locked(runtime: TableRuntime) -> None:
    """Synchronously persist first; update live stats/idempotency only after commit."""
    state = runtime.state
    if state is None or state.street != Street.HAND_OVER:
        return
    if getattr(state, "_stats_recorded", False):
        return
    if runtime.session_id is None:
        raise HTTPException(500, "completed hand has no session")

    hand_stats = compute_hand_stats(state, runtime.starting_stacks)
    seats_payload = [
        {
            "seat": seat,
            "name": player.name,
            "personality": player.personality,
            "hole_cards": [str(card) for card in player.hole_cards],
            "starting_stack": runtime.starting_stacks[seat],
            "ending_stack": player.stack,
            "chips_won": player.stack - runtime.starting_stacks[seat],
        }
        for seat, player in enumerate(state.players)
    ]
    ai_log = getattr(state, "_ai_log", {}) or {}
    actions_payload = [
        {
            "street": action.street.value,
            "seat": action.seat,
            "name": action.name,
            "action": action.action,
            "amount": action.amount,
            "to_amount": action.to_amount,
            "pot_after": action.pot_after,
            "ai_reasoning": ai_log.get(index),
        }
        for index, action in enumerate(state.history)
    ]
    hand_id = db.insert_hand_and_actions_for_owner(
        session_id=runtime.session_id,
        installation_id=runtime.identity,
        hand_number=state.hand_number,
        started_at=runtime.hand_started_at or _now(),
        button_seat=state.button,
        board=[str(card) for card in state.board],
        pot=sum(seat["chips_won"] for seat in seats_payload if seat["chips_won"] > 0),
        winners=copy.deepcopy(state.winners),
        seats=seats_payload,
        actions=actions_payload,
    )
    if hand_id is None:
        raise HTTPException(404, "session not found")
    runtime.stats.record_hand(hand_stats)
    state.__dict__["_stats_recorded"] = True
    state.__dict__["_db_hand_id"] = hand_id


def _state_payload_locked(
    runtime: TableRuntime, *, consume_notice: bool = False,
) -> dict:
    state = runtime.state
    if state is None:
        raise HTTPException(500, "table state is unavailable")
    payload = view_for(state, HUMAN_SEAT)
    if state.to_act == HUMAN_SEAT and state.street not in (Street.SHOWDOWN, Street.HAND_OVER):
        payload["your_legal_actions"] = legal_actions(state, HUMAN_SEAT)
    else:
        payload["your_legal_actions"] = None
    payload["ai_to_act"] = (
        state.to_act
        if state.to_act != HUMAN_SEAT and state.street not in (Street.SHOWDOWN, Street.HAND_OVER)
        else None
    )
    payload["ai_reasoning"] = getattr(state, "_ai_log", {}) or {}
    payload["ai_reasoning_keys"] = getattr(state, "_ai_reasoning_key_log", {}) or {}
    payload["train_mode"] = runtime.train_mode
    payload["player_count"] = len(state.players)
    payload["session_id"] = runtime.session_id
    if consume_notice:
        notice = runtime.consume_notice()
        if notice:
            payload["runtime_notice"] = notice
    return copy.deepcopy(payload)


def _apply_ai_decision_locked(
    runtime: TableRuntime, seat: int, decision: dict,
) -> dict:
    state = runtime.state
    if state is None:
        raise HTTPException(409, "table changed while AI was deciding")
    decision = dict(decision)
    try:
        apply_action(state, seat, decision["action"], decision.get("amount", 0))
    except (KeyError, ValueError) as exc:
        legal = legal_actions(state, seat)
        types = {action["type"] for action in legal["actions"]}
        fallback = "check" if "check" in types else "fold"
        apply_action(state, seat, fallback)
        decision["action"] = fallback
        decision["amount"] = 0
        decision["reasoning"] = f"(parse error: {exc}; defaulted)"
        decision["reasoning_key"] = "reason.parseFallback"
    ai_log = getattr(state, "_ai_log", None)
    if ai_log is None:
        ai_log = {}
        state.__dict__["_ai_log"] = ai_log
    ai_log[len(state.history) - 1] = decision.get("reasoning", "(silent)")
    ai_key_log = getattr(state, "_ai_reasoning_key_log", None)
    if ai_key_log is None:
        ai_key_log = {}
        state.__dict__["_ai_reasoning_key_log"] = ai_key_log
    if decision.get("reasoning_key"):
        ai_key_log[len(state.history) - 1] = decision["reasoning_key"]
    runtime.mutation_version += 1
    _record_completed_hand_locked(runtime)
    payload = _state_payload_locked(runtime)
    payload["last_ai"] = {
        "seat": seat,
        "name": state.players[seat].name,
        "action": decision["action"],
        "amount": decision.get("amount", 0),
        "reasoning": decision.get("reasoning", "(silent)"),
        "reasoning_key": decision.get("reasoning_key"),
    }
    return copy.deepcopy(payload)


class ActionRequest(BaseModel):
    action: str
    amount: int = 0


class NewGameRequest(BaseModel):
    opponents: Optional[list[str]] = None
    player_count: int = 4
    train_mode: bool = False
    abandon_current_hand: bool = False


@app.post("/api/new-game")
def new_game(
    req: Optional[NewGameRequest] = None,
    x_installation_id: Optional[str] = Header(default=None),
):
    identity = _api_identity(x_installation_id)
    request = req or NewGameRequest()
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            if runtime.has_unfinished_hand() and not request.abandon_current_hand:
                raise HTTPException(
                    409,
                    "Current hand is unfinished; confirm abandon_current_hand=true",
                    headers={"X-Poker-Error-Code": INCOMPLETE_HAND_ERROR_CODE},
                )
            if runtime.state is not None and runtime.state.street == Street.HAND_OVER:
                _record_completed_hand_locked(runtime)
            player_count = request.player_count or (6 if request.train_mode else 4)
            if player_count not in DEFAULT_LINEUPS:
                raise HTTPException(400, "player_count must be 4, 6, or 8")
            if request.opponents:
                if len(request.opponents) != player_count - 1:
                    raise HTTPException(
                        400,
                        f"player_count={player_count} requires {player_count - 1} opponents",
                    )
                unknown = [key for key in request.opponents if key not in PERSONALITIES]
                if unknown:
                    raise HTTPException(400, f"unknown personality: {unknown[0]}")
                opponents = list(request.opponents)
            else:
                opponents = list(DEFAULT_LINEUPS[player_count])

            session_id = db.create_session(
                opponents=opponents,
                small_blind=10,
                big_blind=20,
                starting_stack=runtime.starting_stack_amount,
                player_count=player_count,
                train_mode=request.train_mode,
                installation_id=identity,
            )
            runtime.state = None
            runtime.session_id = session_id
            runtime.button = 0
            runtime.stats = StatsTracker()
            runtime.opponent_personalities = opponents
            runtime.player_count = player_count
            runtime.train_mode = request.train_mode
            players = _make_players(runtime)
            runtime.starting_stacks = [player.stack for player in players]
            runtime.hand_started_at = _now()
            runtime.state = start_new_hand(
                players, button=0, hand_number=1, rng=runtime.rng,
            )
            runtime.mutation_version += 1
            return _state_payload_locked(runtime)


@app.get("/api/personalities")
def list_personalities(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    current = None
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is not None:
            with runtime.lock:
                if runtime.state is not None:
                    current = list(runtime.opponent_personalities)
    return {
        "personalities": [
            {"key": key, **PERSONALITY_LABELS[key]} for key in PERSONALITIES
        ],
        "current": current,
    }


@app.post("/api/new-hand")
def new_hand(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is None:
            raise HTTPException(409, "No active table; start a new game first")
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            if runtime.state is None:
                raise HTTPException(409, "No active table; start a new game first")
            if runtime.state.street != Street.HAND_OVER:
                raise HTTPException(409, "Current hand is unfinished")
            _record_completed_hand_locked(runtime)
            stacks = _auto_rebuy_ai(runtime, [p.stack for p in runtime.state.players])
            if all(stack == 0 for stack in stacks):
                raise HTTPException(400, "all players busted")
            count = len(stacks)
            runtime.button = (runtime.state.button + 1) % count
            while stacks[runtime.button] == 0:
                runtime.button = (runtime.button + 1) % count
            hand_number = (runtime.state.hand_number or 0) + 1
            players = _make_players(runtime, stacks)
            runtime.starting_stacks = [player.stack for player in players]
            runtime.hand_started_at = _now()
            runtime.state = start_new_hand(
                players, button=runtime.button, hand_number=hand_number, rng=runtime.rng,
            )
            runtime.mutation_version += 1
            return _state_payload_locked(runtime)


@app.post("/api/rebuy")
def rebuy(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            _ensure_state_locked(runtime)
            you = runtime.state.players[HUMAN_SEAT]
            if you.stack > 0:
                raise HTTPException(400, f"你还剩 ${you.stack}，不需要借筹码")
            you.stack = runtime.starting_stack_amount
            you.folded = False
            you.invested_this_street = 0
            if runtime.starting_stacks:
                runtime.starting_stacks[HUMAN_SEAT] = runtime.starting_stack_amount
            runtime.mutation_version += 1
            return _state_payload_locked(runtime)


@app.get("/api/state")
def get_state(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            _ensure_state_locked(runtime)
            return _state_payload_locked(runtime, consume_notice=True)


@app.post("/api/action")
def human_action(
    req: ActionRequest,
    x_installation_id: Optional[str] = Header(default=None),
):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            _ensure_state_locked(runtime)
            if runtime.state.to_act != HUMAN_SEAT:
                raise HTTPException(400, "not your turn")
            try:
                apply_action(runtime.state, HUMAN_SEAT, req.action, req.amount)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            runtime.mutation_version += 1
            _record_completed_hand_locked(runtime)
            return _state_payload_locked(runtime)


@dataclass(frozen=True)
class _RemoteAiPlan:
    flight: AiFlight
    state: GameState
    train_mode: bool


def _begin_ai_locked(runtime: TableRuntime) -> tuple[Optional[_RemoteAiPlan], Optional[dict]]:
    _ensure_state_locked(runtime)
    state = runtime.state
    if state.street in (Street.SHOWDOWN, Street.HAND_OVER):
        return None, _state_payload_locked(runtime)
    if state.to_act == HUMAN_SEAT:
        raise HTTPException(400, "human's turn")
    if runtime.ai_in_flight is not None:
        raise HTTPException(409, "An AI decision is already in progress for this table")
    seat = state.to_act
    if not ai_player.uses_remote_model(state, seat, runtime.train_mode):
        decision = ai_player.decide(state, seat, runtime.train_mode, rng=runtime.rng)
        return None, _apply_ai_decision_locked(runtime, seat, decision)

    flight = AiFlight(
        token=secrets.token_urlsafe(18),
        mutation_version=runtime.mutation_version,
        session_id=runtime.session_id,
        hand_number=state.hand_number,
        seat=seat,
        history_len=len(state.history),
    )
    runtime.ai_in_flight = flight
    return _RemoteAiPlan(flight, copy.deepcopy(state), runtime.train_mode), None


def _ai_flight_matches(runtime: TableRuntime, flight: AiFlight) -> bool:
    state = runtime.state
    return bool(
        runtime.ai_in_flight == flight
        and state is not None
        and runtime.mutation_version == flight.mutation_version
        and runtime.session_id == flight.session_id
        and state.hand_number == flight.hand_number
        and state.to_act == flight.seat
        and len(state.history) == flight.history_len
    )


@app.post("/api/ai-act")
async def ai_act(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            plan, immediate = _begin_ai_locked(runtime)
        if immediate is not None:
            return immediate
        assert plan is not None
        try:
            decision = await asyncio.to_thread(
                ai_player.decide, plan.state, plan.flight.seat, plan.train_mode,
            )
        except Exception as exc:
            with runtime.lock:
                if runtime.ai_in_flight == plan.flight:
                    runtime.ai_in_flight = None
            raise HTTPException(500, f"AI error: {exc!r}") from exc
        with runtime.lock:
            if not _ai_flight_matches(runtime, plan.flight):
                if runtime.ai_in_flight == plan.flight:
                    runtime.ai_in_flight = None
                raise HTTPException(409, "AI decision became stale; no action was applied")
            runtime.ai_in_flight = None
            return _apply_ai_decision_locked(
                runtime, plan.flight.seat, decision,
            )


@app.get("/api/stats")
def get_stats(
    session_id: Optional[int] = None,
    x_installation_id: Optional[str] = Header(default=None),
):
    identity = _api_identity(x_installation_id)
    if session_id is None:
        with _borrow_runtime(identity, create=False) as runtime:
            if runtime is None:
                payload = StatsTracker().snapshot(big_blind=20)
                payload["session_id"] = None
                return payload
            with runtime.lock:
                bb = runtime.state.big_blind if runtime.state else 20
                payload = runtime.stats.snapshot(big_blind=bb)
                payload["session_id"] = runtime.session_id
                return payload

    session = db.get_session_for_owner(session_id, identity)
    if session is None:
        raise HTTPException(404, "session not found")
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is not None:
            with runtime.lock:
                if runtime.session_id == session_id:
                    bb = runtime.state.big_blind if runtime.state else session["big_blind"]
                    payload = runtime.stats.snapshot(big_blind=bb)
                    payload["session_id"] = session_id
                    return payload
    tracker = _stats_for_session(session_id, identity)
    if tracker is None:
        raise HTTPException(404, "session not found")
    payload = tracker.snapshot(big_blind=session["big_blind"])
    payload["session_id"] = session_id
    return payload


@app.get("/api/sessions")
def list_sessions(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    sessions = db.list_sessions(identity)
    for session in sessions:
        last = db.last_hand_ending_stacks(session["id"])
        if last:
            session["last_stacks"] = [
                {
                    "seat": seat["seat"],
                    "name": seat["name"],
                    "stack": seat["ending_stack"],
                }
                for seat in sorted(last["seats"], key=lambda item: item["seat"])
            ]
            session["last_button_seat"] = last["button_seat"]
            session["last_hand_number"] = last["hand_number"]
        else:
            session["last_stacks"] = None
            session["last_button_seat"] = None
            session["last_hand_number"] = 0
    current = None
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is not None:
            with runtime.lock:
                if runtime.state is not None:
                    current = runtime.session_id
    return {
        "sessions": [_public_session_payload(session) for session in sessions],
        "current": current,
    }


@app.delete("/api/sessions/{session_id}")
def delete_session(
    session_id: int,
    x_installation_id: Optional[str] = Header(default=None),
):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is not None:
            with runtime.lock:
                _reject_ai_in_flight(runtime)
                if runtime.state is not None and runtime.session_id == session_id:
                    raise HTTPException(400, "不能删除当前正在进行的会话；先开始一个新局再删除")
                if not db.delete_session_for_owner(session_id, identity):
                    raise HTTPException(404, "session not found")
                return {"deleted": session_id}
    if not db.delete_session_for_owner(session_id, identity):
        raise HTTPException(404, "session not found")
    return {"deleted": session_id}


@app.post("/api/sessions/clear-empty")
def clear_empty_sessions(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is None:
            return {"deleted": db.clear_empty_sessions(identity)}
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            current = runtime.session_id if runtime.state is not None else None
            deleted = db.clear_empty_sessions(identity, exclude_session_id=current)
            return {"deleted": deleted}


@app.post("/api/sessions/{session_id}/resume")
def resume_session(
    session_id: int,
    x_installation_id: Optional[str] = Header(default=None),
):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity) as runtime:
        assert runtime is not None
        with runtime.lock:
            _reject_ai_in_flight(runtime)
            session = db.get_session_for_owner(session_id, identity)
            if session is None:
                raise HTTPException(404, "session not found")
            if runtime.has_unfinished_hand():
                raise HTTPException(409, "Current hand is unfinished")
            if runtime.state is not None and runtime.state.street == Street.HAND_OVER:
                _record_completed_hand_locked(runtime)
            last = db.last_hand_ending_stacks(session_id)
            opponents = list(session["opponents"])
            player_count = len(opponents) + 1
            if last is None:
                stacks = _auto_rebuy_ai(
                    runtime, [session["starting_stack"]] * player_count,
                )
                next_button = 0
                hand_number = 1
            else:
                by_seat = {seat["seat"]: seat["ending_stack"] for seat in last["seats"]}
                stacks = _auto_rebuy_ai(runtime, [
                    by_seat.get(seat, session["starting_stack"])
                    for seat in range(player_count)
                ])
                if all(stack == 0 for stack in stacks):
                    raise HTTPException(400, "all players busted in that session")
                next_button = (last["button_seat"] + 1) % player_count
                while stacks[next_button] == 0:
                    next_button = (next_button + 1) % player_count
                hand_number = last["hand_number"] + 1
            tracker = _stats_for_session(session_id, identity)
            if tracker is None:
                raise HTTPException(404, "session not found")
            runtime.session_id = session_id
            runtime.button = next_button
            runtime.stats = tracker
            runtime.opponent_personalities = opponents
            runtime.player_count = player_count
            runtime.train_mode = bool(session.get("train_mode", False))
            players = _make_players(runtime, stacks=stacks, opponents=opponents)
            runtime.starting_stacks = [player.stack for player in players]
            runtime.hand_started_at = _now()
            runtime.state = start_new_hand(
                players, button=next_button, hand_number=hand_number, rng=runtime.rng,
            )
            runtime.mutation_version += 1
            return _state_payload_locked(runtime)


@app.get("/api/coach")
async def coach(x_installation_id: Optional[str] = Header(default=None)):
    identity = _api_identity(x_installation_id)
    with _borrow_runtime(identity, create=False) as runtime:
        if runtime is None:
            raise HTTPException(400, "no completed hand to review")
        with runtime.lock:
            state = runtime.state
            if state is None or state.street != Street.HAND_OVER:
                raise HTTPException(400, "no completed hand to review")
            _record_completed_hand_locked(runtime)
            hand_id = getattr(state, "_db_hand_id", None)
            if hand_id is None:
                raise HTTPException(500, "completed hand was not persisted")
            flight = runtime.coach_flights.get(hand_id)
            leader = flight is None
            if leader:
                flight = CoachFlight(hand_id=hand_id)
                runtime.coach_flights[hand_id] = flight
            else:
                flight.followers += 1
            voluntary = [
                action for action in state.history
                if action.seat == HUMAN_SEAT and not action.action.startswith("post-")
            ]
            captured_version = runtime.mutation_version
            captured_session_id = runtime.session_id
            captured_hand_number = state.hand_number
            snapshot = copy.deepcopy(state) if leader and voluntary else None

        assert flight is not None
        if not leader:
            # threading.Event is safe across TestClient threads/event loops.
            # The follower holds only a registry lease, never a registry,
            # runtime or DB lock, while waiting.
            await asyncio.to_thread(flight.event.wait)
            if flight.failure is not None:
                raise HTTPException(
                    flight.failure.status_code, flight.failure.public_detail,
                )
            if flight.result is None:
                raise HTTPException(500, COACH_UNAVAILABLE_DETAIL)
            return {"note": flight.result, "cached": True}

        note: Optional[str] = None
        failure: Optional[CoachFlightFailure] = None
        cached_result = False
        stage = "cache_read"
        try:
            cached = await asyncio.to_thread(
                db.get_coach_note_for_owner, hand_id, identity,
            )
            if cached is not None:
                note = cached
                cached_result = True
            else:
                stage = "model"
                if not voluntary:
                    note = (
                        "这手你没有做出任何主动决策——对手在你这一轮之前就把局结束了。\n\n"
                        "没有可分析的关键点。"
                    )
                else:
                    assert snapshot is not None
                    note = await asyncio.to_thread(
                        ai_player.coach_review, snapshot, HUMAN_SEAT,
                    )
                stage = "cache_write"
                saved = await asyncio.to_thread(
                    db.save_coach_note_for_owner, hand_id, identity, note,
                )
                if not saved:
                    failure = CoachFlightFailure(404, "hand not found")
        except Exception as exc:
            failure = _coach_internal_failure(stage, exc)
        finally:
            # DB commit above happens before publication. The runtime lock makes
            # result/error publication, wakeup and conditional removal one
            # indivisible transition for new requests.
            with runtime.lock:
                if failure is None and note is not None:
                    current = runtime.state
                    if (
                        current is not None
                        and runtime.mutation_version == captured_version
                        and runtime.session_id == captured_session_id
                        and current.hand_number == captured_hand_number
                        and getattr(current, "_db_hand_id", None) == hand_id
                    ):
                        current.coach_note = note
                    flight.result = note
                else:
                    flight.failure = failure or CoachFlightFailure(
                        500, COACH_UNAVAILABLE_DETAIL,
                    )
                flight.event.set()
                if runtime.coach_flights.get(hand_id) is flight:
                    runtime.coach_flights.pop(hand_id, None)
        if failure is not None:
            raise HTTPException(failure.status_code, failure.public_detail)
        assert note is not None
        if cached_result:
            return {"note": note, "cached": True}
        return {"note": note}


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="static")
