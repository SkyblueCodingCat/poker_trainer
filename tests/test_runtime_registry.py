from __future__ import annotations

import os
import gc
import sys
import unittest
import weakref
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from game import Street  # noqa: E402
from runtime import (  # noqa: E402
    CoachFlight, RuntimeCapacityError, RuntimeConfig, RuntimeRegistry, TableRuntime,
    validate_single_worker_environment,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def unfinished(runtime: TableRuntime) -> None:
    runtime.state = SimpleNamespace(street=Street.PREFLOP)


def completed(runtime: TableRuntime) -> None:
    runtime.state = SimpleNamespace(street=Street.HAND_OVER, _stats_recorded=True)


class RuntimeRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.config = RuntimeConfig(
            max_runtimes=3, soft_ttl_seconds=10, hard_ttl_seconds=20,
        )
        self.registry = RuntimeRegistry(self.config, clock=self.clock)

    def test_soft_ttl_only_reclaims_safe_runtime_and_hard_ttl_discards_unfinished(self) -> None:
        with self.registry.borrow("safe") as safe:
            completed(safe)
        with self.registry.borrow("busy") as busy:
            unfinished(busy)
        self.clock.advance(11)

        self.assertEqual(self.registry.prune(), 1)
        with self.registry.peek("safe") as runtime:
            self.assertIsNone(runtime)
        with self.registry.peek("busy") as runtime:
            self.assertIsNotNone(runtime)

        # The diagnostic lease above refreshed last_access, so hard TTL starts
        # from that access rather than original creation.
        self.clock.advance(21)
        self.assertEqual(self.registry.prune(), 1)
        with self.registry.borrow("busy") as recreated:
            self.assertEqual(recreated.consume_notice(), {
                "reason": "idle_timeout",
                "incomplete_hand_discarded": True,
                "completed_hands_preserved": True,
            })
            self.assertIsNone(recreated.consume_notice())

    def test_active_lease_protects_runtime_past_hard_ttl(self) -> None:
        with self.registry.borrow("leased") as runtime:
            unfinished(runtime)
            self.clock.advance(30)
            self.assertEqual(self.registry.prune(), 0)
            self.assertEqual(self.registry.size(), 1)
        self.assertEqual(self.registry.prune(), 0)
        self.clock.advance(21)
        self.assertEqual(self.registry.prune(), 1)

    def test_capacity_uses_safe_lru_then_raises_when_all_tables_unfinished(self) -> None:
        for key in ("a", "b", "c"):
            with self.registry.borrow(key) as runtime:
                unfinished(runtime)
                self.clock.advance(1)
        with self.assertRaises(RuntimeCapacityError):
            with self.registry.borrow("d"):
                pass

        with self.registry.borrow("a") as runtime:
            completed(runtime)
        with self.registry.borrow("d") as runtime:
            unfinished(runtime)
        self.assertEqual(self.registry.size(), 3)
        with self.registry.peek("a") as runtime:
            self.assertIsNone(runtime)

    def test_fifty_runtime_pressure_stays_bounded_and_clear_releases_all(self) -> None:
        registry = RuntimeRegistry(RuntimeConfig(
            max_runtimes=64, soft_ttl_seconds=10, hard_ttl_seconds=20,
        ), clock=self.clock)
        refs = []
        for index in range(50):
            with registry.borrow(f"installation-{index}") as runtime:
                refs.append(weakref.ref(runtime))
                unfinished(runtime)
        del runtime
        self.assertEqual(len({id(ref()) for ref in refs}), 50)
        self.assertEqual(registry.size(), 50)
        registry.clear()
        gc.collect()
        self.assertEqual(registry.size(), 0)
        self.assertTrue(all(ref() is None for ref in refs))

    def test_coach_flight_blocks_hard_ttl_then_releases_runtime(self) -> None:
        with self.registry.borrow("coach-owner") as runtime:
            completed(runtime)
            runtime.coach_flights[7] = CoachFlight(hand_id=7)
        self.clock.advance(21)
        self.assertEqual(self.registry.prune(), 0)
        self.assertEqual(self.registry.size(), 1)
        with self.registry.peek("coach-owner") as runtime:
            runtime.coach_flights.pop(7)
        self.clock.advance(21)
        self.assertEqual(self.registry.prune(), 1)

    def test_coach_flight_blocks_capacity_reclaim_until_publication(self) -> None:
        registry = RuntimeRegistry(RuntimeConfig(
            max_runtimes=2, soft_ttl_seconds=10, hard_ttl_seconds=20,
        ), clock=self.clock)
        with registry.borrow("coach-owner") as runtime:
            completed(runtime)
            runtime.coach_flights[7] = CoachFlight(hand_id=7)
        with registry.borrow("unfinished-owner") as runtime:
            unfinished(runtime)

        with self.assertRaises(RuntimeCapacityError):
            with registry.borrow("new-owner"):
                pass
        with registry.peek("coach-owner") as runtime:
            self.assertIsNotNone(runtime)
            runtime.coach_flights.pop(7)

        with registry.borrow("new-owner") as runtime:
            unfinished(runtime)
        self.assertEqual(registry.size(), 2)
        with registry.peek("coach-owner") as runtime:
            self.assertIsNone(runtime)

    def test_same_numeric_hand_id_is_scoped_by_runtime_identity(self) -> None:
        runtime_a = TableRuntime("owner-a")
        runtime_b = TableRuntime("owner-b")
        runtime_a.coach_flights[7] = CoachFlight(hand_id=7)
        runtime_b.coach_flights[7] = CoachFlight(hand_id=7)

        self.assertIsNot(runtime_a.coach_flights[7], runtime_b.coach_flights[7])


class RuntimeConfigurationTests(unittest.TestCase):
    def test_defaults_and_environment_validation(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(RuntimeConfig.from_env(), RuntimeConfig())
        with patch.dict(os.environ, {
            "POKER_MAX_RUNTIMES": "80",
            "POKER_RUNTIME_SOFT_TTL_SECONDS": "120",
            "POKER_RUNTIME_HARD_TTL_SECONDS": "300",
        }, clear=True):
            self.assertEqual(RuntimeConfig.from_env(), RuntimeConfig(80, 120, 300))
        with patch.dict(os.environ, {
            "POKER_RUNTIME_SOFT_TTL_SECONDS": "300",
            "POKER_RUNTIME_HARD_TTL_SECONDS": "120",
        }, clear=True):
            with self.assertRaises(RuntimeError):
                RuntimeConfig.from_env()

    def test_explicit_multiworker_configuration_fails_loudly(self) -> None:
        with patch.dict(os.environ, {"WEB_CONCURRENCY": "2"}, clear=True):
            with self.assertRaises(RuntimeError):
                validate_single_worker_environment()
        with patch.dict(os.environ, {"WEB_CONCURRENCY": "1"}, clear=True):
            validate_single_worker_environment()


if __name__ == "__main__":
    unittest.main()
