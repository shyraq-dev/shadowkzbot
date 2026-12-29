"""
ShadowKZ Bot - Async SQLite Database Layer
aiosqlite арқылы дерекқормен асинхронды жұмыс
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

import aiosqlite

from database.models import ROLE_INFO, SCHEMA_SQL

_ALLOWED_CURRENCIES = {"coins", "diamonds"}


class Database:
    """ShadowKZ ботына арналған асинхронды SQLite қабаты"""

    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Дерекқорға қосылмаған! Алдымен await db.connect() шақырыңыз.")
        return self._conn

    async def connect(self) -> None:
        """Дерекқорға қосылу және PRAGMA баптауларын орнату"""
        if self._conn is not None:
            return
        conn = await aiosqlite.connect(self.path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        await conn.execute("PRAGMA journal_mode = WAL;")
        await conn.execute("PRAGMA busy_timeout = 5000;")
        self._conn = conn

    async def close(self) -> None:
        """Дерекқор байланысын қауіпсіз жабу"""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def init_db(self) -> None:
        """Қосылып, барлық кестелер мен индекстерді құру (миграциямен)"""
        await self.connect()
        await self.conn.executescript(SCHEMA_SQL)
        await self._migrate_schema()
        await self.conn.commit()

    async def _migrate_schema(self) -> None:
        """Ескі дерекқорларды жаңа бағандармен қауіпсіз жаңарту"""
        async with self.conn.execute("PRAGMA table_info(groups)") as cursor:
            columns = {str(row[1]) for row in await cursor.fetchall()}
        if "neutral_bonus_win" not in columns:
            await self.conn.execute(
                """
                ALTER TABLE groups
                ADD COLUMN neutral_bonus_win INTEGER NOT NULL DEFAULT 1
                CHECK (neutral_bonus_win IN (0, 1))
                """
            )

    # -------------------- USERS --------------------

    async def get_or_create_user(
        self,
        user_id: int,
        full_name: str,
        username: Optional[str] = None,
    ) -> dict[str, Any]:
        """Қолданушыны табу немесе жаңадан құру (атын/username-ін жаңартады)"""
        await self.conn.execute(
            """
            INSERT INTO users (user_id, username, full_name)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                updated_at = datetime('now')
            """,
            (user_id, username, full_name),
        )
        await self.conn.commit()
        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        """Қолданушыны ID бойынша алу"""
        async with self.conn.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def update_balance(
        self,
        user_id: int,
        currency: str,
        amount: int,
        reason: str,
        *,
        allow_clamp_to_zero: bool = False,
    ) -> int:
        """
        Балансты атомарлы түрде өзгертіп, транзакцияны жазу.

        Args:
            allow_clamp_to_zero: True болса (мысалы, жеңіліс айыбы), баланс 0-ден төмен түспейді.
                                 False болса (мысалы, дүкенде сатып алу), қаражат жетпесе ValueError.
        """
        if currency not in _ALLOWED_CURRENCIES:
            raise ValueError(f"Белгісіз валюта: {currency!r}")

        async with self._lock:
            async with self.conn.execute(
                f"SELECT {currency} FROM users WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if row is None:
                    raise ValueError(f"Қолданушы табылмады: {user_id}")
                current = int(row[0])

            new_balance = current + amount
            if new_balance < 0:
                if not allow_clamp_to_zero:
                    raise ValueError(f"{currency} жеткіліксіз!")
                new_balance = 0

            applied_delta = new_balance - current
            await self.conn.execute(
                f"""
                UPDATE users
                SET {currency} = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (new_balance, user_id),
            )
            await self.conn.execute(
                """
                INSERT INTO transactions (user_id, currency, amount, reason)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, currency, applied_delta, reason),
            )
            await self.conn.commit()
            return new_balance

    async def record_game_result(
        self,
        user_id: int,
        chat_id: int,
        won: bool,
        *,
        win_coins: int = 100,
        lose_coins: int = -50,
        win_rating: int = 10,
        lose_rating: int = -5,
        streak_required: int = 5,
        streak_diamonds: int = 5,
    ) -> dict[str, Any]:
        """Ойын нәтижесін, рейтингті, win streak және топ статистикасын жаңарту"""
        async with self._lock:
            user = await self.get_user(user_id)
            if user is None:
                raise ValueError(f"Қолданушы табылмады: {user_id}")

            coin_delta = win_coins if won else lose_coins
            rating_delta = win_rating if won else lose_rating
            new_streak = int(user["win_streak"]) + 1 if won else 0
            new_best = max(int(user["best_streak"]), new_streak)
            award_diamonds = (
                streak_diamonds
                if (won and streak_required > 0 and new_streak % streak_required == 0)
                else 0
            )

            new_coins = max(0, int(user["coins"]) + coin_delta)
            new_rating = max(0, int(user["rating"]) + rating_delta)
            new_diamonds = int(user["diamonds"]) + award_diamonds

            await self.conn.execute(
                """
                UPDATE users
                SET coins = ?,
                    diamonds = ?,
                    rating = ?,
                    games_played = games_played + 1,
                    games_won = games_won + ?,
                    win_streak = ?,
                    best_streak = ?,
                    updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (new_coins, new_diamonds, new_rating, 1 if won else 0, new_streak, new_best, user_id),
            )
            await self.conn.execute(
                """
                INSERT INTO transactions (user_id, currency, amount, reason)
                VALUES (?, 'coins', ?, ?)
                """,
                (user_id, new_coins - int(user["coins"]), "game_win" if won else "game_loss"),
            )
            if award_diamonds:
                await self.conn.execute(
                    """
                    INSERT INTO transactions (user_id, currency, amount, reason)
                    VALUES (?, 'diamonds', ?, ?)
                    """,
                    (user_id, award_diamonds, f"win_streak_{new_streak}"),
                )
            await self.conn.execute(
                "INSERT OR IGNORE INTO groups (chat_id) VALUES (?)",
                (chat_id,),
            )
            await self.conn.execute(
                """
                INSERT INTO group_stats (chat_id, user_id, games_played, games_won, rating)
                VALUES (?, ?, 1, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    games_played = games_played + 1,
                    games_won = games_won + excluded.games_won,
                    rating = MAX(0, group_stats.rating + ?),
                    updated_at = datetime('now')
                """,
                (chat_id, user_id, 1 if won else 0, max(0, rating_delta), rating_delta),
            )
            await self.conn.commit()
            return {
                "coins": new_coins,
                "diamonds": new_diamonds,
                "rating": new_rating,
                "win_streak": new_streak,
                "awarded_diamonds": award_diamonds,
            }

    async def get_top_users(self, limit: int = 15) -> list[dict[str, Any]]:
        """Жалпы рейтинг бойынша үздік ойыншылар тізімі"""
        async with self.conn.execute(
            """
            SELECT user_id, username, full_name, rating, games_played, games_won
            FROM users
            ORDER BY rating DESC, games_won DESC
            LIMIT ?
            """,
            (limit,),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    # -------------------- GROUPS --------------------

    async def get_or_create_group(self, chat_id: int, title: str = "") -> dict[str, Any]:
        """Топты табу немесе жаңадан тіркеу"""
        await self.conn.execute(
            """
            INSERT INTO groups (chat_id, title)
            VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                title = CASE WHEN excluded.title != '' THEN excluded.title ELSE groups.title END,
                updated_at = datetime('now')
            """,
            (chat_id, title),
        )
        await self.conn.commit()
        async with self.conn.execute(
            "SELECT * FROM groups WHERE chat_id = ?",
            (chat_id,),
        ) as cursor:
            row = await cursor.fetchone()
            assert row is not None
            return dict(row)

    async def update_group_settings(self, chat_id: int, **updates: int) -> dict[str, Any]:
        """Топ баптауларын қатаң тексерумен жаңарту"""
        bounds: dict[str, tuple[int, int]] = {
            "registration_time": (20, 300),
            "night_time": (20, 180),
            "discussion_time": (20, 300),
            "voting_time": (20, 180),
            "silent_mode": (0, 1),
            "neutral_bonus_win": (0, 1),
        }
        if not updates:
            raise ValueError("Жаңартылатын баптау көрсетілмеді!")

        fields: list[str] = []
        params: list[int] = []
        for key, value in updates.items():
            if key not in bounds:
                raise ValueError(f"Белгісіз баптау: {key!r}")
            lo, hi = bounds[key]
            int_val = int(value)
            if not (lo <= int_val <= hi):
                raise ValueError(f"{key} мәні {lo}–{hi} аралығында болуы керек!")
            fields.append(f"{key} = ?")
            params.append(int_val)

        await self.get_or_create_group(chat_id)
        fields.append("updated_at = datetime('now')")
        params.append(chat_id)
        await self.conn.execute(
            f"UPDATE groups SET {', '.join(fields)} WHERE chat_id = ?",
            params,
        )
        await self.conn.commit()
        return await self.get_or_create_group(chat_id)

    # -------------------- GAMES --------------------

    async def create_game(self, chat_id: int) -> int:
        """Топта жаңа ойын (registration фазасы) ашу"""
        await self.get_or_create_group(chat_id)
        cursor = await self.conn.execute(
            "INSERT INTO games (chat_id, status, day_number) VALUES (?, 'registration', 0)",
            (chat_id,),
        )
        await self.conn.commit()
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)

    async def get_active_game(self, chat_id: int) -> Optional[dict[str, Any]]:
        """Топтағы аяқталмаған белсенді ойынды алу"""
        async with self.conn.execute(
            """
            SELECT * FROM games
            WHERE chat_id = ? AND status NOT IN ('finished', 'cancelled')
            ORDER BY game_id DESC
            LIMIT 1
            """,
            (chat_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_game(self, game_id: int) -> Optional[dict[str, Any]]:
        """Ойынды ID бойынша алу"""
        async with self.conn.execute(
            "SELECT * FROM games WHERE game_id = ?",
            (game_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def update_game_status(
        self,
        game_id: int,
        status: str,
        *,
        day_number: Optional[int] = None,
        winner_team: Optional[str] = None,
    ) -> None:
        """Ойын статусын, күнін және жеңімпазын жаңарту"""
        fields = ["status = ?"]
        params: list[Any] = [status]

        if day_number is not None:
            fields.append("day_number = ?")
            params.append(day_number)
        if winner_team is not None:
            fields.append("winner_team = ?")
            params.append(winner_team)
        if status == "night":
            fields.append("started_at = COALESCE(started_at, datetime('now'))")
        if status in {"finished", "cancelled"}:
            fields.append("finished_at = datetime('now')")

        params.append(game_id)
        await self.conn.execute(
            f"UPDATE games SET {', '.join(fields)} WHERE game_id = ?",
            params,
        )
        await self.conn.commit()

    # -------------------- PLAYERS --------------------

    async def add_player(self, game_id: int, user_id: int) -> bool:
        """Ойыншыны тіркеу (бұрын қосылған болса False)"""
        cursor = await self.conn.execute(
            """
            INSERT OR IGNORE INTO players (game_id, user_id)
            VALUES (?, ?)
            """,
            (game_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def remove_player(self, game_id: int, user_id: int) -> bool:
        """Ойыншыны тіркеуден шығару"""
        cursor = await self.conn.execute(
            "DELETE FROM players WHERE game_id = ? AND user_id = ?",
            (game_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def get_players(self, game_id: int, *, alive_only: bool = False) -> list[dict[str, Any]]:
        """Ойындағы барлық (немесе тек тірі) ойыншыларды алу"""
        sql = """
            SELECT p.*, u.username, u.full_name
            FROM players p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.game_id = ?
        """
        if alive_only:
            sql += " AND p.is_alive = 1"
        sql += " ORDER BY p.player_id ASC"
        async with self.conn.execute(sql, (game_id,)) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def get_player(self, game_id: int, user_id: int) -> Optional[dict[str, Any]]:
        """Ойыннан бір ойыншыны алу"""
        async with self.conn.execute(
            """
            SELECT p.*, u.username, u.full_name
            FROM players p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.game_id = ? AND p.user_id = ?
            """,
            (game_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def set_player_role(self, game_id: int, user_id: int, role_key: str) -> None:
        """Ойыншыға рөл мен командасын тағайындау"""
        role = ROLE_INFO.get(role_key)
        if role is None:
            raise ValueError(f"Белгісіз рөл: {role_key!r}")
        await self.conn.execute(
            """
            UPDATE players
            SET role = ?, team = ?
            WHERE game_id = ? AND user_id = ?
            """,
            (role.key, role.team, game_id, user_id),
        )
        await self.conn.commit()

    async def kill_player(self, game_id: int, user_id: int, day_number: int, reason: str) -> None:
        """Ойыншыны өлген ретінде белгілеу"""
        await self.conn.execute(
            """
            UPDATE players
            SET is_alive = 0, death_day = ?, death_reason = ?
            WHERE game_id = ? AND user_id = ?
            """,
            (day_number, reason, game_id, user_id),
        )
        await self.conn.commit()

    async def mark_bodyguard_saved(self, game_id: int, user_id: int) -> None:
        """Оққағардың сәтті қорғау санын арттыру"""
        await self.conn.execute(
            """
            UPDATE players
            SET saved_count = saved_count + 1
            WHERE game_id = ? AND user_id = ?
            """,
            (game_id, user_id),
        )
        await self.conn.commit()

    async def increment_self_heal(self, game_id: int, user_id: int) -> None:
        """Емшінің өзін-өзі емдеу санын арттыру"""
        await self.conn.execute(
            """
            UPDATE players
            SET self_heals_used = self_heals_used + 1
            WHERE game_id = ? AND user_id = ?
            """,
            (game_id, user_id),
        )
        await self.conn.commit()

    # -------------------- ACTIONS & VOTES --------------------

    async def clear_actor_actions(self, game_id: int, day_number: int, actor_id: int) -> None:
        """Ойыншының осы түнгі бұрынғы әрекеттерін өшіру (мысалы, Сиқыршы режим ауыстырғанда)"""
        await self.conn.execute(
            """
            DELETE FROM game_actions
            WHERE game_id = ? AND day_number = ? AND actor_id = ?
            """,
            (game_id, day_number, actor_id),
        )
        await self.conn.commit()

    async def record_action(
        self,
        game_id: int,
        day_number: int,
        actor_id: int,
        action_type: str,
        target_id: Optional[int],
    ) -> None:
        """Түнгі әрекетті сақтау немесе жаңарту"""
        await self.conn.execute(
            """
            INSERT INTO game_actions (game_id, day_number, actor_id, target_id, action_type)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(game_id, day_number, actor_id, action_type) DO UPDATE SET
                target_id = excluded.target_id,
                created_at = datetime('now')
            """,
            (game_id, day_number, actor_id, target_id, action_type),
        )
        await self.conn.commit()

    async def get_night_actions(self, game_id: int, day_number: int) -> list[dict[str, Any]]:
        """Бір түннің барлық әрекеттерін алу"""
        async with self.conn.execute(
            """
            SELECT * FROM game_actions
            WHERE game_id = ? AND day_number = ?
            ORDER BY action_id ASC
            """,
            (game_id, day_number),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def record_vote(
        self,
        game_id: int,
        day_number: int,
        voter_id: int,
        target_id: Optional[int],
    ) -> None:
        """Күндізгі дауысты сақтау немесе өзгерту"""
        await self.conn.execute(
            """
            INSERT INTO votes (game_id, day_number, voter_id, target_id)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(game_id, day_number, voter_id) DO UPDATE SET
                target_id = excluded.target_id,
                created_at = datetime('now')
            """,
            (game_id, day_number, voter_id, target_id),
        )
        await self.conn.commit()

    async def get_votes(self, game_id: int, day_number: int) -> list[dict[str, Any]]:
        """Бір күннің барлық дауыстарын алу"""
        async with self.conn.execute(
            """
            SELECT * FROM votes
            WHERE game_id = ? AND day_number = ?
            ORDER BY vote_id ASC
            """,
            (game_id, day_number),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    # -------------------- INVENTORY --------------------

    async def add_item(self, user_id: int, item_key: str, quantity: int = 1) -> None:
        """Инвентарьға зат қосу"""
        if quantity <= 0:
            raise ValueError("Зат саны оң болуы керек!")
        await self.conn.execute(
            """
            INSERT INTO inventory (user_id, item_key, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, item_key) DO UPDATE SET
                quantity = quantity + excluded.quantity
            """,
            (user_id, item_key, quantity),
        )
        await self.conn.commit()

    async def get_inventory(self, user_id: int) -> dict[str, int]:
        """Қолданушының инвентарын алу"""
        async with self.conn.execute(
            "SELECT item_key, quantity FROM inventory WHERE user_id = ? AND quantity > 0",
            (user_id,),
        ) as cursor:
            return {str(row["item_key"]): int(row["quantity"]) for row in await cursor.fetchall()}

    async def consume_item(self, user_id: int, item_key: str, quantity: int = 1) -> bool:
        """Затты пайдалану (жеткілікті болса True)"""
        if quantity <= 0:
            raise ValueError("Зат саны оң болуы керек!")
        cursor = await self.conn.execute(
            """
            UPDATE inventory
            SET quantity = quantity - ?
            WHERE user_id = ? AND item_key = ? AND quantity >= ?
            """,
            (quantity, user_id, item_key, quantity),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def get_users_with_item(self, user_ids: list[int], item_key: str) -> set[int]:
        """Берілген ойыншылардың ішінде заты бар user_id жиынын қайтару"""
        if not user_ids:
            return set()
        placeholders = ",".join("?" for _ in user_ids)
        async with self.conn.execute(
            f"""
            SELECT user_id FROM inventory
            WHERE item_key = ? AND quantity > 0 AND user_id IN ({placeholders})
            """,
            [item_key, *user_ids],
        ) as cursor:
            return {int(row["user_id"]) for row in await cursor.fetchall()}

    # -------------------- ATOMIC SHOP & EXCHANGE --------------------

    async def exchange_currency(
        self,
        user_id: int,
        from_currency: str,
        from_amount: int,
        to_currency: str,
        to_amount: int,
    ) -> dict[str, int]:
        """Екі валюта арасында атомарлы айырбастау (race-condition қаупінсіз)"""
        if from_currency not in _ALLOWED_CURRENCIES or to_currency not in _ALLOWED_CURRENCIES:
            raise ValueError("Белгісіз валюта!")
        if from_currency == to_currency:
            raise ValueError("Бір валютаны өзіне айырбастауға болмайды!")
        if from_amount <= 0 or to_amount <= 0:
            raise ValueError("Айырбастау сомасы оң болуы керек!")

        async with self._lock:
            async with self.conn.execute(
                "SELECT coins, diamonds FROM users WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if row is None:
                    raise ValueError(f"Қолданушы табылмады: {user_id}")
                balances = {"coins": int(row["coins"]), "diamonds": int(row["diamonds"])}

            if balances[from_currency] < from_amount:
                raise ValueError(f"{from_currency} жеткіліксіз!")

            balances[from_currency] -= from_amount
            balances[to_currency] += to_amount

            await self.conn.execute(
                """
                UPDATE users
                SET coins = ?, diamonds = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (balances["coins"], balances["diamonds"], user_id),
            )
            reason = f"exchange_{from_currency}_to_{to_currency}"
            await self.conn.execute(
                """
                INSERT INTO transactions (user_id, currency, amount, reason)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, from_currency, -from_amount, reason),
            )
            await self.conn.execute(
                """
                INSERT INTO transactions (user_id, currency, amount, reason)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, to_currency, to_amount, reason),
            )
            await self.conn.commit()
            return balances

    async def buy_item(
        self,
        user_id: int,
        item_key: str,
        *,
        cost_coins: int = 0,
        cost_diamonds: int = 0,
        quantity: int = 1,
    ) -> dict[str, int]:
        """Дүкеннен затты атомарлы сатып алу (баланс пен инвентарь бірге жаңарады)"""
        if cost_coins < 0 or cost_diamonds < 0 or (cost_coins == 0 and cost_diamonds == 0):
            raise ValueError("Сатып алу бағасы қате!")
        if quantity <= 0:
            raise ValueError("Зат саны оң болуы керек!")

        total_coins = cost_coins * quantity
        total_diamonds = cost_diamonds * quantity

        async with self._lock:
            async with self.conn.execute(
                "SELECT coins, diamonds FROM users WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if row is None:
                    raise ValueError(f"Қолданушы табылмады: {user_id}")
                coins = int(row["coins"])
                diamonds = int(row["diamonds"])

            if coins < total_coins:
                raise ValueError("coins жеткіліксіз!")
            if diamonds < total_diamonds:
                raise ValueError("diamonds жеткіліксіз!")

            new_coins = coins - total_coins
            new_diamonds = diamonds - total_diamonds

            await self.conn.execute(
                """
                UPDATE users
                SET coins = ?, diamonds = ?, updated_at = datetime('now')
                WHERE user_id = ?
                """,
                (new_coins, new_diamonds, user_id),
            )
            await self.conn.execute(
                """
                INSERT INTO inventory (user_id, item_key, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, item_key) DO UPDATE SET
                    quantity = quantity + excluded.quantity
                """,
                (user_id, item_key, quantity),
            )
            if total_coins:
                await self.conn.execute(
                    """
                    INSERT INTO transactions (user_id, currency, amount, reason)
                    VALUES (?, 'coins', ?, ?)
                    """,
                    (user_id, -total_coins, f"shop_buy_{item_key}"),
                )
            if total_diamonds:
                await self.conn.execute(
                    """
                    INSERT INTO transactions (user_id, currency, amount, reason)
                    VALUES (?, 'diamonds', ?, ?)
                    """,
                    (user_id, -total_diamonds, f"shop_buy_{item_key}"),
                )
            await self.conn.commit()
            return {"coins": new_coins, "diamonds": new_diamonds}

    # -------------------- FEEDBACK & NOTIFICATIONS --------------------

    async def add_suggestion(self, user_id: int, content: str, chat_id: Optional[int] = None) -> int:
        """Ұсынысты сақтау"""
        cursor = await self.conn.execute(
            "INSERT INTO suggestions (user_id, chat_id, content) VALUES (?, ?, ?)",
            (user_id, chat_id, content),
        )
        await self.conn.commit()
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)

    async def add_feedback(self, user_id: int, content: str) -> int:
        """Кері байланысты сақтау"""
        cursor = await self.conn.execute(
            "INSERT INTO feedbacks (user_id, content) VALUES (?, ?)",
            (user_id, content),
        )
        await self.conn.commit()
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)

    async def toggle_next_game_notification(self, chat_id: int, user_id: int) -> bool:
        """Келесі ойын хабарламасына жазылу / бас тарту (True = жазылды)"""
        await self.get_or_create_group(chat_id)
        async with self.conn.execute(
            "SELECT 1 FROM next_game_notifications WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ) as cursor:
            exists = await cursor.fetchone() is not None

        if exists:
            await self.conn.execute(
                "DELETE FROM next_game_notifications WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            await self.conn.commit()
            return False

        await self.conn.execute(
            "INSERT INTO next_game_notifications (chat_id, user_id) VALUES (?, ?)",
            (chat_id, user_id),
        )
        await self.conn.commit()
        return True

    async def get_next_game_subscribers(self, chat_id: int) -> list[int]:
        """Келесі ойын хабарламасына жазылғандардың user_id тізімі"""
        async with self.conn.execute(
            "SELECT user_id FROM next_game_notifications WHERE chat_id = ?",
            (chat_id,),
        ) as cursor:
            return [int(row["user_id"]) for row in await cursor.fetchall()]

    async def get_group_stats(self, chat_id: int, limit: int = 50) -> list[dict[str, Any]]:
        """Топ ішіндегі ойыншылар статистикасы"""
        async with self.conn.execute(
            """
            SELECT gs.*, u.username, u.full_name
            FROM group_stats gs
            JOIN users u ON u.user_id = gs.user_id
            WHERE gs.chat_id = ?
            ORDER BY gs.rating DESC, gs.games_won DESC
            LIMIT ?
            """,
            (chat_id, limit),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]
