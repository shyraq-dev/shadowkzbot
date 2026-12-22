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
        "• /roles — барлық рөлдер анықтамасы\n"
        "• /help — көмек\n\n"
        "<i>Ескерту: негізгі ойын фазалары әзірлеу үстінде.</i>"
    )


@core_router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """/help командасы"""
    await message.answer(
        "<b>ℹ️ Көмек</b>\n\n"
        "/start — ботты бастау және тіркелу\n"
        "/roles — 16 рөлдің сипаттамасы\n"
        "/help — осы хабарлама"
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
    dp = Dispatcher()
    dp["config"] = config
    dp["db"] = db
    dp.include_router(core_router)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("ShadowKZ боты іске қосылды.")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        await db.close()
        logger.info("Бот пен дерекқор байланысы жабылды.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
