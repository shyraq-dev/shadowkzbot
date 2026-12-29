"""
ShadowKZ Bot - Game Callback Handlers
Тіркеу, түнгі әрекеттер, Сиқыршы режимі және дауыс беру callback-тері
"""

from __future__ import annotations

import html
import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import Config
from database import ROLE_INFO, Database
from handlers.game.coordinator import GameCoordinator
from keyboards import night_action_keyboard

logger = logging.getLogger("shadowkz.callbacks")
game_router = Router(name="game_callbacks")

_ALLOWED_NIGHT_ACTIONS: dict[str, set[str]] = {
    "butterfly": {"block"},
    "wizard": {"block", "hint"},
    "bodyguard": {"protect"},
    "doctor": {"heal"},
    "boss": {"kill"},
    "killer": {"kill"},
    "sniper": {"kill"},
    "detective": {"check"},
    "journalist": {"inspect"},
}


@game_router.callback_query(F.data.startswith("join:"))
async def cb_join(callback: CallbackQuery, db: Database, config: Config) -> None:
    if callback.from_user is None or callback.data is None:
        return
    try:
        game_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if game is None or game["status"] != "registration":
        await callback.answer("Тіркеу аяқталған.", show_alert=True)
        return

    players = await db.get_players(game_id)
    user_ids = {int(p["user_id"]) for p in players}
    if callback.from_user.id in user_ids:
        await callback.answer("Сіз ойынға қосылғансыз.")
        return
    if len(players) >= config.game.max_players:
        await callback.answer("Ойыншылар саны толды!", show_alert=True)
        return

    await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    await db.add_player(game_id, callback.from_user.id)
    count = len(players) + 1
    await callback.answer(f"✅ Сіз қосылдыңыз! ({count}/{config.game.max_players})")


@game_router.callback_query(F.data.startswith("leave:"))
async def cb_leave(callback: CallbackQuery, db: Database) -> None:
    if callback.from_user is None or callback.data is None:
        return
    try:
        game_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if game is None or game["status"] != "registration":
        await callback.answer("Тіркеу аяқталған.", show_alert=True)
        return

    removed = await db.remove_player(game_id, callback.from_user.id)
    if removed:
        await callback.answer("🚪 Тіркеуден шықтыңыз.")
    else:
        await callback.answer("Сіз тіркеуде жоқсыз.")


@game_router.callback_query(F.data.startswith("wizard_mode:"))
async def cb_wizard_mode(
    callback: CallbackQuery,
    db: Database,
    coordinator: GameCoordinator,
) -> None:
    if callback.from_user is None or callback.data is None:
        return
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    try:
        game_id = int(parts[1])
        day_number = int(parts[2])
        mode = parts[3]
    except ValueError:
        await callback.answer("Қате деректер.", show_alert=True)
        return

    if mode not in {"block", "hint"}:
        await callback.answer("Белгісіз режим.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if game is None or game["status"] != "night" or int(game["day_number"]) != day_number:
        await callback.answer("Бұл түн аяқталған.", show_alert=True)
        return

    player = await db.get_player(game_id, callback.from_user.id)
    if player is None or not player["is_alive"] or player["role"] != "wizard":
        await callback.answer("Бұл әрекет сізге қолжетімсіз.", show_alert=True)
        return

    await db.clear_actor_actions(game_id, day_number, callback.from_user.id)

    if mode == "hint":
        alive = await db.get_players(game_id, alive_only=True)
        any_other = next((p for p in alive if int(p["user_id"]) != callback.from_user.id), None)
        target_id = int(any_other["user_id"]) if any_other else callback.from_user.id
        await db.record_action(game_id, day_number, callback.from_user.id, "hint", target_id)
        await callback.answer("🔮 Жорамал таңдалды!")
        if callback.message is not None:
            await callback.message.edit_text("✨ Бүгін түнде <b>жорамал жасау</b> таңдалды. Таң атқанда дерек аласыз.")
        await coordinator.mark_night_action_submitted(int(game["chat_id"]), game_id, day_number, callback.from_user.id)
        return

    alive = await db.get_players(game_id, alive_only=True)
    targets = [p for p in alive if int(p["user_id"]) != callback.from_user.id]
    await callback.answer("🛡 Блоктайтын ойыншыны таңдаңыз.")
    if callback.message is not None:
        await callback.message.edit_text(
            "<b>✨ Сиқыршы — блоктау</b>\nКімнің әрекетін тоқтатасыз?",
            reply_markup=night_action_keyboard(game_id, day_number, "block", targets),
        )


@game_router.callback_query(F.data.startswith("night:"))
async def cb_night_action(
    callback: CallbackQuery,
    db: Database,
    coordinator: GameCoordinator,
) -> None:
    if callback.from_user is None or callback.data is None:
        return
    parts = callback.data.split(":")
    if len(parts) != 5:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    try:
        game_id = int(parts[1])
        day_number = int(parts[2])
        action_type = parts[3]
        target_id = int(parts[4])
    except ValueError:
        await callback.answer("Қате деректер.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if game is None or game["status"] != "night" or int(game["day_number"]) != day_number:
        await callback.answer("Бұл түн аяқталған.", show_alert=True)
        return

    actor_id = callback.from_user.id
    player = await db.get_player(game_id, actor_id)
    if player is None or not player["is_alive"]:
        await callback.answer("Сіз ойыннан шыққансыз.", show_alert=True)
        return

    role_key = str(player["role"])
    if action_type not in _ALLOWED_NIGHT_ACTIONS.get(role_key, set()):
        await callback.answer("Бұл әрекет рөліңізге сәйкес емес.", show_alert=True)
        return

    await db.clear_actor_actions(game_id, day_number, actor_id)

    if target_id == 0:
        await callback.answer("⏭ Бұл түнді өткізіп жібердіңіз.")
        if callback.message is not None:
            await callback.message.edit_text("⏭ Бүгінгі түнгі әрекетті өткізіп жібердіңіз.")
        await coordinator.mark_night_action_submitted(int(game["chat_id"]), game_id, day_number, actor_id)
        return

    target = await db.get_player(game_id, target_id)
    if target is None or not target["is_alive"]:
        await callback.answer("Бұл ойыншы қолжетімсіз.", show_alert=True)
        return

    if role_key == "bodyguard" and target_id == actor_id:
        await callback.answer("Оққағар өзін қорғай алмайды!", show_alert=True)
        return
    if role_key == "doctor" and target_id == actor_id and int(player["self_heals_used"]) >= 1:
        await callback.answer("Өзіңізді тек 1 рет емдей аласыз!", show_alert=True)
        return
    if action_type == "kill" and target_id == actor_id:
        await callback.answer("Өзіңізге шабуыл жасай алмайсыз!", show_alert=True)
        return
    if role_key in {"boss", "journalist"} and target["team"] == "shadow":
        await callback.answer("Өз командаласыңызды таңдай алмайсыз!", show_alert=True)
        return

    await db.record_action(game_id, day_number, actor_id, action_type, target_id)
    role_def = ROLE_INFO.get(role_key)
    await callback.answer("✅ Таңдау қабылданды!")
    if callback.message is not None:
        safe_name = html.escape(str(target["full_name"]))
        label = role_def.label if role_def else role_key
        await callback.message.edit_text(f"{label} — таңдауыңыз сақталды: <b>{safe_name}</b>.")

    await coordinator.mark_night_action_submitted(int(game["chat_id"]), game_id, day_number, actor_id)


@game_router.callback_query(F.data.startswith("vote:"))
async def cb_vote(
    callback: CallbackQuery,
    db: Database,
    coordinator: GameCoordinator,
) -> None:
    if callback.from_user is None or callback.data is None:
        return
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    try:
        game_id = int(parts[1])
        day_number = int(parts[2])
        target_id = int(parts[3])
    except ValueError:
        await callback.answer("Қате деректер.", show_alert=True)
        return

    game = await db.get_game(game_id)
    if game is None or game["status"] != "voting" or int(game["day_number"]) != day_number:
        await callback.answer("Дауыс беру аяқталған.", show_alert=True)
        return

    voter_id = callback.from_user.id
    voter = await db.get_player(game_id, voter_id)
    if voter is None or not voter["is_alive"]:
        await callback.answer("Тек тірі ойыншылар дауыс бере алады.", show_alert=True)
        return

    if target_id == 0:
        await db.record_vote(game_id, day_number, voter_id, None)
        await callback.answer("⏭ Дауыс беруді өткізіп жібердіңіз.")
    else:
        target = await db.get_player(game_id, target_id)
        if target is None or not target["is_alive"]:
            await callback.answer("Бұл ойыншы қолжетімсіз.", show_alert=True)
            return
        await db.record_vote(game_id, day_number, voter_id, target_id)
        await callback.answer(f"🗳 Дауысыңыз берілді: {target['full_name']}")

    await coordinator.mark_vote_submitted(int(game["chat_id"]), game_id, day_number, voter_id)
