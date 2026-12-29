"""
ShadowKZ Bot - Entry Point
Telegram ботын іске қосу нүктесі
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from config import load_config, validate_config
from database import ROLE_INFO, TEAMS, Database
from handlers import GameCoordinator, game_router, group_router, private_router

core_router = Router(name="core")


def _format_roles_text() -> str:
    """Барлық 16 рөлдің қысқаша анықтамасын HTML форматында дайындау"""
    lines: list[str] = ["<b>🎭 ShadowKZ — Рөлдер тізімі (16 рөл)</b>"]
    for team_key, team_name in TEAMS.items():
        lines.append(f"\n<b>{team_name}:</b>")
        for role in ROLE_INFO.values():
            if role.team == team_key:
                lines.append(f"{role.label} — {role.description_kk}")
    return "\n".join(lines)


@core_router.message(CommandStart())
async def cmd_start(message: Message, db: Database) -> None:
    """/start командасы"""
    user = message.from_user
    if user is not None:
        await db.get_or_create_user(
            user_id=user.id,
            full_name=user.full_name,
            username=user.username,
        )
    await message.answer(
        "<b>🎭 ShadowKZ ботына қош келдіңіз!</b>\n\n"
        "Қазақ тіліндегі Mafia ойыны (4–30 ойыншы, 16 рөл).\n"
        "Топта /game командасы арқылы ойын бастай аласыз.\n\n"
        "• /profile — профиль және инвентарь\n"
        "• /shop — дүкен және айырбастау\n"
        "• /roles — барлық рөлдер анықтамасы\n"
        "• /help — командалар тізімі"
    )


@core_router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """/help командасы"""
    await message.answer(
        "<b>ℹ️ Командалар</b>\n\n"
        "<b>Жеке:</b>\n"
        "/start — ботты бастау және тіркелу\n"
        "/profile — профиль, баланс және инвентарь\n"
        "/shop — дүкен, рөл билеттері және айырбастау\n"
        "/roles — 16 рөлдің сипаттамасы\n"
        "/feedback — кері байланыс жіберу\n"
        "/suggest — ұсыныс жіберу\n"
        "/help — осы хабарлама\n\n"
        "<b>Топта:</b>\n"
        "/game — ойынға тіркеуді бастау\n"
        "/extend — тіркеу уақытын созу\n"
        "/begin — ойынды бірден бастау (әкімші)\n"
        "/cancel — тіркеуден шығу\n"
        "/stop — ойынды тоқтату (әкімші)\n"
        "/next — келесі ойын хабарламасы\n"
        "/settings — топ баптаулары (әкімші)\n"
        "/rules — ережелер\n"
        "/stats — топ статистикасы\n"
        "/top — жалпы рейтинг (Топ-15)\n"
        "/suggest — топтан ұсыныс жіберу"
    )


@core_router.message(Command("roles"))
async def cmd_roles(message: Message) -> None:
    """/roles командасы"""
    await message.answer(_format_roles_text())


async def main() -> None:
    """Ботты конфигурациялау және polling режимінде іске қосу"""
    config = load_config()
    validate_config(config)

    logging.basicConfig(
        level=logging.DEBUG if config.debug else logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger = logging.getLogger("shadowkz")

    db = Database(config.db.path)
    await db.init_db()
    logger.info("Дерекқор дайын: %s", config.db.path)

    bot = Bot(
        token=config.tg_bot.token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    coordinator = GameCoordinator(bot, db, config)

    dp = Dispatcher()
    dp["config"] = config
    dp["db"] = db
    dp["coordinator"] = coordinator
    dp.include_router(private_router)
    dp.include_router(group_router)
    dp.include_router(game_router)
    dp.include_router(core_router)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("ShadowKZ боты іске қосылды.")
        await dp.start_polling(bot)
    finally:
        await coordinator.shutdown()
        await bot.session.close()
        await db.close()
        logger.info("Бот пен дерекқор байланысы жабылды.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
