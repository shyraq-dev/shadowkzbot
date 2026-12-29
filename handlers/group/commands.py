"""
ShadowKZ Bot - Group Commands
Топтағы ойынды басқару, ережелер және статистика командалары
"""

from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from config import Config
from database import Database
from filters import is_group_admin_or_owner
from handlers.game.coordinator import GameCoordinator
from keyboards import TIMER_PRESETS, next_timer_preset, settings_keyboard

group_router = Router(name="group_commands")
group_router.message.filter(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))


def _format_settings_text(group: dict) -> str:
    silent = "ҚОСУЛЫ (өлілер мен түн кезіндегі хабарламалар өшіріледі)" if group.get("silent_mode") else "ӨШІРУЛІ"
    bonus = "ҚОСУЛЫ (🛡, 🗣, ✨ жеке жеңісі есептеледі)" if group.get("neutral_bonus_win", 1) else "ӨШІРУЛІ"
    return (
        "<b>⚙️ Топ баптаулары</b>\n\n"
        f"⏱ Тіркеу: <b>{group.get('registration_time', 60)} сек</b>\n"
        f"🌙 Түн: <b>{group.get('night_time', 60)} сек</b>\n"
        f"💬 Талқылау: <b>{group.get('discussion_time', 60)} сек</b>\n"
        f"🗳 Дауыс беру: <b>{group.get('voting_time', 45)} сек</b>\n"
        f"🔇 Үнсіз режим: <b>{silent}</b>\n"
        f"⚖️ Бейтарап бонус: <b>{bonus}</b>"
    )


@group_router.message(Command("game"))
async def cmd_game(
    message: Message,
    coordinator: GameCoordinator,
) -> None:
    """/game — жаңа ойынға тіркеуді бастау"""
    game_id = await coordinator.start_registration(message.chat.id, message.chat.title or "")
    if game_id is None:
        await message.reply("⚠️ Бұл топта қазір ойын жүріп жатыр!")


@group_router.message(Command("extend"))
async def cmd_extend(
    message: Message,
    coordinator: GameCoordinator,
) -> None:
    """/extend — тіркеу уақытын созу"""
    remaining = await coordinator.extend_registration(message.chat.id)
    if remaining is None:
        await message.reply("ℹ️ Қазір белсенді тіркеу жоқ.")
        return
    await message.reply(f"⏱ Тіркеу уақыты ұзартылды! Қалған уақыт: <b>{remaining} сек</b>.")


@group_router.message(Command(commands=["begin", "startgame"]))
async def cmd_begin(
    message: Message,
    bot: Bot,
    config: Config,
    coordinator: GameCoordinator,
) -> None:
    """/begin немесе /startgame — тіркелгендермен ойынды бірден бастау"""
    if message.from_user is None:
        return
    if not await is_group_admin_or_owner(bot, message.chat.id, message.from_user.id, config.tg_bot.owner_id):
        await message.reply("⚠️ Ойынды мерзімінен бұрын тек топ әкімшісі бастай алады.")
        return
    ok, text = await coordinator.begin_game(message.chat.id)
    if not ok:
        await message.reply(f"ℹ️ {text}")


@group_router.message(Command("cancel"))
async def cmd_cancel(
    message: Message,
    db: Database,
) -> None:
    """/cancel — тіркеуден шығу"""
    if message.from_user is None:
        return
    game = await db.get_active_game(message.chat.id)
    if game is None or game["status"] != "registration":
        await message.reply("ℹ️ Қазір тіркеу фазасы жоқ.")
        return
    removed = await db.remove_player(int(game["game_id"]), message.from_user.id)
    if removed:
        await message.reply("🚪 Тіркеуден шықтыңыз.")
    else:
        await message.reply("ℹ️ Сіз тіркеуде жоқсыз.")


@group_router.message(Command("stop"))
async def cmd_stop(
    message: Message,
    bot: Bot,
    config: Config,
    coordinator: GameCoordinator,
) -> None:
    """/stop — белсенді ойынды тоқтату (әкімші/иесі)"""
    if message.from_user is None:
        return
    if not await is_group_admin_or_owner(bot, message.chat.id, message.from_user.id, config.tg_bot.owner_id):
        await message.reply("⚠️ Ойынды тек топ әкімшісі тоқтата алады.")
        return
    stopped = await coordinator.cancel_game(message.chat.id)
    if not stopped:
        await message.reply("ℹ️ Қазір белсенді ойын жоқ.")


@group_router.message(Command("next"))
async def cmd_next(
    message: Message,
    db: Database,
) -> None:
    """/next — келесі ойын хабарламасына жазылу / бас тарту"""
    if message.from_user is None:
        return
    await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    subscribed = await db.toggle_next_game_notification(message.chat.id, message.from_user.id)
    if subscribed:
        await message.reply("🔔 Келесі ойын басталғанда сізге жеке хабарлама жіберемін!")
    else:
        await message.reply("🔕 Келесі ойын хабарламасынан бас тарттыңыз.")


@group_router.message(Command("rules"))
async def cmd_rules(message: Message) -> None:
    """/rules — ойын ережелерінің қысқаша нұсқасы"""
    await message.reply(
        "<b>📜 ShadowKZ — Негізгі ережелер</b>\n\n"
        "• Ойыншылар саны: <b>4–30</b>\n"
        "• Көлеңкелі топ: <b>n // 3</b> (әр 3 ойыншыға +1)\n"
        "• Бейтараптар: 17-ден бастап қосылады (🛡, 🗣, 🩸, ✨)\n\n"
        "<b>🌙 Түн реттілігі:</b>\n"
        "1. Блоктау (🦋, ✨)\n"
        "2. Қорғау / Емдеу (🛡, 🩺)\n"
        "3. Шабуылдар (🕴, 🩸, 🎯) + 🍀 50%\n"
        "4. Тексеру / Ақпарат (🕵, 📰, ✨, 🚶)\n"
        "5. Кек алу (🔥) және Мерген қателігі\n"
        "6. Мұрагерлік (🕴←🗡, 🕵←👮)\n\n"
        "<b>🏆 Жеңіс шарттары:</b>\n"
        "• Бейбіттер: көлеңкелі топ пен Қаныпезер жойылса\n"
        "• Көлеңкелі топ: саны қалғандармен теңессе/басым түссе\n"
        "• Қаныпезер: соңында 1v1 немесе жалғыз қалса\n"
        "• Қосалқы: 🛡 сәтті қорғаса; 🗣, ✨ тірі қалса"
    )


@group_router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database) -> None:
    """/stats — топ статистикасы"""
    rows = await db.get_group_stats(message.chat.id, limit=50)
    if not rows:
        await message.reply("📊 Бұл топта әзірге ойын статистикасы жоқ.")
        return
    lines = ["<b>📊 Топ статистикасы (Топ-50)</b>", ""]
    for idx, row in enumerate(rows, start=1):
        name = html.escape(str(row["full_name"]))
        lines.append(
            f"{idx}. <b>{name}</b> — {row['rating']}⭐ "
            f"(ойын: {row['games_played']}, жеңіс: {row['games_won']})"
        )
    await message.reply("\n".join(lines))


@group_router.message(Command("top"))
async def cmd_top(message: Message, db: Database) -> None:
    """/top — жалпы рейтинг (Топ 15)"""
    rows = await db.get_top_users(limit=15)
    if not rows:
        await message.reply("🏆 Рейтинг әзірге бос.")
        return
    lines = ["<b>🏆 Жалпы рейтинг (Топ-15)</b>", ""]
    for idx, row in enumerate(rows, start=1):
        name = html.escape(str(row["full_name"]))
        lines.append(
            f"{idx}. <b>{name}</b> — {row['rating']}⭐ "
            f"({row['games_won']}/{row['games_played']})"
        )
    await message.reply("\n".join(lines))


@group_router.message(Command("suggest"))
async def cmd_group_suggest(message: Message, db: Database) -> None:
    """/suggest <мәтін> — топ атынан ұсыныс қалдыру"""
    if message.from_user is None or message.text is None:
        return
    parts = message.text.split(maxsplit=1)
    content = parts[1].strip() if len(parts) > 1 else ""
    if len(content) < 3:
        await message.reply("💡 Қолдану: <code>/suggest ұсыныс мәтіні</code>")
        return
    await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    sg_id = await db.add_suggestion(message.from_user.id, content[:2000], chat_id=message.chat.id)
    await message.reply(f"✅ Ұсынысыңыз сақталды (#{sg_id}).")


@group_router.message(Command("settings"))
async def cmd_settings(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
) -> None:
    """/settings — топ баптауларын ашу (тек әкімші/иесі)"""
    if message.from_user is None:
        return
    if not await is_group_admin_or_owner(bot, message.chat.id, message.from_user.id, config.tg_bot.owner_id):
        await message.reply("⚠️ Баптауларды тек топ әкімшісі өзгерте алады.")
        return
    group = await db.get_or_create_group(message.chat.id, message.chat.title or "")
    await message.reply(_format_settings_text(group), reply_markup=settings_keyboard(group))


@group_router.callback_query(F.data.startswith("settings:"))
async def cb_settings(
    callback: CallbackQuery,
    bot: Bot,
    config: Config,
    db: Database,
) -> None:
    if callback.from_user is None or callback.message is None or callback.data is None:
        return
    chat_id = callback.message.chat.id
    if callback.message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        await callback.answer("Бұл баптау тек топта жұмыс істейді.", show_alert=True)
        return
    if not await is_group_admin_or_owner(bot, chat_id, callback.from_user.id, config.tg_bot.owner_id):
        await callback.answer("Тек топ әкімшісі өзгерте алады!", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action == "close":
        await callback.answer("Жабылды.")
        try:
            await callback.message.delete()
        except (TelegramBadRequest, TelegramForbiddenError):
            await callback.message.edit_reply_markup(reply_markup=None)
        return

    group = await db.get_or_create_group(chat_id)
    if action == "cycle" and len(parts) == 3 and parts[2] in TIMER_PRESETS:
        key = parts[2]
        new_val = next_timer_preset(key, int(group.get(key, TIMER_PRESETS[key][0])))
        group = await db.update_group_settings(chat_id, **{key: new_val})
        await callback.answer(f"Жаңартылды: {new_val} сек")
    elif action == "toggle" and len(parts) == 3 and parts[2] in {"silent_mode", "neutral_bonus_win"}:
        key = parts[2]
        new_val = 0 if bool(group.get(key, 0)) else 1
        group = await db.update_group_settings(chat_id, **{key: new_val})
        await callback.answer("Қосылды" if new_val else "Өшірілді")
    else:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    await callback.message.edit_text(_format_settings_text(group), reply_markup=settings_keyboard(group))


@group_router.message(F.text.is_(None) | ~F.text.startswith("/"))
async def enforce_silent_mode(message: Message, db: Database) -> None:
    """Үнсіз режим қосулы болса, түн кезінде немесе өлген ойыншы хабарламаларын өшіру"""
    if message.from_user is None:
        return

    game = await db.get_active_game(message.chat.id)
    if game is None or game["status"] not in {"night", "discussion", "voting"}:
        return

    group = await db.get_or_create_group(message.chat.id)
    if not bool(group.get("silent_mode", 0)):
        return

    should_delete = game["status"] == "night"
    if not should_delete:
        player = await db.get_player(int(game["game_id"]), message.from_user.id)
        if player is not None and not player["is_alive"]:
            should_delete = True

    if should_delete:
        try:
            await message.delete()
        except (TelegramBadRequest, TelegramForbiddenError):
            pass
