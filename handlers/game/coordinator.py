"""
ShadowKZ Bot - Game Phase Coordinator
Ойын фазаларының таймерлерін, DM хабарламаларын және фазалар арасындағы ауысуды басқарады.
"""

from __future__ import annotations

import asyncio
import html
import logging
import time
from typing import Any, Optional

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from config import Config
from database import ROLE_INFO, TEAMS, Database
from keyboards import (
    night_action_keyboard,
    registration_keyboard,
    voting_keyboard,
    wizard_choice_keyboard,
)
from utils import NightAction, assign_roles_with_preferences, resolve_day_votes, resolve_night

logger = logging.getLogger("shadowkz.coordinator")

_ACTION_PROMPTS: dict[str, tuple[str, str]] = {
    "detective": ("check", "🕵 Тексеретін ойыншыны таңдаңыз:"),
    "doctor": ("heal", "🩺 Емдейтін ойыншыны таңдаңыз:"),
    "butterfly": ("block", "🦋 Әрекетін блоктайтын ойыншыны таңдаңыз:"),
    "sniper": ("kill", "🎯 Нысанаға алатын ойыншыны таңдаңыз:"),
    "boss": ("kill", "🕴 Шабуыл жасайтын ойыншыны таңдаңыз:"),
    "journalist": ("inspect", "📰 Рөлін білетін ойыншыны таңдаңыз:"),
    "bodyguard": ("protect", "🛡 Қорғайтын ойыншыны таңдаңыз:"),
    "killer": ("kill", "🩸 Жоятын ойыншыны таңдаңыз:"),
}

_DEATH_REASON_KK: dict[str, str] = {
    "shadow_attack": "көлеңкелі топ шабуылынан қаза тапты",
    "killer_attack": "Қаныпезердің қолынан қаза тапты",
    "sniper_shot": "Мерген оғынан қаза тапты",
    "vengeful": "Кекшілдің кегінен қаза тапты",
    "sniper_guilt": "бейбіт тұрғынды атқаны үшін ойыннан шықты",
    "voted": "дауыс беру нәтижесінде шығарылды",
}

_WINNER_TITLE_KK: dict[str, str] = {
    "peaceful": "👥 Бейбіт тұрғындар жеңді!",
    "shadow": "🌑 Көлеңкелі топ жеңді!",
    "killer": "🩸 Қаныпезер жеңді!",
    "draw": "🤝 Тең ойын — ешкім тірі қалмады!",
}


def _esc(name: Any) -> str:
    return html.escape(str(name))


def _role_label(role_key: Optional[str]) -> str:
    role = ROLE_INFO.get(role_key or "")
    return role.label if role else "Белгісіз"


class GameCoordinator:
    """Бір боттағы барлық топ ойындарының фазалық таймерлері мен күйін үйлестіру"""

    def __init__(self, bot: Bot, db: Database, config: Config) -> None:
        self.bot = bot
        self.db = db
        self.config = config
        self._tasks: dict[int, asyncio.Task[None]] = {}
        self._locks: dict[int, asyncio.Lock] = {}
        self._reg_deadlines: dict[int, float] = {}
        self._reg_messages: dict[int, int] = {}
        self._expected_night_actors: dict[int, set[int]] = {}
        self._submitted_night_actors: dict[int, set[int]] = {}
        self._expected_voters: dict[int, set[int]] = {}
        self._submitted_voters: dict[int, set[int]] = {}

    def _lock(self, chat_id: int) -> asyncio.Lock:
        lock = self._locks.get(chat_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[chat_id] = lock
        return lock

    def _cancel_task(self, chat_id: int) -> None:
        task = self._tasks.pop(chat_id, None)
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def _clear_chat_state(self, chat_id: int) -> None:
        self._reg_deadlines.pop(chat_id, None)
        self._reg_messages.pop(chat_id, None)
        self._expected_night_actors.pop(chat_id, None)
        self._submitted_night_actors.pop(chat_id, None)
        self._expected_voters.pop(chat_id, None)
        self._submitted_voters.pop(chat_id, None)

    async def shutdown(self) -> None:
        """Барлық фондық ойын таймерлерін қауіпсіз тоқтату"""
        for chat_id in list(self._tasks.keys()):
            self._cancel_task(chat_id)
            self._clear_chat_state(chat_id)

    async def _safe_send(self, chat_id: int, text: str, reply_markup: Any = None) -> bool:
        try:
            await self.bot.send_message(chat_id, text, reply_markup=reply_markup)
            return True
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            logger.warning("Хабарлама жіберу сәтсіз (chat_id=%s): %s", chat_id, exc)
            return False

    # -------------------- REGISTRATION --------------------

    async def start_registration(self, chat_id: int, title: str = "") -> Optional[int]:
        """Топта жаңа ойынға тіркеуді бастау"""
        async with self._lock(chat_id):
            existing = await self.db.get_active_game(chat_id)
            if existing is not None:
                return None

            group = await self.db.get_or_create_group(chat_id, title)
            game_id = await self.db.create_game(chat_id)
            reg_time = int(group.get("registration_time", self.config.game.registration_time))
            self._reg_deadlines[chat_id] = time.monotonic() + reg_time

            msg = await self.bot.send_message(
                chat_id,
                f"<b>🎭 ShadowKZ — Жаңа ойынға тіркеу басталды!</b>\n\n"
                f"Ойыншылар саны: <b>{self.config.game.min_players}–{self.config.game.max_players}</b>\n"
                f"Уақыт: <b>{reg_time} сек</b>\n\n"
                f"Төмендегі батырманы басып қосылыңыз!\n"
                f"<i>(Рөл хабарламасын алу үшін алдымен ботпен жеке чатта /start басыңыз.)</i>",
                reply_markup=registration_keyboard(game_id),
            )
            self._reg_messages[chat_id] = msg.message_id

            # Келесі ойынға жазылғандарды хабардар ету
            subs = await self.db.get_next_game_subscribers(chat_id)
            for uid in subs:
                await self._safe_send(uid, f"🔔 <b>{_esc(title or 'Топ')}</b> тобында жаңа ShadowKZ ойыны басталды!")

            self._cancel_task(chat_id)
            self._tasks[chat_id] = asyncio.create_task(self._registration_timer(chat_id, game_id))
            return game_id

    async def extend_registration(self, chat_id: int) -> Optional[int]:
        """Тіркеу уақытын config.game.extend_time секундқа ұзарту"""
        async with self._lock(chat_id):
            deadline = self._reg_deadlines.get(chat_id)
            if deadline is None:
                return None
            new_deadline = max(deadline, time.monotonic()) + self.config.game.extend_time
            self._reg_deadlines[chat_id] = new_deadline
            return max(1, int(round(new_deadline - time.monotonic())))

    async def _registration_timer(self, chat_id: int, game_id: int) -> None:
        try:
            while True:
                deadline = self._reg_deadlines.get(chat_id)
                if deadline is None:
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(remaining, 1.0))
            await self.begin_game(chat_id, game_id=game_id)
        except asyncio.CancelledError:
            return

    async def cancel_game(self, chat_id: int) -> bool:
        """Белсенді ойынды тоқтату"""
        async with self._lock(chat_id):
            game = await self.db.get_active_game(chat_id)
            if game is None:
                return False
            self._cancel_task(chat_id)
            self._clear_chat_state(chat_id)
            await self.db.update_game_status(int(game["game_id"]), "cancelled")
            await self._safe_send(chat_id, "🛑 Ойын тоқтатылды.")
            return True

    # -------------------- START & NIGHT --------------------

    async def begin_game(self, chat_id: int, game_id: Optional[int] = None) -> tuple[bool, str]:
        """Рөлдерді үлестіріп, 1-түнді бастау"""
        async with self._lock(chat_id):
            game = await self.db.get_game(game_id) if game_id else await self.db.get_active_game(chat_id)
            if game is None or game["status"] != "registration":
                return False, "Қазір тіркеу фазасы жоқ."

            gid = int(game["game_id"])
            players = await self.db.get_players(gid)
            if len(players) < self.config.game.min_players:
                self._cancel_task(chat_id)
                self._clear_chat_state(chat_id)
                await self.db.update_game_status(gid, "cancelled")
                msg = (
                    f"😔 Ойыншылар саны жеткіліксіз "
                    f"({len(players)}/{self.config.game.min_players}). Ойын болдырылмады."
                )
                await self._safe_send(chat_id, msg)
                return False, msg

            if len(players) > self.config.game.max_players:
                return False, f"Ойыншылар саны {self.config.game.max_players}-дан аспауы керек."

            self._cancel_task(chat_id)
            self._reg_deadlines.pop(chat_id, None)

            player_ids = [int(p["user_id"]) for p in players]
            shadow_tickets = await self.db.get_users_with_item(player_ids, "role_shadow")
            neutral_tickets = await self.db.get_users_with_item(player_ids, "role_neutral")
            peaceful_tickets = await self.db.get_users_with_item(player_ids, "role_peaceful")
            preferred_teams: dict[int, str] = {}
            for uid in player_ids:
                if uid in shadow_tickets:
                    preferred_teams[uid] = "shadow"
                elif uid in neutral_tickets:
                    preferred_teams[uid] = "neutral"
                elif uid in peaceful_tickets:
                    preferred_teams[uid] = "peaceful"

            assigned, used_tickets = assign_roles_with_preferences(
                player_ids,
                preferred_teams=preferred_teams,
            )
            for uid, team_key in used_tickets.items():
                await self.db.consume_item(uid, f"role_{team_key}", 1)
            for uid, role_key in assigned.items():
                await self.db.set_player_role(gid, uid, role_key)

            updated_players = await self.db.get_players(gid)
            shadow_names = [
                f"{_esc(p['full_name'])} ({_role_label(p['role'])})"
                for p in updated_players
                if p["team"] == "shadow"
            ]

            missing_dm: list[str] = []
            for p in updated_players:
                uid = int(p["user_id"])
                role = ROLE_INFO[p["role"]]
                text = (
                    f"<b>🎭 Сіздің рөліңіз: {role.label}</b>\n"
                    f"Команда: <b>{TEAMS[role.team]}</b>\n\n"
                    f"{role.description_kk}"
                )
                if role.team == "shadow" and len(shadow_names) > 1:
                    text += "\n\n<b>🌑 Командаластарыңыз:</b>\n" + "\n".join(f"• {n}" for n in shadow_names)
                if not await self._safe_send(uid, text):
                    missing_dm.append(_esc(p["full_name"]))

            start_msg = (
                f"<b>🎬 Ойын басталды!</b>\n"
                f"Ойыншылар саны: <b>{len(updated_players)}</b>\n"
                f"Барлық ойыншыларға рөлдері жеке хабарламамен жіберілді."
            )
            if missing_dm:
                start_msg += (
                    "\n\n⚠️ Мына ойыншыларға жеке хабарлама жетпеді "
                    "(ботпен /start баспаған): " + ", ".join(missing_dm)
                )
            await self._safe_send(chat_id, start_msg)

            await self._start_night_locked(chat_id, gid, day_number=1)
            return True, "Ойын басталды!"

    async def _start_night_locked(self, chat_id: int, game_id: int, day_number: int) -> None:
        group = await self.db.get_or_create_group(chat_id)
        night_time = int(group.get("night_time", 60))
        await self.db.update_game_status(game_id, "night", day_number=day_number)

        alive = await self.db.get_players(game_id, alive_only=True)
        expected: set[int] = set()

        for p in alive:
            uid = int(p["user_id"])
            role_key = str(p["role"])
            if role_key == "wizard":
                expected.add(uid)
                await self._safe_send(
                    uid,
                    f"<b>🌙 {day_number}-түн — ✨ Сиқыршы</b>\nБүгін түнде не істейсіз?",
                    reply_markup=wizard_choice_keyboard(game_id, day_number),
                )
                continue

            prompt_info = _ACTION_PROMPTS.get(role_key)
            if prompt_info is None:
                continue

            action_type, prompt_text = prompt_info
            targets = self._night_targets_for(p, alive)
            if not targets:
                continue

            expected.add(uid)
            await self._safe_send(
                uid,
                f"<b>🌙 {day_number}-түн</b>\n{prompt_text}",
                reply_markup=night_action_keyboard(game_id, day_number, action_type, targets),
            )

        self._expected_night_actors[chat_id] = expected
        self._submitted_night_actors[chat_id] = set()

        await self._safe_send(
            chat_id,
            f"<b>🌙 {day_number}-түн түсті!</b>\n"
            f"Қала ұйықтап жатыр. Белсенді рөлдер жеке чатта таңдау жасайды ({night_time} сек).",
        )

        self._cancel_task(chat_id)
        if not expected:
            self._tasks[chat_id] = asyncio.create_task(self._delay_and_resolve_night(chat_id, game_id, day_number, 3))
        else:
            self._tasks[chat_id] = asyncio.create_task(
                self._delay_and_resolve_night(chat_id, game_id, day_number, night_time)
            )

    @staticmethod
    def _night_targets_for(actor: dict[str, Any], alive: list[dict[str, Any]]) -> list[dict[str, Any]]:
        actor_id = int(actor["user_id"])
        role_key = str(actor["role"])
        if role_key == "doctor":
            if int(actor.get("self_heals_used", 0)) >= 1:
                return [p for p in alive if int(p["user_id"]) != actor_id]
            return alive
        if role_key in {"boss", "journalist"}:
            return [p for p in alive if p["team"] != "shadow"]
        if role_key in {"bodyguard", "killer", "sniper", "detective", "butterfly", "wizard"}:
            return [p for p in alive if int(p["user_id"]) != actor_id]
        return alive

    async def _delay_and_resolve_night(self, chat_id: int, game_id: int, day_number: int, delay: int) -> None:
        try:
            await asyncio.sleep(delay)
            await self.resolve_night_phase(chat_id, game_id, day_number)
        except asyncio.CancelledError:
            return

    async def mark_night_action_submitted(self, chat_id: int, game_id: int, day_number: int, actor_id: int) -> None:
        """Барлық белсенді рөлдер таңдау жасаса түнді ертерек аяқтау"""
        submitted = self._submitted_night_actors.setdefault(chat_id, set())
        submitted.add(actor_id)
        expected = self._expected_night_actors.get(chat_id, set())
        if expected and expected.issubset(submitted):
            self._cancel_task(chat_id)
            asyncio.create_task(self.resolve_night_phase(chat_id, game_id, day_number))

    async def resolve_night_phase(self, chat_id: int, game_id: int, day_number: int) -> None:
        """Түнді есептеп, нәтижені жариялау және талқылау/жеңіске өту"""
        async with self._lock(chat_id):
            game = await self.db.get_game(game_id)
            if game is None or game["status"] != "night" or int(game["day_number"]) != day_number:
                return

            players = await self.db.get_players(game_id)
            raw_actions = await self.db.get_night_actions(game_id, day_number)
            actions = [
                NightAction(
                    actor_id=int(a["actor_id"]),
                    action_type=str(a["action_type"]),
                    target_id=int(a["target_id"]) if a["target_id"] is not None else None,
                )
                for a in raw_actions
            ]
            group = await self.db.get_or_create_group(chat_id)
            alive_ids = [int(p["user_id"]) for p in players if p["is_alive"]]
            fake_docs = await self.db.get_users_with_item(alive_ids, "fake_document")
            shields = await self.db.get_users_with_item(alive_ids, "shield")

            result = resolve_night(
                players,
                actions,
                fake_doc_users=fake_docs,
                shield_users=shields,
                include_bonus_winners=bool(group.get("neutral_bonus_win", 1)),
            )

            # Дерекқорды жаңарту
            for uid in result.self_heal_used_by:
                await self.db.increment_self_heal(game_id, uid)
            for bg_id in result.saved_by_bodyguard:
                await self.db.mark_bodyguard_saved(game_id, bg_id)
                await self._safe_send(bg_id, "🛡 Сіз бүгін түнде біреудің өмірін сәтті қорғап қалдыңыз!")
            for doc_id in result.saved_by_doctor:
                await self._safe_send(doc_id, "🩺 Сіздің еміңіз түнгі шабуылды тоқтатты!")
            for uid in result.shields_consumed:
                await self.db.consume_item(uid, "shield", 1)
                await self._safe_send(uid, "🛡 Қалқаныңыз сізді түнгі шабуылдан қорғап қалды!")
            for uid in result.fake_docs_consumed:
                await self.db.consume_item(uid, "fake_document", 1)
                await self._safe_send(uid, "📄 Жалған құжатыңыз Тергеушіні шатастырды!")
            for uid in result.killed_ids:
                await self.db.kill_player(game_id, uid, day_number, result.death_reasons.get(uid, "night"))
            for uid, new_role in result.promotions.items():
                await self.db.set_player_role(game_id, uid, new_role)
                await self._safe_send(uid, f"⚡ Сіз енді <b>{_role_label(new_role)}</b> рөлін иелендіңіз!")

            # Жеке ақпараттарды жіберу
            for uid, text in result.investigations.items():
                await self._safe_send(uid, text)
            for uid, text in result.wizard_hints.items():
                await self._safe_send(uid, text)
            for uid, text in result.wanderer_reports.items():
                await self._safe_send(uid, text)

            # Таң хабарламасы
            player_by_id = {int(p["user_id"]): p for p in players}
            lines = [f"<b>☀️ {day_number}-таң атты!</b>"]
            if result.killed_ids:
                lines.append("")
                for uid in result.killed_ids:
                    p = player_by_id[uid]
                    reason = _DEATH_REASON_KK.get(result.death_reasons.get(uid, ""), "қаза тапты")
                    lines.append(f"💀 <b>{_esc(p['full_name'])}</b> ({_role_label(p['role'])}) — {reason}.")
            else:
                lines.append("\n🕊 Бұл түн тыныш өтті — ешкім қаза тапқан жоқ!")

            await self._safe_send(chat_id, "\n".join(lines))

            if result.winner is not None:
                await self._finish_game_locked(chat_id, game_id, result.winner, result.bonus_winners)
                return

            await self._start_discussion_locked(chat_id, game_id, day_number)

    # -------------------- DISCUSSION & VOTING --------------------

    async def _start_discussion_locked(self, chat_id: int, game_id: int, day_number: int) -> None:
        group = await self.db.get_or_create_group(chat_id)
        disc_time = int(group.get("discussion_time", 60))
        await self.db.update_game_status(game_id, "discussion", day_number=day_number)
        await self._safe_send(
            chat_id,
            f"<b>💬 Талқылау уақыты ({disc_time} сек)</b>\n"
            f"Күдіктілерді талқылаңыздар — содан кейін дауыс беру басталады!",
        )
        self._cancel_task(chat_id)
        self._tasks[chat_id] = asyncio.create_task(
            self._delay_and_start_voting(chat_id, game_id, day_number, disc_time)
        )

    async def _delay_and_start_voting(self, chat_id: int, game_id: int, day_number: int, delay: int) -> None:
        try:
            await asyncio.sleep(delay)
            await self.start_voting_phase(chat_id, game_id, day_number)
        except asyncio.CancelledError:
            return

    async def start_voting_phase(self, chat_id: int, game_id: int, day_number: int) -> None:
        async with self._lock(chat_id):
            game = await self.db.get_game(game_id)
            if game is None or game["status"] != "discussion" or int(game["day_number"]) != day_number:
                return

            group = await self.db.get_or_create_group(chat_id)
            vote_time = int(group.get("voting_time", 45))
            await self.db.update_game_status(game_id, "voting", day_number=day_number)

            alive = await self.db.get_players(game_id, alive_only=True)
            self._expected_voters[chat_id] = {int(p["user_id"]) for p in alive}
            self._submitted_voters[chat_id] = set()

            await self._safe_send(
                chat_id,
                f"<b>🗳 Дауыс беру басталды ({vote_time} сек)</b>\n"
                f"Ойыннан шығарғыңыз келетін ойыншыны таңдаңыз:",
                reply_markup=voting_keyboard(game_id, day_number, alive),
            )
            self._cancel_task(chat_id)
            self._tasks[chat_id] = asyncio.create_task(
                self._delay_and_resolve_votes(chat_id, game_id, day_number, vote_time)
            )

    async def _delay_and_resolve_votes(self, chat_id: int, game_id: int, day_number: int, delay: int) -> None:
        try:
            await asyncio.sleep(delay)
            await self.resolve_voting_phase(chat_id, game_id, day_number)
        except asyncio.CancelledError:
            return

    async def mark_vote_submitted(self, chat_id: int, game_id: int, day_number: int, voter_id: int) -> None:
        """Барлық тірі ойыншы дауыс берсе дауыс беруді ертерек аяқтау"""
        submitted = self._submitted_voters.setdefault(chat_id, set())
        submitted.add(voter_id)
        expected = self._expected_voters.get(chat_id, set())
        if expected and expected.issubset(submitted):
            self._cancel_task(chat_id)
            asyncio.create_task(self.resolve_voting_phase(chat_id, game_id, day_number))

    async def resolve_voting_phase(self, chat_id: int, game_id: int, day_number: int) -> None:
        async with self._lock(chat_id):
            game = await self.db.get_game(game_id)
            if game is None or game["status"] != "voting" or int(game["day_number"]) != day_number:
                return

            players = await self.db.get_players(game_id)
            raw_votes = await self.db.get_votes(game_id, day_number)
            votes_map = {
                int(v["voter_id"]): (int(v["target_id"]) if v["target_id"] is not None else None)
                for v in raw_votes
            }

            group = await self.db.get_or_create_group(chat_id)
            result = resolve_day_votes(
                players,
                votes_map,
                include_bonus_winners=bool(group.get("neutral_bonus_win", 1)),
            )
            player_by_id = {int(p["user_id"]): p for p in players}

            if result.is_tie or result.eliminated_id is None:
                await self._safe_send(
                    chat_id,
                    "<b>⚖️ Дауыс беру нәтижесі:</b> қала тұрғындары келісе алмады — ешкім шықпады.",
                )
            else:
                elim = player_by_id[result.eliminated_id]
                await self.db.kill_player(game_id, result.eliminated_id, day_number, "voted")
                lines = [
                    f"<b>⚖️ Дауыс беру нәтижесі:</b>",
                    f"🚫 <b>{_esc(elim['full_name'])}</b> ({_role_label(elim['role'])}) ойыннан шығарылды.",
                ]
                if result.retaliated_id is not None:
                    rev = player_by_id[result.retaliated_id]
                    await self.db.kill_player(game_id, result.retaliated_id, day_number, "vengeful")
                    lines.append(
                        f"🔥 Кекшіл өзімен бірге <b>{_esc(rev['full_name'])}</b> "
                        f"({_role_label(rev['role'])}) ойыншысын ала кетті!"
                    )
                for uid, new_role in result.promotions.items():
                    await self.db.set_player_role(game_id, uid, new_role)
                    await self._safe_send(uid, f"⚡ Сіз енді <b>{_role_label(new_role)}</b> рөлін иелендіңіз!")
                await self._safe_send(chat_id, "\n".join(lines))

            if result.winner is not None:
                await self._finish_game_locked(chat_id, game_id, result.winner, result.bonus_winners)
                return

            await self._start_night_locked(chat_id, game_id, day_number + 1)

    # -------------------- FINISH --------------------

    async def _finish_game_locked(
        self,
        chat_id: int,
        game_id: int,
        winner: str,
        bonus_winners: list[int],
    ) -> None:
        self._cancel_task(chat_id)
        self._clear_chat_state(chat_id)
        await self.db.update_game_status(game_id, "finished", winner_team=winner)

        players = await self.db.get_players(game_id)
        bonus_set = set(bonus_winners)
        eco = self.config.economy

        lines = [f"<b>{_WINNER_TITLE_KK.get(winner, 'Ойын аяқталды!')}</b>", "", "<b>📋 Ойыншылар рөлдері:</b>"]
        for p in players:
            uid = int(p["user_id"])
            status = "🟢" if p["is_alive"] else "💀"
            if winner == "draw":
                won = False
            elif winner == "killer":
                won = p["role"] == "killer" or uid in bonus_set
            else:
                won = p["team"] == winner or uid in bonus_set

            mark = " 🏆" if won else ""
            lines.append(f"{status} <b>{_esc(p['full_name'])}</b> — {_role_label(p['role'])}{mark}")

            if winner != "draw":
                await self.db.record_game_result(
                    uid,
                    chat_id,
                    won=won,
                    win_coins=eco.win_coins,
                    lose_coins=eco.lose_coins,
                    win_rating=eco.win_rating,
                    lose_rating=eco.lose_rating,
                    streak_required=eco.streak_required,
                    streak_diamonds=eco.streak_diamonds,
                )

        await self._safe_send(chat_id, "\n".join(lines))
