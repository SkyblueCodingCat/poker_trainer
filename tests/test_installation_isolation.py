from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


A = {"X-Installation-Id": "test-installation-owner-a"}
B = {"X-Installation-Id": "test-installation-owner-b"}
PUBLIC_SESSION_FIELDS = {
    "id", "started_at", "opponents", "small_blind", "big_blind",
    "starting_stack", "player_count", "train_mode", "hand_count",
    "you_chips_won", "last_stacks", "last_button_seat", "last_hand_number",
}


def _assert_no_owner_fields(testcase: unittest.TestCase, payload) -> None:
    """Recursively reject internal ownership keys in an API response."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            normalized = key.lower()
            testcase.assertNotEqual(normalized, "installation_id")
            testcase.assertNotIn("owner", normalized)
            _assert_no_owner_fields(testcase, value)
    elif isinstance(payload, list):
        for value in payload:
            _assert_no_owner_fields(testcase, value)


def _reset_runtime() -> None:
    main._reset_runtime_registry_for_tests()


def _add_hand(session_id: int, hand_number: int = 1) -> int:
    seats = [
        {
            "seat": seat,
            "name": "You" if seat == 0 else f"Bot {seat}",
            "personality": None if seat == 0 else "nit",
            "hole_cards": ["As", "Kd"] if seat == 0 else ["2s", "2d"],
            "starting_stack": 3000,
            "ending_stack": 3000,
            "chips_won": 0,
        }
        for seat in range(4)
    ]
    return db.insert_hand_and_actions(
        session_id=session_id,
        hand_number=hand_number,
        started_at="2026-07-14T00:00:00+00:00",
        button_seat=0,
        board=[],
        pot=0,
        winners=[],
        seats=seats,
        actions=[],
    )


class InstallationIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "poker.db"
        _reset_runtime()
        self.client_context = TestClient(main.app)
        self.client = self.client_context.__enter__()

    def tearDown(self) -> None:
        self.client_context.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_restart_keeps_installation_profile_across_new_empty_session(self) -> None:
        first_state = self.client.get("/api/state", headers=A)
        self.assertEqual(first_state.status_code, 200, first_state.text)
        first_session = first_state.json()["session_id"]
        self.assertEqual(
            db.get_session(first_session)["installation_id"],
            A["X-Installation-Id"],
        )
        _add_hand(first_session)
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"],
            1,
        )

        # A process restart clears the singleton runtime. The first named
        # state request must create an owned empty session, not a NULL session.
        _reset_runtime()
        restarted = self.client.get("/api/state", headers=A)
        self.assertEqual(restarted.status_code, 200, restarted.text)
        empty_session = restarted.json()["session_id"]
        self.assertNotEqual(empty_session, first_session)
        self.assertEqual(
            db.get_session(empty_session)["installation_id"],
            A["X-Installation-Id"],
        )
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"],
            1,
        )
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=B).json()["profile"]["sample_size"],
            0,
        )

        second = self.client.post(
            "/api/new-game",
            headers=A,
            json={
                "opponents": ["nit", "gto", "lag"],
                "player_count": 4,
                "abandon_current_hand": True,
            },
        )
        self.assertEqual(second.status_code, 200, second.text)
        second_session = second.json()["session_id"]
        _add_hand(second_session)
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"],
            2,
        )

    def test_named_and_legacy_domains_are_mutually_invisible(self) -> None:
        session_a = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=A["X-Installation-Id"],
        )
        session_b = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=B["X-Installation-Id"],
        )
        session_legacy = db.create_session(["nit", "gto", "lag"], 10, 20, 3000)
        _add_hand(session_a)
        _add_hand(session_b)
        _add_hand(session_legacy)

        response_a = self.client.get("/api/sessions", headers=A)
        response_b = self.client.get("/api/sessions", headers=B)
        response_legacy = self.client.get("/api/sessions")
        for response in (response_a, response_b, response_legacy):
            self.assertEqual(response.status_code, 200, response.text)
            _assert_no_owner_fields(self, response.json())
            for session in response.json()["sessions"]:
                self.assertLessEqual(set(session), PUBLIC_SESSION_FIELDS)
        visible_a = {s["id"] for s in response_a.json()["sessions"]}
        visible_b = {s["id"] for s in response_b.json()["sessions"]}
        visible_legacy = {s["id"] for s in response_legacy.json()["sessions"]}
        self.assertEqual(visible_a, {session_a})
        self.assertEqual(visible_b, {session_b})
        self.assertEqual(visible_legacy, {session_legacy})

        self.assertEqual(
            self.client.get("/v1/dashboard", headers=A).json()["profile"]["sample_size"],
            1,
        )
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=B).json()["profile"]["sample_size"],
            1,
        )
        plan_a = self.client.post("/v1/director/plans", headers=A, json={})
        self.assertEqual(plan_a.status_code, 200, plan_a.text)
        self.assertEqual(
            self.client.get("/v1/dashboard", headers=A).json()["plan"]["plan_id"],
            plan_a.json()["plan_id"],
        )
        dashboard_b = self.client.get("/v1/dashboard", headers=B).json()
        self.assertIsNone(dashboard_b["plan"])
        self.assertEqual(dashboard_b["entitlement"]["director_plans_remaining"], 1)
        self.assertEqual(
            self.client.get(f"/v1/dashboard?session_id={session_legacy}", headers=A).status_code,
            404,
        )

    def test_cross_owner_runtime_is_independent_and_explicit_idor_is_rejected(self) -> None:
        state_a = self.client.get("/api/state", headers=A)
        self.assertEqual(state_a.status_code, 200, state_a.text)
        session_a = state_a.json()["session_id"]
        session_b = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=B["X-Installation-Id"],
        )

        state_b = self.client.get("/api/state", headers=B)
        self.assertEqual(state_b.status_code, 200, state_b.text)
        self.assertNotEqual(state_b.json()["session_id"], session_a)
        sessions_b = self.client.get("/api/sessions", headers=B).json()
        self.assertEqual(sessions_b["current"], state_b.json()["session_id"])
        self.assertNotIn(session_a, {session["id"] for session in sessions_b["sessions"]})

        for method, path in (
            ("get", f"/v1/dashboard?session_id={session_b}"),
            ("get", f"/api/stats?session_id={session_b}"),
            ("post", f"/api/sessions/{session_b}/resume"),
            ("delete", f"/api/sessions/{session_b}"),
        ):
            response = getattr(self.client, method)(path, headers=A)
            self.assertEqual(response.status_code, 404, (method, path, response.text))
            _assert_no_owner_fields(self, response.json())
            self.assertEqual(set(response.json()), {"detail"})
        self.assertIsNotNone(db.get_session(session_b))

    def test_related_session_api_responses_never_expose_owner_fields(self) -> None:
        session_a = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=A["X-Installation-Id"],
        )
        _add_hand(session_a)
        deletable_a = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=A["X-Installation-Id"],
        )
        db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=B["X-Installation-Id"],
        )
        db.create_session(["nit", "gto", "lag"], 10, 20, 3000)

        responses = [
            self.client.get("/api/sessions", headers=A),
            self.client.get("/api/sessions", headers=B),
            self.client.get("/api/sessions"),
            self.client.get(f"/api/stats?session_id={session_a}", headers=A),
        ]
        _reset_runtime()
        responses.append(
            self.client.post(f"/api/sessions/{session_a}/resume", headers=A)
        )
        responses.append(
            self.client.delete(f"/api/sessions/{deletable_a}", headers=A)
        )
        db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=A["X-Installation-Id"],
        )
        responses.append(self.client.post("/api/sessions/clear-empty", headers=A))

        for response in responses:
            self.assertEqual(response.status_code, 200, response.text)
            _assert_no_owner_fields(self, response.json())

    def test_clear_empty_is_scoped_to_request_owner(self) -> None:
        current_a = self.client.get("/api/state", headers=A).json()["session_id"]
        empty_a = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=A["X-Installation-Id"],
        )
        empty_b = db.create_session(
            ["nit", "gto", "lag"], 10, 20, 3000,
            installation_id=B["X-Installation-Id"],
        )
        empty_legacy = db.create_session(["nit", "gto", "lag"], 10, 20, 3000)

        response = self.client.post("/api/sessions/clear-empty", headers=A)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNotNone(db.get_session(current_a))
        self.assertIsNone(db.get_session(empty_a))
        self.assertIsNotNone(db.get_session(empty_b))
        self.assertIsNotNone(db.get_session(empty_legacy))


class InstallationMigrationTests(unittest.TestCase):
    def test_owner_migration_is_idempotent_and_preserves_legacy_null(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "legacy.db"
            connection = sqlite3.connect(path)
            connection.executescript("""
                CREATE TABLE sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    opponents TEXT NOT NULL,
                    small_blind INTEGER NOT NULL DEFAULT 10,
                    big_blind INTEGER NOT NULL DEFAULT 20,
                    starting_stack INTEGER NOT NULL DEFAULT 3000
                );
                INSERT INTO sessions
                    (started_at, opponents, small_blind, big_blind, starting_stack)
                VALUES
                    ('2026-07-14T00:00:00+00:00', '["nit", "gto", "lag"]', 10, 20, 3000);
            """)
            connection.commit()
            connection.close()

            db.init(path)
            db.init(path)

            self.assertIsNone(db.get_session(1)["installation_id"])
            index_names = {
                row["name"] for row in db._conn.execute("PRAGMA index_list(sessions)")
            }
            self.assertIn("idx_sessions_installation", index_names)

    def test_plan_quota_and_review_cache_remain_isolated_after_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "product.db"
            db.init(path)
            owner_a = A["X-Installation-Id"]
            owner_b = B["X-Installation-Id"]
            db.touch_installation(owner_a)
            db.touch_installation(owner_b)
            plan = {
                "plan_id": "plan-owner-a",
                "created_at": "2026-07-14T00:00:00+00:00",
                "expires_at": "2026-07-21T00:00:00+00:00",
                "drills": [],
            }
            db.save_training_plan(owner_a, plan)
            db.save_review_cache(owner_a, "same-hand", {"verdict": "owner-a"})
            db.consume_quota(owner_a, "deep_reviews", "2026-07")

            db.init(path)

            self.assertEqual(db.latest_training_plan(owner_a), plan)
            self.assertIsNone(db.latest_training_plan(owner_b))
            self.assertEqual(
                db.get_review_cache(owner_a, "same-hand")["verdict"], "owner-a",
            )
            self.assertIsNone(db.get_review_cache(owner_b, "same-hand"))
            self.assertEqual(db.quota_used(owner_a, "deep_reviews", "2026-07"), 1)
            self.assertEqual(db.quota_used(owner_b, "deep_reviews", "2026-07"), 0)


if __name__ == "__main__":
    unittest.main()
