"""
ShadowKZ Bot - Экономика, дүкен заттары және рөл билеттеріне арналған unit-тесттер.
"""

from __future__ import annotations

import asyncio
import random
import sqlite3
import sys
import types
import unittest

if "dotenv" not in sys.modules:
    _fake_dotenv = types.ModuleType("dotenv")
    _fake_dotenv.load_dotenv = lambda dotenv_path=None, override=False: True  # type: ignore[attr-defined]
    sys.modules["dotenv"] = _fake_dotenv

# aiosqlite орнатылмаған ортада да DB экономика әдістерін sqlite3 арқылы тестілеу
if "aiosqlite" not in sys.modules:
    class _Cursor:
        def __init__(self, cur: sqlite3.Cursor) -> None:
            self._cur = cur

        @property
        def lastrowid(self):
            return self._cur.lastrowid

        @property
        def rowcount(self):
            return self._cur.rowcount

        async def fetchone(self):
            return self._cur.fetchone()

        async def fetchall(self):
            return self._cur.fetchall()

    class _Conn:
        def __init__(self, path: str) -> None:
            self._conn = sqlite3.connect(path)

        @property
        def row_factory(self):
            return self._conn.row_factory

        @row_factory.setter
        def row_factory(self, val) -> None:
            self._conn.row_factory = val

        def execute(self, sql: str, params=()):
            cur = self._conn.execute(sql, params)

            class _Both:
                def __await__(self):
                    async def _f():
                        res = _Cursor(cur)
                        cur.fetchall()
                        cur.close()
                        return res

                    return _f().__await__()

                async def __aenter__(self):
                    return _Cursor(cur)

                async def __aexit__(self, *args):
                    cur.close()

            return _Both()

        async def executescript(self, sql: str) -> None:
            self._conn.executescript(sql)

        async def commit(self) -> None:
            self._conn.commit()

        async def close(self) -> None:
            self._conn.close()

    _fake_aiosqlite = types.ModuleType("aiosqlite")
    _fake_aiosqlite.Row = sqlite3.Row  # type: ignore[attr-defined]

    async def _connect(path: str):
        return _Conn(path)

    _fake_aiosqlite.connect = _connect  # type: ignore[attr-defined]
    sys.modules["aiosqlite"] = _fake_aiosqlite

from database import ROLE_INFO, Database  # noqa: E402
from utils import NightAction, assign_roles_with_preferences, resolve_night  # noqa: E402


def _p(uid: int, role: str) -> dict:
    info = ROLE_INFO[role]
    return {
        "user_id": uid,
        "role": role,
        "team": info.team,
        "is_alive": True,
        "self_heals_used": 0,
        "saved_count": 0,
        "full_name": f"Player {uid}",
    }


class TestEconomyItemsAndTickets(unittest.TestCase):
    def test_shield_absorbs_attack_and_not_wasted_with_doctor(self) -> None:
        players = [_p(1, "boss"), _p(2, "killer"), _p(3, "doctor"), _p(4, "citizen"), _p(5, "citizen")]
        res = resolve_night(
            players,
            [
                NightAction(1, "kill", 4),
                NightAction(2, "kill", 4),
            ],
            shield_users={4, 5},
        )
        self.assertEqual(res.killed_ids, [])
        self.assertEqual(res.shields_consumed, [4])

        # Емші қорғаған кезде қалқан жұмсалмайды
        res_doc = resolve_night(
            players,
            [
                NightAction(1, "kill", 4),
                NightAction(3, "heal", 4),
            ],
            shield_users={4},
        )
        self.assertEqual(res_doc.killed_ids, [])
        self.assertEqual(res_doc.shields_consumed, [])
        self.assertEqual(res_doc.saved_by_doctor, [3])

    def test_fake_document_consumed_only_on_non_peaceful_detective_check(self) -> None:
        players = [_p(1, "detective"), _p(2, "boss"), _p(3, "citizen"), _p(4, "citizen")]
        res_shadow = resolve_night(
            players,
            [NightAction(1, "check", 2)],
            fake_doc_users={2, 3},
        )
        self.assertIn("Бейбіт тұрғындар", res_shadow.investigations[1])
        self.assertEqual(res_shadow.fake_docs_consumed, [2])

        # Бейбіт ойыншыны тексергенде құжат босқа жұмсалмайды
        res_peaceful = resolve_night(
            players,
            [NightAction(1, "check", 3)],
            fake_doc_users={3},
        )
        self.assertEqual(res_peaceful.fake_docs_consumed, [])

    def test_assign_roles_with_preferences_respects_slots(self) -> None:
        # 10 ойыншыда бейтарап орын жоқ -> neutral билеті жұмсалмайды
        ids_10 = list(range(1, 11))
        assigned_10, used_10 = assign_roles_with_preferences(
            ids_10,
            preferred_teams={1: "shadow", 2: "neutral"},
            rng=random.Random(7),
        )
        self.assertEqual(ROLE_INFO[assigned_10[1]].team, "shadow")
        self.assertEqual(used_10, {1: "shadow"})

        # 20 ойыншыда барлық командада орын бар
        ids_20 = list(range(1, 21))
        assigned_20, used_20 = assign_roles_with_preferences(
            ids_20,
            preferred_teams={1: "shadow", 2: "neutral", 3: "peaceful"},
            rng=random.Random(11),
        )
        self.assertEqual(ROLE_INFO[assigned_20[1]].team, "shadow")
        self.assertEqual(ROLE_INFO[assigned_20[2]].team, "neutral")
        self.assertEqual(ROLE_INFO[assigned_20[3]].team, "peaceful")
        self.assertEqual(used_20, {1: "shadow", 2: "neutral", 3: "peaceful"})

    def test_atomic_buy_and_exchange_currency(self) -> None:
        async def _run() -> None:
            db = Database(":memory:")
            await db.init_db()
            try:
                await db.get_or_create_user(10, "Arman")
                await db.update_balance(10, "coins", 600, "seed")
                await db.update_balance(10, "diamonds", 5, "seed")

                # 1. Зат сатып алу (coins)
                b1 = await db.buy_item(10, "shield", cost_coins=500)
                self.assertEqual(b1, {"coins": 100, "diamonds": 5})
                self.assertEqual(await db.get_inventory(10), {"shield": 1})

                # 2. Қаражат жетпесе қате лақтырады, инвентарь өзгермейді
                with self.assertRaises(ValueError):
                    await db.buy_item(10, "fake_document", cost_coins=200)
                self.assertEqual(await db.get_inventory(10), {"shield": 1})

                # 3. Алмазбен рөл билетін сатып алу
                b2 = await db.buy_item(10, "role_peaceful", cost_diamonds=5)
                self.assertEqual(b2, {"coins": 100, "diamonds": 0})
                self.assertEqual(await db.get_inventory(10), {"shield": 1, "role_peaceful": 1})

                # 4. Валюта айырбастау (100🪙 -> 1💎 -> 100🪙)
                b3 = await db.exchange_currency(10, "coins", 100, "diamonds", 1)
                self.assertEqual(b3, {"coins": 0, "diamonds": 1})
                b4 = await db.exchange_currency(10, "diamonds", 1, "coins", 100)
                self.assertEqual(b4, {"coins": 100, "diamonds": 0})

                # 5. Жеткіліксіз балансқа айырбастау болмайды
                with self.assertRaises(ValueError):
                    await db.exchange_currency(10, "diamonds", 1, "coins", 100)
            finally:
                await db.close()

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
