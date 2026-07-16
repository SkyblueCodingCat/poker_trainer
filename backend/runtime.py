"""Per-installation in-memory poker table runtimes.

The validation deployment is intentionally one process / one worker.  This
module partitions volatile table state inside that process; persisted product
data remains installation-scoped in SQLite.
"""
from __future__ import annotations

import os
import random
import secrets
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Iterator, Optional

from game import GameState, Street
from stats import StatsTracker


DEFAULT_MAX_RUNTIMES = 64
DEFAULT_SOFT_TTL_SECONDS = 30 * 60
DEFAULT_HARD_TTL_SECONDS = 2 * 60 * 60


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}")
    return value


@dataclass(frozen=True)
class RuntimeConfig:
    max_runtimes: int = DEFAULT_MAX_RUNTIMES
    soft_ttl_seconds: int = DEFAULT_SOFT_TTL_SECONDS
    hard_ttl_seconds: int = DEFAULT_HARD_TTL_SECONDS

    @classmethod
    def from_env(cls) -> "RuntimeConfig":
        config = cls(
            max_runtimes=_bounded_int(
                "POKER_MAX_RUNTIMES", DEFAULT_MAX_RUNTIMES, 2, 512,
            ),
            soft_ttl_seconds=_bounded_int(
                "POKER_RUNTIME_SOFT_TTL_SECONDS",
                DEFAULT_SOFT_TTL_SECONDS,
                60,
                24 * 60 * 60,
            ),
            hard_ttl_seconds=_bounded_int(
                "POKER_RUNTIME_HARD_TTL_SECONDS",
                DEFAULT_HARD_TTL_SECONDS,
                120,
                7 * 24 * 60 * 60,
            ),
        )
        if config.hard_ttl_seconds <= config.soft_ttl_seconds:
            raise RuntimeError(
                "POKER_RUNTIME_HARD_TTL_SECONDS must be greater than "
                "POKER_RUNTIME_SOFT_TTL_SECONDS"
            )
        return config

    def payload(self) -> dict[str, int]:
        return {
            "max_runtimes": self.max_runtimes,
            "soft_ttl_seconds": self.soft_ttl_seconds,
            "hard_ttl_seconds": self.hard_ttl_seconds,
        }


@dataclass(frozen=True)
class RuntimeKey:
    """Named installation key; ``None`` is the isolated legacy domain."""

    installation_id: Optional[str]


@dataclass(frozen=True)
class AiFlight:
    token: str
    mutation_version: int
    session_id: int
    hand_number: int
    seat: int
    history_len: int


@dataclass(frozen=True)
class CoachFlightFailure:
    status_code: int
    public_detail: str


@dataclass
class CoachFlight:
    """Cross-event-loop singleflight state for one persisted hand."""

    hand_id: int
    event: threading.Event = field(default_factory=threading.Event, repr=False)
    result: Optional[str] = None
    failure: Optional[CoachFlightFailure] = None
    followers: int = 0


@dataclass
class TableRuntime:
    identity: Optional[str]
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    state: Optional[GameState] = None
    session_id: Optional[int] = None
    button: int = 0
    rng: random.Random = field(
        default_factory=lambda: random.Random(secrets.randbits(64)), repr=False,
    )
    stats: StatsTracker = field(default_factory=StatsTracker)
    opponent_personalities: list[str] = field(default_factory=list)
    player_count: int = 8
    train_mode: bool = False
    starting_stacks: list[int] = field(default_factory=list)
    starting_stack_amount: int = 3000
    hand_started_at: Optional[str] = None
    mutation_version: int = 0
    ai_in_flight: Optional[AiFlight] = None
    coach_flights: dict[int, CoachFlight] = field(default_factory=dict, repr=False)
    runtime_notice: Optional[dict] = None
    # Registry-owned lifecycle fields. All access occurs under registry._lock.
    active_leases: int = 0
    last_access_monotonic: float = 0.0

    def has_unfinished_hand(self) -> bool:
        return self.state is not None and self.state.street != Street.HAND_OVER

    def safely_evictable(self) -> bool:
        if self.ai_in_flight is not None or self.coach_flights:
            return False
        if self.state is None:
            return True
        return (
            self.state.street == Street.HAND_OVER
            and bool(getattr(self.state, "_stats_recorded", False))
        )

    def consume_notice(self) -> Optional[dict]:
        notice = self.runtime_notice
        self.runtime_notice = None
        return dict(notice) if notice else None


class RuntimeCapacityError(RuntimeError):
    pass


RuntimeFactory = Callable[[Optional[str]], TableRuntime]
Clock = Callable[[], float]


class RuntimeRegistry:
    """Bounded, leased runtime registry with TTL/LRU eviction.

    The registry lock protects only the map, leases, notices and access times.
    It never acquires a runtime lock or calls the database.
    """

    def __init__(
        self,
        config: RuntimeConfig,
        *,
        clock: Clock = time.monotonic,
        runtime_factory: Optional[RuntimeFactory] = None,
    ) -> None:
        self.config = config
        self._clock = clock
        self._factory = runtime_factory or (lambda identity: TableRuntime(identity))
        self._lock = threading.Lock()
        self._runtimes: dict[RuntimeKey, TableRuntime] = {}
        self._pending_notices: OrderedDict[RuntimeKey, dict] = OrderedDict()

    @staticmethod
    def key(identity: Optional[str]) -> RuntimeKey:
        return RuntimeKey(identity)

    @contextmanager
    def borrow(
        self, identity: Optional[str], *, create: bool = True,
    ) -> Iterator[Optional[TableRuntime]]:
        key = self.key(identity)
        now = self._clock()
        with self._lock:
            self._prune_expired_locked(now)
            runtime = self._runtimes.get(key)
            if runtime is None and create:
                self._make_capacity_locked(now)
                runtime = self._factory(identity)
                runtime.last_access_monotonic = now
                runtime.runtime_notice = self._pending_notices.pop(key, None)
                self._runtimes[key] = runtime
            if runtime is not None:
                runtime.active_leases += 1
                runtime.last_access_monotonic = now
        try:
            yield runtime
        finally:
            if runtime is not None:
                with self._lock:
                    runtime.active_leases = max(0, runtime.active_leases - 1)
                    runtime.last_access_monotonic = self._clock()

    def peek(self, identity: Optional[str]) -> Iterator[Optional[TableRuntime]]:
        """Lease an existing runtime without creating one."""
        return self.borrow(identity, create=False)

    def prune(self) -> int:
        with self._lock:
            before = len(self._runtimes)
            self._prune_expired_locked(self._clock())
            return before - len(self._runtimes)

    def clear(self) -> None:
        with self._lock:
            self._runtimes.clear()
            self._pending_notices.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._runtimes)

    def _eligible(self, runtime: TableRuntime) -> bool:
        return (
            runtime.active_leases == 0
            and runtime.ai_in_flight is None
            and not runtime.coach_flights
        )

    def _prune_expired_locked(self, now: float) -> None:
        safe = []
        hard = []
        for key, runtime in self._runtimes.items():
            if not self._eligible(runtime):
                continue
            idle = now - runtime.last_access_monotonic
            if idle >= self.config.hard_ttl_seconds:
                hard.append((runtime.last_access_monotonic, key, runtime))
            elif idle >= self.config.soft_ttl_seconds and runtime.safely_evictable():
                safe.append((runtime.last_access_monotonic, key, runtime))
        for _, key, runtime in sorted(safe + hard, key=lambda item: item[0]):
            self._evict_locked(key, runtime, reason="idle_timeout")

    def _make_capacity_locked(self, now: float) -> None:
        if len(self._runtimes) < self.config.max_runtimes:
            return
        safe = [
            (runtime.last_access_monotonic, key, runtime)
            for key, runtime in self._runtimes.items()
            if self._eligible(runtime) and runtime.safely_evictable()
        ]
        if safe:
            _, key, runtime = min(safe, key=lambda item: item[0])
            self._evict_locked(key, runtime, reason="capacity_reclaim")
        if len(self._runtimes) >= self.config.max_runtimes:
            raise RuntimeCapacityError("Poker table capacity reached; retry later")

    def _evict_locked(
        self, key: RuntimeKey, runtime: TableRuntime, *, reason: str,
    ) -> None:
        incomplete = runtime.has_unfinished_hand()
        if runtime.state is not None:
            self._remember_notice_locked(key, {
                "reason": reason,
                "incomplete_hand_discarded": incomplete,
                "completed_hands_preserved": True,
            })
        self._runtimes.pop(key, None)

    def _remember_notice_locked(self, key: RuntimeKey, notice: dict) -> None:
        self._pending_notices[key] = notice
        self._pending_notices.move_to_end(key)
        while len(self._pending_notices) > self.config.max_runtimes:
            self._pending_notices.popitem(last=False)


def validate_single_worker_environment() -> None:
    """Fail loudly when an explicit environment requests multiple workers."""
    for name in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        raw = os.getenv(name)
        if raw is None or not raw.strip():
            continue
        try:
            workers = int(raw)
        except ValueError as exc:
            raise RuntimeError(f"{name} must be an integer") from exc
        if workers != 1:
            raise RuntimeError(
                f"{name}={workers} is unsupported: PWA runtimes require one worker"
            )
