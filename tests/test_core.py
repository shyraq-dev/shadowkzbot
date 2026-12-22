"""
ShadowKZ Bot - Негізгі модульдерге арналған unit-тесттер (stdlib unittest).
"""

from __future__ import annotations

import os
import sqlite3
import sys
import types
import unittest
from collections import Counter

# python-dotenv орнатылмаған ортада да config/models тесттерін іске қосу
if "dotenv" not in sys.modules:
    _fake_dotenv = types.ModuleType("dotenv")
    _fake_dotenv.load_dotenv = lambda dotenv_path=None, override=False: True  # type: ignore[attr-defined]
    sys.modules["dotenv"] = _fake_dotenv

import config  # noqa: E402
from database import models  # noqa: E402


class TestConfigAndBalance(unittest.TestCase):
    def test_calculate_team_counts_range_and_formula(self) -> None:
        prev = (0, 0, 0)
        for n in range(4, 31):
            counts = config.calculate_team_counts(n)
            p, s, neu = counts["peaceful"], counts["shadow"], counts["neutral"]
            self.assertEqual(p + s + neu, n)
            self.assertEqual(s, n // 3)
            self.assertLessEqual(s / n, 1 / 3 + 1e-9)
            self.assertGreater(p, s)
            self.assertGreaterEqual(p, prev[0])
            self.assertGreaterEqual(s, prev[1])
            self.assertGreaterEqual(neu, prev[2])
            prev = (p, s, neu)

        self.assertEqual(config.calculate_team_counts(4), {"peaceful": 3, "shadow": 1, "neutral": 0})
        self.assertEqual(config.calculate_team_counts(15), {"peaceful": 10, "shadow": 5, "neutral": 0})
        self.assertEqual(config.calculate_team_counts(30), {"peaceful": 16, "shadow": 10, "neutral": 4})

    def test_calculate_team_counts_out_of_bounds(self) -> None:
        with self.assertRaises(ValueError):
            config.calculate_team_counts(3)
        with self.assertRaises(ValueError):
            config.calculate_team_counts(31)

    def test_validate_config_accepts_4_players_and_rejects_3(self) -> None:
        cfg = config.Config(
            tg_bot=config.TgBot(token="123456:ABCdef_test", owner_id=42),
            db=config.DatabaseConfig(path="shadowkz.db"),
            game=config.GameConfig(min_players=4, max_players=30),
            economy=config.EconomyConfig(),
        )
        self.assertTrue(config.validate_config(cfg))

        cfg.game.min_players = 3
        with self.assertRaises(ValueError):
            config.validate_config(cfg)

    def test_validate_config_catches_arbitrage(self) -> None:
        cfg = config.Config(
            tg_bot=config.TgBot(token="123456:ABCdef_test", owner_id=42),
            db=config.DatabaseConfig(path="shadowkz.db"),
            game=config.GameConfig(),
            economy=config.EconomyConfig(),
        )
        cfg.economy.exchange_rates["diamond_to_coin"][5] = 1000
        with self.assertRaises(ValueError):
            config.validate_config(cfg)

    def test_load_config_parses_env(self) -> None:
        old = dict(os.environ)
        try:
            os.environ["BOT_TOKEN"] = "987654:XYZ_token"
            os.environ["OWNER_ID"] = "777"
            os.environ["DEBUG"] = "yes"
            os.environ["PAYMENT_TOKEN"] = "   "
            cfg = config.load_config()
            self.assertEqual(cfg.tg_bot.owner_id, 777)
            self.assertTrue(cfg.debug)
            self.assertIsNone(cfg.tg_bot.payment_token)
            self.assertTrue(config.validate_config(cfg))
        finally:
            os.environ.clear()
            os.environ.update(old)


class TestRolesAndWinConditions(unittest.TestCase):
    def test_role_catalog_integrity(self) -> None:
        self.assertEqual(len(models.ROLE_INFO), 16)
        self.assertEqual(sum(len(v) for v in models.ROLES.values()), 16)
        self.assertEqual(models.ROLE_INFO["doctor"].name_kk, "Емші")
        for role in models.ROLE_INFO.values():
            self.assertIn(role.team, models.TEAMS)
            self.assertNotIn("Артқа", role.description_kk)

    def test_build_role_pool_exact_progression(self) -> None:
        for n in range(4, 31):
            pool = models.build_role_pool(n)
            self.assertEqual(len(pool), n)
            counts = Counter(pool)
            team_totals = Counter(models.ROLE_INFO[r].team for r in pool)
            expected = config.calculate_team_counts(n)
            self.assertEqual(team_totals["peaceful"], expected["peaceful"])
            self.assertEqual(team_totals["shadow"], expected["shadow"])
            self.assertEqual(team_totals["neutral"], expected["neutral"])
            self.assertEqual(counts["boss"], 1)

        # Бекітілген негізгі шектер
        self.assertEqual(Counter(models.build_role_pool(4)), Counter({"citizen": 3, "boss": 1}))
        self.assertIn("doctor", models.build_role_pool(5))
        self.assertIn("lucky", models.build_role_pool(7))
        self.assertIn("detective", models.build_role_pool(8))
        self.assertIn("wanderer", models.build_role_pool(8))
        self.assertIn("vengeful", models.build_role_pool(10))
        self.assertIn("butterfly", models.build_role_pool(12))
        self.assertIn("junior_detective", models.build_role_pool(13))
        self.assertIn("sniper", models.build_role_pool(15))
        self.assertNotIn("journalist", models.build_role_pool(15))
        self.assertIn("journalist", models.build_role_pool(16))
        self.assertIn("bodyguard", models.build_role_pool(17))
        self.assertIn("gossip", models.build_role_pool(20))
        self.assertIn("killer", models.build_role_pool(23))
        self.assertIn("wizard", models.build_role_pool(26))

    def test_check_winner_all_edge_cases(self) -> None:
        p = lambda team, role: {"team": team, "role": role}
        self.assertEqual(models.check_winner([]), "draw")
        self.assertEqual(models.check_winner([p("peaceful", "citizen"), p("neutral", "gossip")]), "peaceful")
        self.assertEqual(models.check_winner([p("neutral", "killer"), p("peaceful", "citizen")]), "killer")
        self.assertEqual(models.check_winner([p("neutral", "killer")]), "killer")
        self.assertIsNone(
            models.check_winner([p("neutral", "killer"), p("peaceful", "citizen"), p("neutral", "gossip")])
        )
        self.assertIsNone(
            models.check_winner([p("peaceful", "citizen")] * 10 + [p("shadow", "henchman")])
        )
        self.assertEqual(
            models.check_winner([p("peaceful", "citizen")] * 2 + [p("shadow", "boss"), p("shadow", "henchman")]),
            "shadow",
        )
        self.assertIsNone(models.check_winner([p("shadow", "boss"), p("neutral", "killer")]))
        self.assertEqual(
            models.check_winner([p("shadow", "boss"), p("shadow", "henchman"), p("neutral", "killer")]),
            "shadow",
        )
        self.assertEqual(
            models.check_winner([p("shadow", "boss"), p("shadow", "henchman"), p("shadow", "journalist"), p("peaceful", "citizen"), p("neutral", "killer")]),
            "shadow",
        )

    def test_get_bonus_winners(self) -> None:
        players = [
            {"user_id": 1, "role": "bodyguard", "is_alive": False, "saved_count": 1},
            {"user_id": 2, "role": "bodyguard", "is_alive": True, "saved_count": 0},
            {"user_id": 3, "role": "gossip", "is_alive": True, "saved_count": 0},
            {"user_id": 4, "role": "gossip", "is_alive": False, "saved_count": 0},
            {"user_id": 5, "role": "wizard", "is_alive": True, "saved_count": 0},
            {"user_id": 6, "role": "citizen", "is_alive": True, "saved_count": 0},
        ]
        self.assertEqual(models.get_bonus_winners(players), [1, 3, 5])


class TestSchemaSQL(unittest.TestCase):
    def test_schema_creates_all_12_tables_and_enforces_constraints(self) -> None:
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(models.SCHEMA_SQL)
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            expected = {
                "users",
                "groups",
                "games",
                "players",
                "game_actions",
                "votes",
                "inventory",
                "transactions",
                "suggestions",
                "feedbacks",
                "next_game_notifications",
                "group_stats",
            }
            self.assertEqual(tables, expected)

            # Баланстың теріс болмауын тексеру (CHECK constraint)
            conn.execute("INSERT INTO users (user_id, full_name, coins) VALUES (1, 'Test', 10)")
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE users SET coins = -5 WHERE user_id = 1")

            # Шетелдік кілт (foreign key) тексеруі
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO games (chat_id) VALUES (999999)")
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
