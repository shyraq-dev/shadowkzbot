"""
ShadowKZ Bot - Private Chat Commands & Shop Callbacks
/profile, /shop, /feedback, /suggest командалары мен дүкен callback-тері
"""

from __future__ import annotations

import html
import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.filters.command import CommandObject
from aiogram.types import CallbackQuery, Message

from config import Config
from database import Database
from keyboards import (
    ITEM_LABELS_KK,
    exchange_keyboard,
    shop_back_keyboard,
    shop_items_keyboard,
    shop_menu_keyboard,
)

logger = logging.getLogger("shadowkz.private")
private_router = Router(name="private_commands")
private_router.message.filter(F.chat.type == ChatType.PRIVATE)


def _format_inventory_lines(inventory: dict[str, int]) -> list[str]:
    if not inventory:
        return ["• Инвентарь бос"]
    return [f"• {ITEM_LABELS_KK.get(k, k)}: <b>{qty}</b> дана" for k, qty in sorted(inventory.items())]


def _shop_menu_text(user: dict) -> str:
    return (
        "<b>🛒 ShadowKZ Дүкені</b>\n\n"
        f"Балансыңыз: <b>{user['coins']}🪙</b> | <b>{user['diamonds']}💎</b>\n\n"
        "Қажетті бөлімді таңдаңыз:"
    )


async def _notify_owner(bot: Bot, owner_id: int, text: str) -> None:
    try:
        await bot.send_message(owner_id, text)
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        logger.warning("Иесіне хабарлама жіберу сәтсіз: %s", exc)


@private_router.message(Command("profile"))
async def cmd_profile(message: Message, db: Database) -> None:
    """/profile — жеке профиль, баланс, статистика және инвентарь"""
    if message.from_user is None:
        return
    user = await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    inventory = await db.get_inventory(message.from_user.id)
    played = int(user["games_played"])
    won = int(user["games_won"])
    win_rate = round((won / played) * 100, 1) if played > 0 else 0.0

    lines = [
        f"<b>👤 Профиль: {html.escape(str(user['full_name']))}</b>",
        "",
        f"🪙 Тиын: <b>{user['coins']}</b>",
        f"💎 Алмаз: <b>{user['diamonds']}</b>",
        f"⭐ Рейтинг: <b>{user['rating']}</b>",
        "",
        f"🎮 Ойындар: <b>{played}</b> (жеңіс: <b>{won}</b>, {win_rate}%)",
        f"🔥 Жеңіс сериясы: <b>{user['win_streak']}</b> (рекорд: <b>{user['best_streak']}</b>)",
        "",
        "<b>🎒 Инвентарь:</b>",
        *_format_inventory_lines(inventory),
    ]
    await message.answer("\n".join(lines))


@private_router.message(Command("shop"))
async def cmd_shop(message: Message, db: Database) -> None:
    """/shop — интерактивті дүкен мәзірін ашу"""
    if message.from_user is None:
        return
    user = await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    await message.answer(_shop_menu_text(user), reply_markup=shop_menu_keyboard())


@private_router.callback_query(F.data == "shop:menu")
async def cb_shop_menu(callback: CallbackQuery, db: Database) -> None:
    if callback.from_user is None or callback.message is None:
        return
    user = await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    await callback.answer()
    await callback.message.edit_text(_shop_menu_text(user), reply_markup=shop_menu_keyboard())


@private_router.callback_query(F.data == "shop:items")
async def cb_shop_items(callback: CallbackQuery, db: Database, config: Config) -> None:
    if callback.from_user is None or callback.message is None:
        return
    user = await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    await callback.answer()
    await callback.message.edit_text(
        "<b>🛍 Заттар мен рөл билеттері</b>\n\n"
        f"Баланс: <b>{user['coins']}🪙</b> | <b>{user['diamonds']}💎</b>\n"
        "• 📄 <i>Жалған құжат</i> — Тергеушіге бейбіт болып көрінесіз (1 тексеру).\n"
        "• 🛡 <i>Қалқан</i> — түнгі шабуылдан 1 рет қорғайды.\n"
        "• 🎭 <i>Рөл билеттері</i> — келесі ойында сол командада бос орын болса қолданылады.",
        reply_markup=shop_items_keyboard(config),
    )


@private_router.callback_query(F.data == "shop:exchange")
async def cb_shop_exchange(callback: CallbackQuery, db: Database, config: Config) -> None:
    if callback.from_user is None or callback.message is None:
        return
    user = await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    await callback.answer()
    await callback.message.edit_text(
        "<b>💱 Валюта айырбастау (1💎 = 100🪙)</b>\n\n"
        f"Баланс: <b>{user['coins']}🪙</b> | <b>{user['diamonds']}💎</b>\n"
        "Айырбастау мөлшерін таңдаңыз:",
        reply_markup=exchange_keyboard(config),
    )


@private_router.callback_query(F.data == "shop:inventory")
async def cb_shop_inventory(callback: CallbackQuery, db: Database) -> None:
    if callback.from_user is None or callback.message is None:
        return
    inventory = await db.get_inventory(callback.from_user.id)
    await callback.answer()
    await callback.message.edit_text(
        "<b>🎒 Менің инвентарым</b>\n\n" + "\n".join(_format_inventory_lines(inventory)),
        reply_markup=shop_back_keyboard(),
    )


@private_router.callback_query(F.data.startswith("shop:buy:"))
async def cb_shop_buy(callback: CallbackQuery, db: Database, config: Config) -> None:
    if callback.from_user is None or callback.data is None:
        return
    item_key = callback.data.split("shop:buy:", 1)[1]
    items = config.economy.shop_prices.get("items", {})
    price = items.get(item_key)
    if price is None:
        await callback.answer("Белгісіз зат.", show_alert=True)
        return

    await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    try:
        balances = await db.buy_item(
            callback.from_user.id,
            item_key,
            cost_coins=int(price.get("coins", 0)),
            cost_diamonds=int(price.get("diamonds", 0)),
        )
    except ValueError as exc:
        msg = "Қаражат жеткіліксіз!" if "жеткіліксіз" in str(exc) else str(exc)
        await callback.answer(msg, show_alert=True)
        return

    label = ITEM_LABELS_KK.get(item_key, item_key)
    await callback.answer(f"✅ Сатып алынды: {label}", show_alert=True)
    if callback.message is not None:
        await callback.message.edit_text(
            f"✅ <b>{label}</b> инвентарыңызға қосылды!\n\n"
            f"Жаңа баланс: <b>{balances['coins']}🪙</b> | <b>{balances['diamonds']}💎</b>",
            reply_markup=shop_items_keyboard(config),
        )


@private_router.callback_query(F.data.startswith("shop:ex:"))
async def cb_shop_ex(callback: CallbackQuery, db: Database, config: Config) -> None:
    if callback.from_user is None or callback.data is None:
        return
    parts = callback.data.split(":")
    if len(parts) != 4:
        await callback.answer("Қате сұраныс.", show_alert=True)
        return

    direction = parts[2]
    try:
        amount_in = int(parts[3])
    except ValueError:
        await callback.answer("Қате мөлшер.", show_alert=True)
        return

    rates = config.economy.exchange_rates
    if direction == "d2c":
        amount_out = rates.get("diamond_to_coin", {}).get(amount_in)
        from_cur, to_cur = "diamonds", "coins"
    elif direction == "c2d":
        amount_out = rates.get("coin_to_diamond", {}).get(amount_in)
        from_cur, to_cur = "coins", "diamonds"
    else:
        await callback.answer("Белгісіз бағыт.", show_alert=True)
        return

    if amount_out is None:
        await callback.answer("Бұл айырбастау тарифі табылмады.", show_alert=True)
        return

    await db.get_or_create_user(
        user_id=callback.from_user.id,
        full_name=callback.from_user.full_name,
        username=callback.from_user.username,
    )
    try:
        balances = await db.exchange_currency(
            callback.from_user.id,
            from_cur,
            amount_in,
            to_cur,
            int(amount_out),
        )
    except ValueError:
        await callback.answer("Айырбастауға қаражат жеткіліксіз!", show_alert=True)
        return

    await callback.answer("✅ Айырбастау сәтті өтті!", show_alert=True)
    if callback.message is not None:
        await callback.message.edit_text(
            f"✅ Айырбастау орындалды!\n\n"
            f"Жаңа баланс: <b>{balances['coins']}🪙</b> | <b>{balances['diamonds']}💎</b>",
            reply_markup=exchange_keyboard(config),
        )


@private_router.message(Command("feedback"))
async def cmd_feedback(
    message: Message,
    command: CommandObject,
    db: Database,
    bot: Bot,
    config: Config,
) -> None:
    """/feedback <мәтін> — бот бойынша кері байланыс жіберу"""
    if message.from_user is None:
        return
    content = (command.args or "").strip()
    if len(content) < 3:
        await message.answer("✍️ Қолдану: <code>/feedback хабарлама мәтіні</code>")
        return

    await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    fb_id = await db.add_feedback(message.from_user.id, content[:2000])
    await message.answer(f"✅ Рахмет! Кері байланысыңыз қабылданды (#{fb_id}).")
    await _notify_owner(
        bot,
        config.tg_bot.owner_id,
        f"📩 <b>Жаңа кері байланыс #{fb_id}</b>\n"
        f"От: {html.escape(message.from_user.full_name)} (<code>{message.from_user.id}</code>)\n\n"
        f"{html.escape(content[:2000])}",
    )


@private_router.message(Command("suggest"))
async def cmd_suggest(
    message: Message,
    command: CommandObject,
    db: Database,
    bot: Bot,
    config: Config,
) -> None:
    """/suggest <мәтін> — ойынға ұсыныс жіберу"""
    if message.from_user is None:
        return
    content = (command.args or "").strip()
    if len(content) < 3:
        await message.answer("💡 Қолдану: <code>/suggest ұсыныс мәтіні</code>")
        return

    await db.get_or_create_user(
        user_id=message.from_user.id,
        full_name=message.from_user.full_name,
        username=message.from_user.username,
    )
    sg_id = await db.add_suggestion(message.from_user.id, content[:2000], chat_id=None)
    await message.answer(f"✅ Рахмет! Ұсынысыңыз сақталды (#{sg_id}).")
    await _notify_owner(
        bot,
        config.tg_bot.owner_id,
        f"💡 <b>Жаңа ұсыныс #{sg_id}</b>\n"
        f"От: {html.escape(message.from_user.full_name)} (<code>{message.from_user.id}</code>)\n\n"
        f"{html.escape(content[:2000])}",
    )
