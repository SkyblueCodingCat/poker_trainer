from __future__ import annotations

import concurrent.futures
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from game import ActionRecord  # noqa: E402
from runtime import RuntimeConfig  # noqa: E402


A = {"X-Installation-Id": "runtime-installation-a"}
B = {"X-Installation-Id": "runtime-installation-b"}
RULES = [
    "live_lag_rules", "live_station_rules", "live_nit_rules", "gto_rules",
    "lag_rules", "station_rules", "nit_rules",
]


class RuntimePartitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "poker.db"
        self.context = TestClient(main.app)
        self.client = self.context.__enter__()

    def tearDown(self) -> None:
        self.context.__exit__(None, None, None)
        self.tmp.cleanup()

    def new_rules_game(self, headers=None) -> dict:
        response = self.client.post("/api/new-game", headers=headers, json={
            "opponents": RULES,
            "player_count": 8,
            "train_mode": False,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def finish_hand(self, headers=None) -> dict:
        state = self.new_rules_game(headers)
        for _ in range(300):
            if state["street"] == "hand_over":
                return state
            if state["ai_to_act"] is not None:
                response = self.client.post("/api/ai-act", headers=headers)
            else:
                actions = {item["type"]: item for item in state["your_legal_actions"]["actions"]}
                if "check" in actions:
                    body = {"action": "check"}
                elif "call" in actions and actions["call"]["amount"] <= 100:
                    body = {"action": "call", "amount": actions["call"]["amount"]}
                else:
                    body = {"action": "fold"}
                response = self.client.post("/api/action", headers=headers, json=body)
            self.assertEqual(response.status_code, 200, response.text)
            state = response.json()
        self.fail("hand did not terminate")

    def test_named_and_legacy_tables_have_independent_state_rng_and_sessions(self) -> None:
        state_a = self.client.get("/api/state", headers=A).json()
        state_b = self.client.get("/api/state", headers=B).json()
        state_legacy = self.client.get("/api/state").json()
        session_ids = {state_a["session_id"], state_b["session_id"], state_legacy["session_id"]}
        self.assertEqual(len(session_ids), 3)
        with main._registry.peek(A["X-Installation-Id"]) as runtime_a:
            with main._registry.peek(B["X-Installation-Id"]) as runtime_b:
                self.assertIsNot(runtime_a, runtime_b)
                self.assertIsNot(runtime_a.rng, runtime_b.rng)
        self.assertEqual(db.get_session(state_a["session_id"])["installation_id"], A["X-Installation-Id"])
        self.assertEqual(db.get_session(state_b["session_id"])["installation_id"], B["X-Installation-Id"])
        self.assertIsNone(db.get_session(state_legacy["session_id"])["installation_id"])

        before_b = self.client.get("/api/state", headers=B).json()
        action_a = self.client.post("/api/ai-act", headers=A)
        self.assertEqual(action_a.status_code, 200, action_a.text)
        after_b = self.client.get("/api/state", headers=B).json()
        self.assertEqual(before_b, after_b)

    def test_slow_remote_ai_does_not_block_other_rules_runtime_and_duplicate_ai_is_409(self) -> None:
        remote = self.client.post("/api/new-game", headers=A, json={
            "opponents": ["nit", "gto", "lag"], "player_count": 4,
        })
        self.assertEqual(remote.status_code, 200, remote.text)
        self.new_rules_game(B)
        entered = threading.Event()
        release = threading.Event()
        calls = 0
        original = main.ai_player.decide

        def slow_decide(state, seat, train_mode=False, rng=None):
            nonlocal calls
            if not main.ai_player.uses_remote_model(state, seat, train_mode):
                return original(state, seat, train_mode, rng=rng)
            calls += 1
            entered.set()
            release.wait(3)
            return {"action": "fold", "amount": 0, "reasoning": "slow-test"}

        with patch.object(main.ai_player, "decide", side_effect=slow_decide):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(self.client.post, "/api/ai-act", headers=A)
                self.assertTrue(entered.wait(1))
                duplicate = self.client.post("/api/ai-act", headers=A)
                self.assertEqual(duplicate.status_code, 409, duplicate.text)
                rules_response = self.client.post("/api/ai-act", headers=B)
                self.assertEqual(rules_response.status_code, 200, rules_response.text)
                release.set()
                self.assertEqual(first.result(timeout=3).status_code, 200)
        self.assertEqual(calls, 1)
        self.assertIs(main.ai_player.decide, original)

    def test_stale_remote_ai_never_lands_after_version_change(self) -> None:
        state = self.client.post("/api/new-game", headers=A, json={
            "opponents": ["nit", "gto", "lag"], "player_count": 4,
        }).json()
        initial_history = len(state["history"])
        entered = threading.Event()
        release = threading.Event()

        def slow_decide(*args, **kwargs):
            entered.set()
            release.wait(3)
            return {"action": "fold", "amount": 0, "reasoning": "stale"}

        with patch.object(main.ai_player, "decide", side_effect=slow_decide):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.client.post, "/api/ai-act", headers=A)
                self.assertTrue(entered.wait(1))
                with main._registry.peek(A["X-Installation-Id"]) as runtime:
                    with runtime.lock:
                        runtime.mutation_version += 1
                release.set()
                response = future.result(timeout=3)
        self.assertEqual(response.status_code, 409, response.text)
        current = self.client.get("/api/state", headers=A).json()
        self.assertEqual(len(current["history"]), initial_history)

    def test_each_owner_completed_progress_isolated_and_restart_notice_is_truthful(self) -> None:
        self.finish_hand(A)
        self.finish_hand(B)
        self.assertEqual(self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"], 1)
        self.assertEqual(self.client.get("/v1/dashboard", headers=B).json()["profile"]["sample_size"], 1)
        self.assertEqual({s["id"] for s in self.client.get("/api/sessions", headers=A).json()["sessions"]}
                         & {s["id"] for s in self.client.get("/api/sessions", headers=B).json()["sessions"]}, set())

        unfinished = self.client.post("/api/new-hand", headers=A)
        self.assertEqual(unfinished.status_code, 200, unfinished.text)
        main._reset_runtime_registry_for_tests()
        restarted = self.client.get("/api/state", headers=A)
        self.assertEqual(restarted.status_code, 200, restarted.text)
        notice = restarted.json()["runtime_notice"]
        self.assertEqual(notice["reason"], "process_restart")
        self.assertIsNone(notice["incomplete_hand_discarded"])
        self.assertTrue(notice["completed_hands_preserved"])
        self.assertNotIn("runtime_notice", self.client.get("/api/state", headers=A).json())
        self.assertEqual(self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"], 1)

    def test_capacity_returns_503_when_no_runtime_is_safe_to_reclaim(self) -> None:
        main._reset_runtime_registry_for_tests(RuntimeConfig(
            max_runtimes=2, soft_ttl_seconds=1800, hard_ttl_seconds=7200,
        ))
        self.assertEqual(self.client.get("/api/state", headers=A).status_code, 200)
        self.assertEqual(self.client.get("/api/state", headers=B).status_code, 200)
        third = self.client.get("/api/state", headers={
            "X-Installation-Id": "runtime-installation-c",
        })
        self.assertEqual(third.status_code, 503, third.text)

    def test_public_config_reports_runtime_capacity_and_single_worker_contract(self) -> None:
        response = self.client.get("/v1/config")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["runtime"], {
            "max_runtimes": 64,
            "soft_ttl_seconds": 1800,
            "hard_ttl_seconds": 7200,
            "single_worker": True,
        })

    def test_new_game_requires_explicit_abandon_and_new_hand_rejects_unfinished(self) -> None:
        first = self.client.get("/api/state", headers=A).json()
        rejected = self.client.post("/api/new-game", headers=A, json={
            "opponents": RULES, "player_count": 8,
        })
        self.assertEqual(rejected.status_code, 409, rejected.text)
        self.assertEqual(
            rejected.headers.get("x-poker-error-code"),
            "INCOMPLETE_HAND_CONFLICT",
        )
        self.assertEqual(self.client.get("/api/state", headers=A).json()["session_id"], first["session_id"])
        self.assertEqual(self.client.post("/api/new-hand", headers=A).status_code, 409)
        accepted = self.client.post("/api/new-game", headers=A, json={
            "opponents": RULES,
            "player_count": 8,
            "abandon_current_hand": True,
        })
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertNotEqual(accepted.json()["session_id"], first["session_id"])
        self.assertEqual(len(db.get_hands_for_session(first["session_id"])), 0)

    def test_fifty_api_runtimes_are_independent_and_within_configured_bound(self) -> None:
        session_ids = set()
        for index in range(50):
            response = self.client.get("/api/state", headers={
                "X-Installation-Id": f"pressure-installation-{index:02d}",
            })
            self.assertEqual(response.status_code, 200, response.text)
            session_ids.add(response.json()["session_id"])
        self.assertEqual(len(session_ids), 50)
        self.assertEqual(main._registry.size(), 50)

    def test_same_identity_concurrent_action_and_new_hand_apply_only_once(self) -> None:
        state = self.new_rules_game(A)
        while state["ai_to_act"] is not None:
            response = self.client.post("/api/ai-act", headers=A)
            self.assertEqual(response.status_code, 200, response.text)
            state = response.json()
        before_history = len(state["history"])
        legal = {item["type"]: item for item in state["your_legal_actions"]["actions"]}
        if "check" in legal:
            body = {"action": "check", "amount": 0}
        elif "call" in legal:
            body = {"action": "call", "amount": legal["call"]["amount"]}
        else:
            body = {"action": "fold", "amount": 0}
        barrier = threading.Barrier(2)

        def act():
            barrier.wait()
            return self.client.post("/api/action", headers=A, json=body)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            responses = [future.result() for future in (pool.submit(act), pool.submit(act))]
        self.assertEqual(sorted(response.status_code for response in responses), [200, 400])
        after = self.client.get("/api/state", headers=A).json()
        self.assertEqual(len(after["history"]), before_history + 1)

        # Finish the current hand, then race the transition. The first request
        # creates one new hand; the second observes that it is unfinished.
        for _ in range(300):
            if after["street"] == "hand_over":
                break
            if after["ai_to_act"] is not None:
                response = self.client.post("/api/ai-act", headers=A)
            else:
                actions = {item["type"]: item for item in after["your_legal_actions"]["actions"]}
                body = {"action": "check"} if "check" in actions else {"action": "fold"}
                response = self.client.post("/api/action", headers=A, json=body)
            self.assertEqual(response.status_code, 200, response.text)
            after = response.json()
        self.assertEqual(after["street"], "hand_over")
        barrier = threading.Barrier(2)

        def next_hand():
            barrier.wait()
            return self.client.post("/api/new-hand", headers=A)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            responses = [future.result() for future in (
                pool.submit(next_hand), pool.submit(next_hand),
            )]
        self.assertEqual(sorted(response.status_code for response in responses), [200, 409])
        session_id = self.client.get("/api/state", headers=A).json()["session_id"]
        self.assertEqual(len(db.get_hands_for_session(session_id)), 1)

    def test_coach_result_is_bound_to_captured_hand_and_does_not_block_other_runtime(self) -> None:
        completed = self.finish_hand(A)
        self.new_rules_game(B)
        with main._registry.peek(A["X-Installation-Id"]) as runtime:
            with runtime.lock:
                state = runtime.state
                # Ensure this test exercises the remote coach branch even if
                # random opponents ended the hand before the human acted.
                if not any(h.seat == 0 and not h.action.startswith("post-") for h in state.history):
                    state.history.append(ActionRecord(
                        seat=0, name="You", street=state.street,
                        action="check", amount=0, to_amount=0, pot_after=state.pot,
                    ))
                captured_hand_id = state.__dict__["_db_hand_id"]
        entered = threading.Event()
        release = threading.Event()

        def slow_coach(*args, **kwargs):
            entered.set()
            release.wait(3)
            return "captured coach note"

        with patch.object(main.ai_player, "coach_review", side_effect=slow_coach):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(self.client.get, "/api/coach", headers=A)
                self.assertTrue(entered.wait(1))
                # Different runtime progresses while A's network review waits.
                self.assertEqual(self.client.post("/api/ai-act", headers=B).status_code, 200)
                # A is allowed to leave the completed hand; the eventual note
                # must remain attached to the captured DB hand only.
                self.assertEqual(self.client.post("/api/new-hand", headers=A).status_code, 200)
                release.set()
                response = future.result(timeout=3)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            db.get_coach_note_for_owner(captured_hand_id, A["X-Installation-Id"]),
            "captured coach note",
        )
        current = self.client.get("/api/state", headers=A).json()
        self.assertEqual(current["hand_number"], completed["hand_number"] + 1)
        self.assertEqual(current["coach_note"], "")


if __name__ == "__main__":
    unittest.main()
