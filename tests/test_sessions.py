from __future__ import annotations

import sys
import tempfile
import unittest
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class SessionRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "poker.db"
        main._reset_runtime_registry_for_tests()
        self.client_ctx = TestClient(main.app)
        self.client = self.client_ctx.__enter__()

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_clear_empty_sessions_preserves_current_session(self) -> None:
        response = self.client.post("/api/new-game", json={
            "opponents": ["nit_rules", "gto_rules", "lag_rules"],
            "player_count": 4,
            "train_mode": False,
        })
        self.assertEqual(response.status_code, 200, response.text)
        current_session_id = response.json()["session_id"]
        stale_session_id = db.create_session(
            ["nit_rules"], 10, 20, 3000, player_count=2, train_mode=False,
        )

        result = self.client.post("/api/sessions/clear-empty")

        self.assertEqual(result.status_code, 200, result.text)
        self.assertIsNotNone(db.get_session(current_session_id))
        self.assertIsNone(db.get_session(stale_session_id))

    def test_resume_restores_duplicate_seats_table_size_and_train_mode(self) -> None:
        opponents = [
            "live_lag", "live_station", "live_nit", "live_lag", "live_station",
        ]
        session_id = db.create_session(
            opponents,
            10,
            20,
            3000,
            player_count=6,
            train_mode=True,
        )
        ending_stacks = [2970, 10400, 10250, 3070, 3090, 3220]
        names = ["You", "鳄鱼", "大鱼", "乌龟", "鳄鱼", "大鱼"]
        seats = [
            {
                "seat": seat,
                "name": names[seat],
                "personality": None if seat == 0 else opponents[seat - 1],
                "hole_cards": ["As", "Kd"],
                "starting_stack": 3000,
                "ending_stack": ending_stacks[seat],
                "chips_won": ending_stacks[seat] - 3000,
            }
            for seat in range(6)
        ]
        db.insert_hand_and_actions(
            session_id=session_id,
            hand_number=23,
            started_at="2026-07-14T00:00:00+00:00",
            button_seat=0,
            board=["2s", "3h", "4d", "5c", "9s"],
            pot=0,
            winners=[],
            seats=seats,
            actions=[],
        )
        main._reset_runtime_registry_for_tests()

        response = self.client.post(f"/api/sessions/{session_id}/resume")

        self.assertEqual(response.status_code, 200, response.text)
        state = response.json()
        with main._registry.peek(None) as runtime:
            self.assertIsNotNone(runtime)
            with runtime.lock:
                self.assertEqual(runtime.starting_stacks, ending_stacks)
                self.assertEqual(runtime.player_count, 6)
                self.assertTrue(runtime.train_mode)
        self.assertEqual(len(state["players"]), 6)
        self.assertEqual(state["player_count"], 6)
        self.assertTrue(state["train_mode"])

        sessions = self.client.get("/api/sessions").json()["sessions"]
        restored = next(item for item in sessions if item["id"] == session_id)
        self.assertEqual(len(restored["last_stacks"]), 6)
        self.assertEqual(
            [item["stack"] for item in restored["last_stacks"]], ending_stacks,
        )

    def test_rules_only_eight_player_hand_persists(self) -> None:
        response = self.client.post("/api/new-game", json={
            "opponents": [
                "nit_rules", "gto_rules", "lag_rules", "station_rules",
                "live_lag_rules", "live_nit_rules", "live_station_rules",
            ],
            "player_count": 8,
            "train_mode": False,
        })
        self.assertEqual(response.status_code, 200, response.text)
        state = response.json()
        action_count = 0

        while state["street"] != "hand_over":
            if state["ai_to_act"] is not None:
                response = self.client.post("/api/ai-act")
            else:
                actions = {
                    action["type"]: action for action in state["your_legal_actions"]["actions"]
                }
                if "check" in actions:
                    payload = {"action": "check", "amount": 0}
                elif "call" in actions and actions["call"]["amount"] <= 100:
                    payload = {"action": "call", "amount": actions["call"]["amount"]}
                else:
                    payload = {"action": "fold", "amount": 0}
                response = self.client.post("/api/action", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            state = response.json()
            action_count += 1
            self.assertLess(action_count, 300)

        sessions = self.client.get("/api/sessions").json()["sessions"]
        current = next(item for item in sessions if item["id"] == state["session_id"])
        self.assertEqual(current["hand_count"], 1)
        self.assertEqual(current["player_count"], 8)
        self.assertFalse(current["train_mode"])


class LegacyDatabaseMigrationTests(unittest.TestCase):
    def test_legacy_sessions_gain_table_mode_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "legacy.db"
            conn = sqlite3.connect(path)
            conn.executescript("""
                CREATE TABLE sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    opponents TEXT NOT NULL,
                    small_blind INTEGER NOT NULL DEFAULT 10,
                    big_blind INTEGER NOT NULL DEFAULT 20,
                    starting_stack INTEGER NOT NULL DEFAULT 3000
                );
            """)
            conn.execute(
                "INSERT INTO sessions "
                "(started_at, opponents, small_blind, big_blind, starting_stack) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "2026-07-14T00:00:00+00:00",
                    '["live_lag", "live_station", "live_nit", "live_lag", "live_station"]',
                    10,
                    20,
                    3000,
                ),
            )
            conn.commit()
            conn.close()

            db.init(path)
            session = db.get_session(1)

            self.assertEqual(session["player_count"], 6)
            self.assertTrue(session["train_mode"])


if __name__ == "__main__":
    unittest.main()
