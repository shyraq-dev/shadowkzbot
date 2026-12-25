"""
ShadowKZ Bot - Group Commands
Топтағы ойынды басқару, ережелер және статистика командалары
"""

from __future__ import annotations

import html

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.filters import Command
from aiogram.types import Message

from config import Config
from database import Database
from handlers.game.coordinator import GameCoordinator

group_router = Router(name="group_commands")
group_router.message.filter(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))


async def _is_admin_or_owner(bot: Bot, chat_id: int, user_id: int, owner_id: int) -> bool:
    if user_id == owner_id:
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except Exception:
        return False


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
    if not await _is_admin_or_owner(bot, message.chat.id, message.from_user.id, config.tg_bot.owner_id):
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
    if not await _is_admin_or_owner(bot, message.chat.id, message.from_user.id, config.tg_bot.owner_id):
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
