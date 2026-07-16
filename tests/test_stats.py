from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from stats import PlayerHandStats, StatsTracker  # noqa: E402


class StatsIdentityRegressionTests(unittest.TestCase):
    def test_same_named_players_remain_separate_by_seat(self) -> None:
        tracker = StatsTracker()
        tracker.record_hand([
            PlayerHandStats(
                seat=1,
                name="鳄鱼",
                personality="live_lag",
                hands_dealt=1,
                vpip_num=1,
                chips_won=120,
            ),
            PlayerHandStats(
                seat=4,
                name="鳄鱼",
                personality="live_lag",
                hands_dealt=1,
                vpip_num=0,
                chips_won=-120,
            ),
        ])

        payload = tracker.snapshot(big_blind=20)
        self.assertEqual(len(payload["players"]), 2)
        by_seat = {player["seat"]: player for player in payload["players"]}
        self.assertEqual(by_seat[1]["chips_won"], 120)
        self.assertEqual(by_seat[4]["chips_won"], -120)
        self.assertEqual(by_seat[1]["vpip"], 100.0)
        self.assertEqual(by_seat[4]["vpip"], 0.0)
        self.assertEqual(set(payload["timeline"][0]["snapshots"]), {"seat:1", "seat:4"})

        payload["timeline"][0]["snapshots"]["seat:1"]["chips_won"] = 999999
        fresh = tracker.snapshot(big_blind=20)
        self.assertEqual(
            fresh["timeline"][0]["snapshots"]["seat:1"]["chips_won"], 120,
        )


if __name__ == "__main__":
    unittest.main()
