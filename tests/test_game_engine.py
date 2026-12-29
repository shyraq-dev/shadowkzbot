"""
ShadowKZ Bot - Ойын қозғалтқышына арналған unit-тесттер (utils/game_engine.py).
"""

from __future__ import annotations

import random
import sys
import types
import unittest
from collections import Counter

if "dotenv" not in sys.modules:
    _fake_dotenv = types.ModuleType("dotenv")
    _fake_dotenv.load_dotenv = lambda dotenv_path=None, override=False: True  # type: ignore[attr-defined]
    sys.modules["dotenv"] = _fake_dotenv

from database import ROLE_INFO  # noqa: E402
from utils import NightAction, assign_roles, resolve_day_votes, resolve_night  # noqa: E402


def _p(uid: int, role: str, *, is_alive: bool = True, self_heals_used: int = 0, saved_count: int = 0) -> dict:
    info = ROLE_INFO[role]
    return {
        "user_id": uid,
        "role": role,
        "team": info.team,
        "is_alive": is_alive,
        "self_heals_used": self_heals_used,
        "saved_count": saved_count,
        "full_name": f"Player {uid}",
    }


class _FixedRng(random.Random):
    """Кездейсоқтықты детерминирленген етіп тестілеуге арналған RNG"""

    def __init__(self, rand_value: float = 0.0) -> None:
        super().__init__(0)
        self._rand_value = rand_value

    def random(self) -> float:
        return self._rand_value


class TestAssignRoles(unittest.TestCase):
    def test_assign_roles_all_sizes(self) -> None:
        rng = random.Random(42)
        for n in range(4, 31):
            ids = list(range(100, 100 + n))
            assigned = assign_roles(ids, rng=rng)
            self.assertEqual(set(assigned.keys()), set(ids))
            self.assertEqual(len(assigned), n)
            self.assertEqual(Counter(assigned.values())["boss"], 1)


class TestResolveNight(unittest.TestCase):
    def test_butterfly_blocks_boss_kill(self) -> None:
        players = [_p(1, "boss"), _p(2, "butterfly"), _p(3, "citizen"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=2, action_type="block", target_id=1),
            NightAction(actor_id=1, action_type="kill", target_id=3),
        ]
        res = resolve_night(players, actions)
        self.assertIn(1, res.blocked_ids)
        self.assertEqual(res.killed_ids, [])

    def test_butterfly_blocks_doctor_so_attack_succeeds(self) -> None:
        players = [_p(1, "boss"), _p(2, "butterfly"), _p(3, "doctor"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=2, action_type="block", target_id=3),
            NightAction(actor_id=3, action_type="heal", target_id=4),
            NightAction(actor_id=1, action_type="kill", target_id=4),
        ]
        res = resolve_night(players, actions)
        self.assertEqual(res.killed_ids, [4])
        self.assertEqual(res.saved_by_doctor, [])

    def test_mutual_block_between_butterfly_and_wizard(self) -> None:
        players = [_p(1, "butterfly"), _p(2, "wizard"), _p(3, "boss"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=1, action_type="block", target_id=2),
            NightAction(actor_id=2, action_type="block", target_id=1),
        ]
        res = resolve_night(players, actions)
        self.assertEqual(res.blocked_ids, {1, 2})

    def test_doctor_self_heal_works_once_only(self) -> None:
        players = [_p(1, "boss"), _p(2, "doctor"), _p(3, "citizen"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=1, action_type="kill", target_id=2),
            NightAction(actor_id=2, action_type="heal", target_id=2),
        ]
        res1 = resolve_night(players, actions)
        self.assertEqual(res1.killed_ids, [])
        self.assertEqual(res1.self_heal_used_by, [2])
        self.assertEqual(res1.saved_by_doctor, [2])

        # Екінші рет өзін емдей алмайды
        players[1]["self_heals_used"] = 1
        res2 = resolve_night(players, actions)
        self.assertEqual(res2.killed_ids, [2])
        self.assertEqual(res2.self_heal_used_by, [])

    def test_bodyguard_blocks_two_simultaneous_attacks_and_cannot_self_protect(self) -> None:
        players = [
            _p(1, "boss"),
            _p(2, "killer"),
            _p(3, "bodyguard"),
            _p(4, "citizen"),
            _p(5, "citizen"),
        ]
        actions = [
            NightAction(actor_id=1, action_type="kill", target_id=4),
            NightAction(actor_id=2, action_type="kill", target_id=4),
            NightAction(actor_id=3, action_type="protect", target_id=4),
        ]
        res = resolve_night(players, actions)
        self.assertEqual(res.killed_ids, [])
        self.assertEqual(res.saved_by_bodyguard, [3])

        # Өзін-өзі қорғау еленбейді
        res_self = resolve_night(
            players,
            [
                NightAction(actor_id=1, action_type="kill", target_id=3),
                NightAction(actor_id=3, action_type="protect", target_id=3),
            ],
        )
        self.assertEqual(res_self.killed_ids, [3])

    def test_lucky_50_percent_dodge_and_hit(self) -> None:
        players = [_p(1, "boss"), _p(2, "lucky"), _p(3, "citizen"), _p(4, "citizen")]
        actions = [NightAction(actor_id=1, action_type="kill", target_id=2)]

        res_dodge = resolve_night(players, actions, rng=_FixedRng(0.2))
        self.assertEqual(res_dodge.killed_ids, [])
        self.assertEqual(res_dodge.lucky_dodges, [2])

        res_hit = resolve_night(players, actions, rng=_FixedRng(0.8))
        self.assertEqual(res_hit.killed_ids, [2])
        self.assertEqual(res_hit.lucky_dodges, [])

    def test_detective_fake_document_and_journalist(self) -> None:
        players = [
            _p(1, "detective"),
            _p(2, "journalist"),
            _p(3, "boss"),
            _p(4, "doctor"),
            _p(5, "citizen"),
        ]
        actions = [
            NightAction(actor_id=1, action_type="check", target_id=3),
            NightAction(actor_id=2, action_type="inspect", target_id=4),
        ]
        res_real = resolve_night(players, actions)
        self.assertIn("Көлеңкелі топ", res_real.investigations[1])
        self.assertIn("Емші", res_real.investigations[2])

        res_fake = resolve_night(players, actions, fake_doc_users={3})
        self.assertIn("Бейбіт тұрғындар", res_fake.investigations[1])

    def test_dead_detective_does_not_receive_report(self) -> None:
        players = [_p(1, "detective"), _p(2, "boss"), _p(3, "citizen"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=1, action_type="check", target_id=2),
            NightAction(actor_id=2, action_type="kill", target_id=1),
        ]
        res = resolve_night(players, actions)
        self.assertEqual(res.killed_ids, [1])
        self.assertNotIn(1, res.investigations)

    def test_wizard_hint_and_wanderer_report(self) -> None:
        players = [_p(1, "wizard"), _p(2, "wanderer"), _p(3, "boss"), _p(4, "citizen")]
        actions = [
            NightAction(actor_id=1, action_type="hint", target_id=3),
            NightAction(actor_id=3, action_type="kill", target_id=4),
        ]
        res = resolve_night(players, actions, rng=random.Random(1))
        self.assertIn(1, res.wizard_hints)
        self.assertIn(2, res.wanderer_reports)

    def test_vengeful_retaliates_and_triggers_draw(self) -> None:
        players = [_p(1, "boss"), _p(2, "vengeful")]
        actions = [NightAction(actor_id=1, action_type="kill", target_id=2)]
        res = resolve_night(players, actions)
        self.assertEqual(res.killed_ids, [1, 2])
        self.assertEqual(res.death_reasons[1], "vengeful")
        self.assertEqual(res.winner, "draw")

    def test_sniper_penalty_and_shadow_kill(self) -> None:
        players = [_p(1, "sniper"), _p(2, "citizen"), _p(3, "boss"), _p(4, "citizen")]
        res_bad = resolve_night(players, [NightAction(actor_id=1, action_type="kill", target_id=2)])
        self.assertEqual(res_bad.killed_ids, [1, 2])
        self.assertEqual(res_bad.death_reasons[1], "sniper_guilt")

        res_good = resolve_night(players, [NightAction(actor_id=1, action_type="kill", target_id=3)])
        self.assertEqual(res_good.killed_ids, [3])
        self.assertEqual(res_good.winner, "peaceful")

    def test_boss_and_detective_succession(self) -> None:
        players = [
            _p(1, "boss"),
            _p(2, "henchman"),
            _p(3, "detective"),
            _p(4, "junior_detective"),
            _p(5, "sniper"),
            _p(6, "citizen"),
            _p(7, "citizen"),
        ]
        actions = [
            NightAction(actor_id=1, action_type="kill", target_id=3),
            NightAction(actor_id=5, action_type="kill", target_id=1),
        ]
        res = resolve_night(players, actions)
        self.assertEqual(res.killed_ids, [1, 3])
        self.assertEqual(res.promotions, {2: "boss", 4: "detective"})
        self.assertIsNone(res.winner)

    def test_bonus_winners_included_on_game_end(self) -> None:
        players = [
            _p(1, "boss"),
            _p(2, "sniper"),
            _p(3, "bodyguard", saved_count=1, is_alive=True),
            _p(4, "gossip", is_alive=True),
        ]
        res = resolve_night(players, [NightAction(actor_id=2, action_type="kill", target_id=1)])
        self.assertEqual(res.winner, "peaceful")
        self.assertEqual(res.bonus_winners, [3, 4])


class TestResolveDayVotes(unittest.TestCase):
    def test_plurality_eliminates_boss_and_promotes_henchman(self) -> None:
        players = [_p(1, "boss"), _p(2, "henchman"), _p(3, "citizen"), _p(4, "citizen"), _p(5, "citizen")]
        votes = {3: 1, 4: 1, 5: 2, 1: None, 2: 3}
        res = resolve_day_votes(players, votes)
        self.assertFalse(res.is_tie)
        self.assertEqual(res.eliminated_id, 1)
        self.assertEqual(res.promotions, {2: "boss"})
        self.assertIsNone(res.winner)

    def test_tie_and_empty_votes(self) -> None:
        players = [_p(1, "boss"), _p(2, "citizen"), _p(3, "citizen"), _p(4, "citizen")]
        res_tie = resolve_day_votes(players, {1: 2, 2: 1, 3: 2, 4: 1})
        self.assertTrue(res_tie.is_tie)
        self.assertIsNone(res_tie.eliminated_id)

        res_empty = resolve_day_votes(players, {1: None, 2: None})
        self.assertTrue(res_empty.is_tie)
        self.assertIsNone(res_empty.eliminated_id)

    def test_dead_voter_ignored(self) -> None:
        players = [_p(1, "boss"), _p(2, "citizen"), _p(3, "citizen"), _p(4, "citizen", is_alive=False)]
        res = resolve_day_votes(players, {4: 2, 2: 1})
        self.assertEqual(res.eliminated_id, 1)
        self.assertEqual(res.winner, "peaceful")

    def test_vengeful_lynch_retaliation(self) -> None:
        players = [_p(1, "boss"), _p(2, "vengeful"), _p(3, "citizen"), _p(4, "citizen")]
        res = resolve_day_votes(players, {1: 2, 3: 2, 4: 1}, rng=random.Random(0))
        self.assertEqual(res.eliminated_id, 2)
        self.assertIn(res.retaliated_id, {1, 3})


if __name__ == "__main__":
    unittest.main()
