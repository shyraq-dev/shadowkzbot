"""
ShadowKZ Bot - v1.1 мүмкіндіктеріне арналған unit-тесттер:
схема миграциясы, топ баптаулары, Wanderer оқиғалары және бейтарап бонус жеңіс баптауы.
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
from utils import NightAction, resolve_day_votes, resolve_night  # noqa: E402


def _p(uid: int, role: str, *, full_name: str | None = None, is_alive: bool = True, saved_count: int = 0) -> dict:
    info = ROLE_INFO[role]
    return {
        "user_id": uid,
        "role": role,
        "team": info.team,
        "is_alive": is_alive,
        "self_heals_used": 0,
        "saved_count": saved_count,
        "full_name": full_name or f"Player {uid}",
    }


class TestV11DatabaseAndSettings(unittest.TestCase):
    def test_migration_adds_neutral_bonus_win_column(self) -> None:
        async def _run() -> None:
            db = Database(":memory:")
            await db.connect()
            try:
                # Ескі v1.0 groups кестесін (neutral_bonus_win бағаны жоқ) жасау
                await db.conn.executescript(
                    """
                    CREATE TABLE groups (
                        chat_id INTEGER PRIMARY KEY,
                        title TEXT NOT NULL DEFAULT '',
                        language TEXT NOT NULL DEFAULT 'kk',
                        registration_time INTEGER NOT NULL DEFAULT 60,
                        night_time INTEGER NOT NULL DEFAULT 60,
                        discussion_time INTEGER NOT NULL DEFAULT 60,
                        voting_time INTEGER NOT NULL DEFAULT 45,
                        silent_mode INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL DEFAULT (datetime('now')),
                        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                    );
                    INSERT INTO groups (chat_id, title) VALUES (-1001, 'Old Group');
                    """
                )
                await db.init_db()
                group = await db.get_or_create_group(-1001)
                self.assertEqual(group["title"], "Old Group")
                self.assertEqual(group["neutral_bonus_win"], 1)
            finally:
                await db.close()

        asyncio.run(_run())

    def test_update_group_settings_validation_and_title_preservation(self) -> None:
        async def _run() -> None:
            db = Database(":memory:")
            await db.init_db()
            try:
                g = await db.get_or_create_group(-2002, "Mafia KZ")
                self.assertEqual(g["title"], "Mafia KZ")

                g2 = await db.update_group_settings(
                    -2002,
                    registration_time=90,
                    silent_mode=1,
                    neutral_bonus_win=0,
                )
                self.assertEqual(g2["title"], "Mafia KZ")
                self.assertEqual(g2["registration_time"], 90)
                self.assertEqual(g2["silent_mode"], 1)
                self.assertEqual(g2["neutral_bonus_win"], 0)

                with self.assertRaises(ValueError):
                    await db.update_group_settings(-2002, registration_time=5)
                with self.assertRaises(ValueError):
                    await db.update_group_settings(-2002, unknown_flag=1)
                with self.assertRaises(ValueError):
                    await db.update_group_settings(-2002)
            finally:
                await db.close()

        asyncio.run(_run())


class TestV11WandererAndBonusFlag(unittest.TestCase):
    def test_wanderer_observes_saved_attack_and_escapes_html(self) -> None:
        players = [
            _p(1, "boss"),
            _p(2, "doctor"),
            _p(3, "wanderer"),
            _p(4, "citizen", full_name="<Aibol & Co>"),
        ]
        res = resolve_night(
            players,
            [
                NightAction(1, "kill", 4),
                NightAction(2, "heal", 4),
            ],
            rng=random.Random(0),
        )
        self.assertIn(3, res.wanderer_reports)
        self.assertIn("&lt;Aibol &amp; Co&gt;", res.wanderer_reports[3])
        self.assertNotIn("<Aibol & Co>", res.wanderer_reports[3])

    def test_include_bonus_winners_false_disables_neutral_bonus(self) -> None:
        players = [
            _p(1, "boss"),
            _p(2, "sniper"),
            _p(3, "bodyguard", saved_count=1),
            _p(4, "gossip"),
        ]
        night_res = resolve_night(
            players,
            [NightAction(2, "kill", 1)],
            include_bonus_winners=False,
        )
        self.assertEqual(night_res.winner, "peaceful")
        self.assertEqual(night_res.bonus_winners, [])

        day_res = resolve_day_votes(
            players,
            {2: 1, 3: 1, 4: 1},
            include_bonus_winners=False,
        )
        self.assertEqual(day_res.winner, "peaceful")
        self.assertEqual(day_res.bonus_winners, [])


if __name__ == "__main__":
    unittest.main()
