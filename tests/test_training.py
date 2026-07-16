from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from training import analyse_hands, build_leak_scores  # noqa: E402


def _hand(actions, hole_cards=None):
    seats = [
        {"seat": 0, "name": "You", "personality": None, "hole_cards": hole_cards or ["7s", "6s"]},
        {"seat": 1, "name": "Croc R", "personality": "live_lag_rules", "hole_cards": ["As", "Kd"]},
        {"seat": 2, "name": "Big Fish R", "personality": "live_station_rules", "hole_cards": ["2s", "2d"]},
        {"seat": 3, "name": "Turtle R", "personality": "live_nit_rules", "hole_cards": ["Qh", "Qd"]},
    ]
    return ({"button_seat": 2, "board": ["2c", "8d", "Kh", "3s", "9c"], "seats": seats}, actions)


class LeakDetectorTests(unittest.TestCase):
    def test_detects_open_pot_limp(self):
        record = _hand([
            {"street": "preflop", "seat": 3, "action": "fold", "amount": 0, "pot_after": 30},
            {"street": "preflop", "seat": 0, "action": "call", "amount": 20, "pot_after": 50},
        ])
        counts = analyse_hands([record])
        self.assertEqual(counts["excessive_limp"], {"opportunities": 1, "errors": 1})
        scores = {item["leak_id"]: item for item in build_leak_scores([record])}
        self.assertGreater(scores["excessive_limp"]["severity"], 0)
        self.assertLess(scores["excessive_limp"]["confidence"], 1)

    def test_analytics_sizing_detector_skips_ambiguous_spots(self):
        record = _hand([
            {"street": "preflop", "seat": 0, "action": "fold", "amount": 0, "pot_after": 30},
        ])
        counts = analyse_hands([record])
        self.assertEqual(counts["station_sizing"]["opportunities"], 0)
        self.assertEqual(counts["river_under_value"]["opportunities"], 0)


class TrainingApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        main.DB_PATH = Path(self.tmp.name) / "poker.db"
        self.client_context = TestClient(main.app)
        self.client = self.client_context.__enter__()
        self.headers = {"X-Installation-Id": "test-installation-0001"}

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_dashboard_plan_quota_and_cached_review(self):
        dashboard = self.client.get("/v1/dashboard", headers=self.headers)
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        self.assertEqual(dashboard.json()["profile"]["baseline_target"], 30)
        self.assertEqual(len(dashboard.json()["profile"]["leak_scores"]), 12)

        first = self.client.post("/v1/director/plans", headers=self.headers, json={})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(len(first.json()["drills"]), 7)
        second = self.client.post("/v1/director/plans", headers=self.headers, json={})
        self.assertEqual(second.status_code, 429, second.text)

        body = {
            "hand_hash": "same-hand",
            "hand": {"hand_number": 1},
            "engine_facts": {"street": "river", "hero_action": "check"},
            "target_leak": "river_under_value",
            "deep": True,
        }
        with patch("cloud_api._model_available", return_value=False):
            review = self.client.post("/v1/reviews", headers=self.headers, json=body)
            cached = self.client.post("/v1/reviews", headers=self.headers, json=body)
        self.assertEqual(review.status_code, 200, review.text)
        self.assertFalse(review.json()["cached"])
        self.assertTrue(cached.json()["cached"])
        # A deterministic fallback is free; quota is consumed only when a
        # configured cloud model actually delivers the deep review.
        self.assertEqual(review.json()["entitlement"]["deep_reviews_remaining"], 3)
        self.assertEqual(cached.json()["entitlement"]["deep_reviews_remaining"], 3)

    def test_review_cache_is_scoped_to_installation(self):
        db.touch_installation("test-installation-0002")
        db.save_review_cache("test-installation-0001", "shared-hash", {"verdict": "one"})
        self.assertIsNone(db.get_review_cache("test-installation-0002", "shared-hash"))

    def test_review_cache_is_scoped_to_locale(self):
        base = {
            "hand_hash": "bilingual-hand",
            "hand": {"hand_number": 3},
            "engine_facts": {"street": "river", "hero_action": "check"},
            "target_leak": "river_under_value",
            "deep": False,
        }
        english = self.client.post("/v1/reviews", headers=self.headers, json={**base, "locale": "en"})
        chinese = self.client.post("/v1/reviews", headers=self.headers, json={**base, "locale": "zh-CN"})
        chinese_cached = self.client.post("/v1/reviews", headers=self.headers, json={**base, "locale": "zh-CN"})
        self.assertEqual(english.status_code, 200, english.text)
        self.assertEqual(chinese.status_code, 200, chinese.text)
        self.assertFalse(english.json()["cached"])
        self.assertFalse(chinese.json()["cached"])
        self.assertTrue(chinese_cached.json()["cached"])
        self.assertNotEqual(english.json()["explanation"], chinese.json()["explanation"])
        self.assertIn("训练", chinese.json()["explanation"])

    def test_deep_review_consumes_quota_only_after_model_success(self):
        model_review = {
            "facts": {},
            "key_decision": "River check",
            "verdict": "review",
            "explanation": "A value bet was available.",
            "recommendation": "Choose a thin value size.",
            "confidence": 0.8,
            "model_version": "test-model",
            "prompt_version": "review-v1",
        }
        body = {
            "hand_hash": "model-hand",
            "hand": {"hand_number": 2},
            "engine_facts": {"street": "river"},
            "target_leak": "river_under_value",
            "deep": True,
        }
        with patch("cloud_api._model_available", return_value=True), patch(
            "cloud_api._model_review", return_value=model_review
        ):
            response = self.client.post("/v1/reviews", headers=self.headers, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["entitlement"]["deep_reviews_remaining"], 2)

    def test_analytics_rejects_cards_and_hand_history(self):
        response = self.client.post("/v1/events/batch", headers=self.headers, json={
            "events": [{"name": "hand_completed", "properties": {"hole_cards": "AsKd"}}],
        })
        self.assertEqual(response.status_code, 400, response.text)


if __name__ == "__main__":
    unittest.main()
