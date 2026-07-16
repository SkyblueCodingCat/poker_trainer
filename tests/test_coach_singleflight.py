from __future__ import annotations

import concurrent.futures
import json
import re
import sqlite3
import sys
import tempfile
import threading
import time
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


A_ID = "coach-singleflight-owner-a"
B_ID = "coach-singleflight-owner-b"
A = {"X-Installation-Id": A_ID}
B = {"X-Installation-Id": B_ID}
RULES = [
    "live_lag_rules", "live_station_rules", "live_nit_rules", "gto_rules",
    "lag_rules", "station_rules", "nit_rules",
]
TEST_CORRELATION_ID = "f" * 16
SENSITIVE_LOG_LABELS = ("path", "prompt", "key", "token")


class CoachSingleflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "poker.db"
        self.correlation_id_patch = patch.object(
            main.secrets,
            "token_hex",
            return_value=TEST_CORRELATION_ID,
        )
        self.correlation_id_patch.start()
        self.addCleanup(self.correlation_id_patch.stop)
        self.context = TestClient(main.app)
        self.client = self.context.__enter__()

    def tearDown(self) -> None:
        self.context.__exit__(None, None, None)
        self.tmp.cleanup()

    def _new_game(self, headers: dict[str, str]) -> dict:
        response = self.client.post("/api/new-game", headers=headers, json={
            "opponents": RULES,
            "player_count": 8,
            "train_mode": False,
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _finish_from(self, state: dict, headers: dict[str, str]) -> dict:
        for _ in range(300):
            if state["street"] == "hand_over":
                return state
            if state["ai_to_act"] is not None:
                response = self.client.post("/api/ai-act", headers=headers)
            else:
                legal = {
                    item["type"]: item
                    for item in state["your_legal_actions"]["actions"]
                }
                if "check" in legal:
                    body = {"action": "check"}
                elif "call" in legal and legal["call"]["amount"] <= 100:
                    body = {"action": "call", "amount": legal["call"]["amount"]}
                else:
                    body = {"action": "fold"}
                response = self.client.post("/api/action", headers=headers, json=body)
            self.assertEqual(response.status_code, 200, response.text)
            state = response.json()
        self.fail("hand did not terminate")

    def _completed_reviewable_hand(
        self, headers: dict[str, str], *, new_game: bool = True,
    ) -> tuple[dict, int]:
        if new_game:
            state = self._finish_from(self._new_game(headers), headers)
        else:
            response = self.client.post("/api/new-hand", headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            state = self._finish_from(response.json(), headers)
        identity = headers["X-Installation-Id"]
        with main._registry.peek(identity) as runtime:
            self.assertIsNotNone(runtime)
            with runtime.lock:
                live = runtime.state
                if not any(
                    action.seat == 0 and not action.action.startswith("post-")
                    for action in live.history
                ):
                    # The persisted hand is already complete. This deterministic
                    # marker only selects the remote coach branch for the test.
                    live.history.append(ActionRecord(
                        seat=0,
                        name="You",
                        street=live.street,
                        action="check",
                        amount=0,
                        to_amount=0,
                        pot_after=live.pot,
                    ))
                hand_id = live.__dict__["_db_hand_id"]
        return state, hand_id

    def _wait_for_followers(
        self, identity: str, hand_id: int, expected: int = 1,
    ) -> None:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with main._registry.peek(identity) as runtime:
                if runtime is not None:
                    with runtime.lock:
                        flight = runtime.coach_flights.get(hand_id)
                        if flight is not None and flight.followers >= expected:
                            return
            time.sleep(0.005)
        self.fail("coach follower did not join the flight")

    def _assert_no_flights(self, identity: str) -> None:
        with main._registry.peek(identity) as runtime:
            self.assertIsNotNone(runtime)
            with runtime.lock:
                self.assertEqual(runtime.coach_flights, {})

    def _assert_safe_failure_pair(
        self,
        responses,
        log_output: list[str],
        *,
        response_forbidden: tuple[str, ...],
        log_forbidden: tuple[str, ...],
        stage: str,
    ) -> None:
        expected = {"detail": main.COACH_UNAVAILABLE_DETAIL}
        self.assertEqual([response.status_code for response in responses], [500, 500])
        self.assertEqual([response.json() for response in responses], [expected, expected])
        body = json.dumps([response.json() for response in responses])
        for marker in (*response_forbidden, *SENSITIVE_LOG_LABELS):
            self.assertNotIn(marker, body)
        self.assertEqual(len(log_output), 1)
        log = log_output[0]
        match = re.fullmatch(
            rf"ERROR:{re.escape(main.COACH_LOGGER.name)}:"
            rf"event=coach_review_failure stage={re.escape(stage)} "
            r"error_type=[A-Za-z_][A-Za-z0-9_]* "
            r"correlation_id=(?P<correlation_id>[0-9a-f]{16})",
            log,
        )
        self.assertIsNotNone(match, log)
        self.assertEqual(match.group("correlation_id"), TEST_CORRELATION_ID)
        for marker in (*log_forbidden, *SENSITIVE_LOG_LABELS):
            self.assertNotIn(marker, log)

    def test_same_owner_hand_runs_one_model_and_one_cache_write(self) -> None:
        _, hand_id = self._completed_reviewable_hand(A)
        entered = threading.Event()
        release = threading.Event()
        model_calls = 0
        save_calls = 0
        counter_lock = threading.Lock()
        original_save = db.save_coach_note_for_owner

        def review(*args, **kwargs):
            nonlocal model_calls
            with counter_lock:
                model_calls += 1
            entered.set()
            release.wait(3)
            return "single deterministic note"

        def save(*args, **kwargs):
            nonlocal save_calls
            with counter_lock:
                save_calls += 1
            return original_save(*args, **kwargs)

        with patch.object(main.ai_player, "coach_review", side_effect=review), \
             patch.object(db, "save_coach_note_for_owner", side_effect=save):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                leader = pool.submit(self.client.get, "/api/coach", headers=A)
                self.assertTrue(entered.wait(1))
                follower = pool.submit(self.client.get, "/api/coach", headers=A)
                self._wait_for_followers(A_ID, hand_id)
                release.set()
                responses = [leader.result(timeout=3), follower.result(timeout=3)]

        self.assertEqual(model_calls, 1)
        self.assertEqual(save_calls, 1)
        self.assertEqual([response.status_code for response in responses], [200, 200])
        self.assertEqual({response.json()["note"] for response in responses}, {
            "single deterministic note",
        })
        self.assertEqual(sorted(response.json().get("cached", False) for response in responses), [False, True])
        self.assertEqual(db.get_coach_note_for_owner(hand_id, A_ID), "single deterministic note")
        third = self.client.get("/api/coach", headers=A)
        self.assertEqual(third.status_code, 200, third.text)
        self.assertTrue(third.json()["cached"])
        self.assertEqual(model_calls, 1)
        self.assertEqual(save_calls, 1)
        self._assert_no_flights(A_ID)

    def test_different_owner_coaches_run_in_parallel(self) -> None:
        _, hand_a = self._completed_reviewable_hand(A)
        _, hand_b = self._completed_reviewable_hand(B)
        a_entered = threading.Event()
        release_a = threading.Event()
        calls = 0
        call_lock = threading.Lock()

        def review(*args, **kwargs):
            nonlocal calls
            with call_lock:
                calls += 1
                call_number = calls
            if call_number == 1:
                a_entered.set()
                release_a.wait(3)
                return "owner A note"
            return "owner B note"

        with patch.object(main.ai_player, "coach_review", side_effect=review):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                a_future = pool.submit(self.client.get, "/api/coach", headers=A)
                self.assertTrue(a_entered.wait(1))
                b_future = pool.submit(self.client.get, "/api/coach", headers=B)
                b_response = b_future.result(timeout=1)
                self.assertEqual(b_response.status_code, 200, b_response.text)
                self.assertEqual(b_response.json()["note"], "owner B note")
                self.assertFalse(a_future.done())
                release_a.set()
                a_response = a_future.result(timeout=3)

        self.assertEqual(a_response.json()["note"], "owner A note")
        self.assertEqual(db.get_coach_note_for_owner(hand_a, A_ID), "owner A note")
        self.assertEqual(db.get_coach_note_for_owner(hand_b, B_ID), "owner B note")
        self.assertEqual(calls, 2)

    def test_same_runtime_different_hands_do_not_share_flight_or_result(self) -> None:
        state_one, hand_one = self._completed_reviewable_hand(A)
        first_entered = threading.Event()
        release_first = threading.Event()

        def review(state, *args, **kwargs):
            if state.hand_number == state_one["hand_number"]:
                first_entered.set()
                release_first.wait(3)
                return "hand one note"
            return "hand two note"

        with patch.object(main.ai_player, "coach_review", side_effect=review):
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                first = pool.submit(self.client.get, "/api/coach", headers=A)
                self.assertTrue(first_entered.wait(1))
                state_two, hand_two = self._completed_reviewable_hand(A, new_game=False)
                second = self.client.get("/api/coach", headers=A)
                self.assertEqual(second.status_code, 200, second.text)
                self.assertEqual(second.json()["note"], "hand two note")
                self.assertFalse(first.done())
                release_first.set()
                first_response = first.result(timeout=3)

        self.assertEqual(first_response.json()["note"], "hand one note")
        self.assertNotEqual(hand_one, hand_two)
        self.assertEqual(db.get_coach_note_for_owner(hand_one, A_ID), "hand one note")
        self.assertEqual(db.get_coach_note_for_owner(hand_two, A_ID), "hand two note")
        current = self.client.get("/api/state", headers=A).json()
        self.assertEqual(current["hand_number"], state_two["hand_number"])
        self.assertEqual(current["coach_note"], "hand two note")

    def test_model_failure_wakes_followers_clears_flight_and_allows_retry(self) -> None:
        state, hand_id = self._completed_reviewable_hand(A)
        entered = threading.Event()
        release = threading.Event()
        calls = 0
        sentinel = "synthetic-internal-owner-marker"

        def flaky(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                release.wait(3)
                raise RuntimeError(sentinel)
            return "retry succeeded"

        with patch.object(main.ai_player, "coach_review", side_effect=flaky):
            with self.assertLogs(main.COACH_LOGGER.name, level="ERROR") as logs:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    leader = pool.submit(self.client.get, "/api/coach", headers=A)
                    self.assertTrue(entered.wait(1))
                    follower = pool.submit(self.client.get, "/api/coach", headers=A)
                    self._wait_for_followers(A_ID, hand_id)
                    release.set()
                    failed = [leader.result(timeout=3), follower.result(timeout=3)]
            self._assert_safe_failure_pair(
                failed,
                logs.output,
                response_forbidden=(
                    sentinel, "RuntimeError", A_ID, "path", "prompt", "key",
                ),
                log_forbidden=(
                    sentinel, A_ID, "poker.db", "/tmp", *state["players"][0]["hole_cards"],
                ),
                stage="model",
            )
            self.assertIsNone(db.get_coach_note_for_owner(hand_id, A_ID))
            self._assert_no_flights(A_ID)
            retry = self.client.get("/api/coach", headers=A)

        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["note"], "retry succeeded")
        self.assertEqual(calls, 2)
        self._assert_no_flights(A_ID)

    def test_database_failure_wakes_followers_without_cache_or_memory_pollution(self) -> None:
        state, hand_id = self._completed_reviewable_hand(A)
        entered = threading.Event()
        release = threading.Event()
        model_calls = 0
        sentinel = "synthetic-db-path-marker"

        def review(*args, **kwargs):
            nonlocal model_calls
            model_calls += 1
            if model_calls == 1:
                entered.set()
                release.wait(3)
                return "note before failed save"
            return "note after retry"

        with patch.object(main.ai_player, "coach_review", side_effect=review):
            with patch.object(
                db,
                "save_coach_note_for_owner",
                side_effect=sqlite3.OperationalError(sentinel),
            ):
                with self.assertLogs(main.COACH_LOGGER.name, level="ERROR") as logs:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                        leader = pool.submit(self.client.get, "/api/coach", headers=A)
                        self.assertTrue(entered.wait(1))
                        follower = pool.submit(self.client.get, "/api/coach", headers=A)
                        self._wait_for_followers(A_ID, hand_id)
                        release.set()
                        failed = [leader.result(timeout=3), follower.result(timeout=3)]
            self._assert_safe_failure_pair(
                failed,
                logs.output,
                response_forbidden=(
                    sentinel, "OperationalError", A_ID, "path", "SQL", "prompt", "key",
                ),
                log_forbidden=(
                    sentinel, A_ID, "poker.db", "/tmp", *state["players"][0]["hole_cards"],
                ),
                stage="cache_write",
            )
            self.assertIsNone(db.get_coach_note_for_owner(hand_id, A_ID))
            with main._registry.peek(A_ID) as runtime:
                with runtime.lock:
                    self.assertEqual(runtime.state.coach_note, "")
            self._assert_no_flights(A_ID)
            retry = self.client.get("/api/coach", headers=A)

        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["note"], "note after retry")
        self.assertEqual(db.get_coach_note_for_owner(hand_id, A_ID), "note after retry")
        self.assertEqual(model_calls, 2)

    def test_cache_read_failure_is_singleflight_sanitized_and_retryable(self) -> None:
        state, hand_id = self._completed_reviewable_hand(A)
        entered = threading.Event()
        release = threading.Event()
        read_calls = 0
        sentinel = "synthetic-cache-read-path-marker"

        def broken_read(*args, **kwargs):
            nonlocal read_calls
            read_calls += 1
            entered.set()
            release.wait(3)
            raise sqlite3.OperationalError(sentinel)

        with patch.object(db, "get_coach_note_for_owner", side_effect=broken_read):
            with self.assertLogs(main.COACH_LOGGER.name, level="ERROR") as logs:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    leader = pool.submit(self.client.get, "/api/coach", headers=A)
                    self.assertTrue(entered.wait(1))
                    follower = pool.submit(self.client.get, "/api/coach", headers=A)
                    self._wait_for_followers(A_ID, hand_id)
                    release.set()
                    failed = [leader.result(timeout=3), follower.result(timeout=3)]

        self.assertEqual(read_calls, 1)
        self._assert_safe_failure_pair(
            failed,
            logs.output,
            response_forbidden=(sentinel, "OperationalError", A_ID, "path", "SQL"),
            log_forbidden=(
                sentinel, A_ID, "poker.db", "/tmp", *state["players"][0]["hole_cards"],
            ),
            stage="cache_read",
        )
        self._assert_no_flights(A_ID)
        with patch.object(main.ai_player, "coach_review", return_value="read retry succeeded"):
            retry = self.client.get("/api/coach", headers=A)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["note"], "read retry succeeded")

    def test_different_internal_errors_have_identical_public_response(self) -> None:
        self._completed_reviewable_hand(A)
        responses = []
        with self.assertLogs(main.COACH_LOGGER.name, level="ERROR") as logs:
            for message in ("first-secret-value", "second-secret-value"):
                with patch.object(
                    main.ai_player, "coach_review", side_effect=ValueError(message),
                ):
                    responses.append(self.client.get("/api/coach", headers=A))

        expected = {"detail": main.COACH_UNAVAILABLE_DETAIL}
        self.assertEqual([response.status_code for response in responses], [500, 500])
        self.assertEqual([response.json() for response in responses], [expected, expected])
        self.assertEqual(len(logs.output), 2)
        combined_logs = "\n".join(logs.output)
        self.assertNotIn("first-secret-value", combined_logs)
        self.assertNotIn("second-secret-value", combined_logs)


if __name__ == "__main__":
    unittest.main()
