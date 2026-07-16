from __future__ import annotations

import random
import copy
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from ai_player import build_situation_prompt, decide  # noqa: E402
from game import Player, Street, apply_action, legal_actions, start_new_hand, view_for  # noqa: E402


class GameEngineRegressionTests(unittest.TestCase):
    def test_incomplete_all_in_does_not_reopen_raise_to_prior_actor(self) -> None:
        players = [
            Player(name="BTN", is_human=True, stack=3000),
            Player(name="SB", is_human=False, stack=3000),
            Player(name="BB short", is_human=False, stack=50),
        ]
        state = start_new_hand(players, button=0, rng=random.Random(11))

        apply_action(state, 0, "raise", 40)
        apply_action(state, 1, "call")
        apply_action(state, 2, "raise", 50)  # only +10; a full raise is +20
        apply_action(state, 0, "call")

        self.assertEqual(state.to_act, 1)
        legal = legal_actions(state, 1)["actions"]
        self.assertEqual([action["type"] for action in legal], ["fold", "call"])
        self.assertEqual(legal[1]["amount"], 10)
        with self.assertRaisesRegex(ValueError, "not been reopened"):
            apply_action(state, 1, "raise", 70)

    def test_full_raise_reopens_raise_to_prior_actor(self) -> None:
        players = [
            Player(name="BTN", is_human=True, stack=3000),
            Player(name="SB", is_human=False, stack=3000),
            Player(name="BB", is_human=False, stack=3000),
        ]
        state = start_new_hand(players, button=0, rng=random.Random(12))

        apply_action(state, 0, "raise", 40)
        apply_action(state, 1, "call")
        apply_action(state, 2, "raise", 60)  # a complete +20 raise
        apply_action(state, 0, "call")

        legal_types = [action["type"] for action in legal_actions(state, 1)["actions"]]
        self.assertIn("raise", legal_types)

    def test_cumulative_short_all_ins_can_reopen_raise(self) -> None:
        players = [
            Player(name="BTN", is_human=True, stack=3000),
            Player(name="SB short", is_human=False, stack=50),
            Player(name="BB short", is_human=False, stack=60),
            Player(name="UTG", is_human=False, stack=3000),
        ]
        state = start_new_hand(players, button=0, rng=random.Random(13))

        apply_action(state, 3, "raise", 40)
        apply_action(state, 0, "call")
        apply_action(state, 1, "raise", 50)  # incomplete +10
        apply_action(state, 2, "raise", 60)  # another incomplete +10
        apply_action(state, 3, "call")

        # BTN acted at 40 and now faces a cumulative +20, equal to the last
        # complete raise size, so betting is reopened.
        legal_types = [action["type"] for action in legal_actions(state, 0)["actions"]]
        self.assertIn("raise", legal_types)

    def test_random_legal_play_terminates_and_conserves_chips(self) -> None:
        rng = random.Random(20260714)

        for player_count in (4, 6, 8):
            for hand_number in range(30):
                players = [
                    Player(name=f"P{seat}", is_human=(seat == 0), stack=3000)
                    for seat in range(player_count)
                ]
                state = start_new_hand(
                    players,
                    button=hand_number % player_count,
                    hand_number=hand_number + 1,
                    rng=rng,
                )

                actions = 0
                while state.street != Street.HAND_OVER:
                    choices = legal_actions(state, state.to_act)["actions"]
                    choice = rng.choice(choices)
                    action = choice["type"]
                    amount = 0
                    if action == "call":
                        amount = choice["amount"]
                    elif action == "bet":
                        amount = rng.choice([choice["min"], choice["max"]])
                    elif action == "raise":
                        amount = rng.choice([choice["min_to"], choice["max_to"]])
                    apply_action(state, state.to_act, action, amount)
                    actions += 1
                    self.assertLess(actions, 500, "betting round did not terminate")

                self.assertEqual(sum(p.stack for p in state.players), 3000 * player_count)
                self.assertEqual(state.pot, 0)

    def test_state_and_llm_prompt_hide_other_players_hole_cards(self) -> None:
        players = [
            Player(name="You", is_human=True, stack=3000),
            Player(name="Stone", is_human=False, personality="nit", stack=3000),
            Player(name="Wolf", is_human=False, personality="lag", stack=3000),
            Player(name="Shark", is_human=False, personality="gto", stack=3000),
        ]
        state = start_new_hand(players, button=0, rng=random.Random(7))

        stone_view = view_for(state, 1)
        self.assertIsNotNone(stone_view["players"][1]["hole_cards"])
        self.assertIsNone(stone_view["players"][0]["hole_cards"])
        self.assertIsNone(stone_view["players"][2]["hole_cards"])
        self.assertIsNone(stone_view["players"][3]["hole_cards"])

        prompt = build_situation_prompt(state, 1)
        own_cards = {str(card) for card in state.players[1].hole_cards}
        other_cards = {
            str(card)
            for seat, player in enumerate(state.players)
            if seat != 1
            for card in player.hole_cards
        }
        for card in own_cards:
            self.assertIn(card, prompt)
        for card in other_cards:
            self.assertNotIn(card, prompt)

    def test_rules_decision_uses_injected_rng_without_mutating_state(self) -> None:
        players = [
            Player(name="You", is_human=True, stack=3000),
            Player(name="R1", is_human=False, personality="nit_rules", stack=3000),
            Player(name="R2", is_human=False, personality="gto_rules", stack=3000),
            Player(name="R3", is_human=False, personality="lag_rules", stack=3000),
        ]
        state = start_new_hand(players, button=0, rng=random.Random(42))
        before = copy.deepcopy(state)

        decision_one = decide(state, state.to_act, rng=random.Random(99))
        decision_two = decide(copy.deepcopy(before), before.to_act, rng=random.Random(99))

        self.assertEqual(decision_one, decision_two)
        self.assertTrue(decision_one["reasoning_key"].startswith("reason."))
        self.assertEqual(state, before)


if __name__ == "__main__":
    unittest.main()
