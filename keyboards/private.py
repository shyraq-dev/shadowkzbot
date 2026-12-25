"""
ShadowKZ Bot - Private Chat & Shop Keyboards
Дүкен, айырбастау және инвентарь inline батырмалары
"""

from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import Config

ITEM_LABELS_KK: dict[str, str] = {
    "fake_document": "📄 Жалған құжат",
    "shield": "🛡 Қалқан",
    "role_peaceful": "🎭 Бейбіт рөл билеті",
    "role_neutral": "🎭 Бейтарап рөл билеті",
    "role_shadow": "🎭 Көлеңкелі рөл билеті",
}


def shop_menu_keyboard() -> InlineKeyboardMarkup:
    """Дүкеннің басты мәзірі"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🛍 Заттар мен билеттер", callback_data="shop:items")
    builder.button(text="💱 Валюта айырбастау", callback_data="shop:exchange")
    builder.button(text="🎒 Менің инвентарым", callback_data="shop:inventory")
    builder.adjust(1)
    return builder.as_markup()


def shop_items_keyboard(config: Config) -> InlineKeyboardMarkup:
    """Сатып алуға қолжетімді заттар мен рөл билеттері"""
    builder = InlineKeyboardBuilder()
    items = config.economy.shop_prices.get("items", {})
    for item_key, price in items.items():
        label = ITEM_LABELS_KK.get(item_key, item_key)
        coins = int(price.get("coins", 0))
        diamonds = int(price.get("diamonds", 0))
        parts: list[str] = []
        if coins:
            parts.append(f"{coins}🪙")
        if diamonds:
            parts.append(f"{diamonds}💎")
        price_text = " + ".join(parts)
        builder.button(
            text=f"{label} — {price_text}",
            callback_data=f"shop:buy:{item_key}",
        )
    builder.button(text="🔙 Дүкен мәзірі", callback_data="shop:menu")
    builder.adjust(1)
    return builder.as_markup()


def exchange_keyboard(config: Config) -> InlineKeyboardMarkup:
    """Алмаз ↔ Тиын айырбастау батырмалары"""
    builder = InlineKeyboardBuilder()
    rates = config.economy.exchange_rates
    for diamonds, coins in rates.get("diamond_to_coin", {}).items():
        builder.button(
            text=f"{diamonds}💎 → {coins}🪙",
            callback_data=f"shop:ex:d2c:{diamonds}",
        )
    for coins, diamonds in rates.get("coin_to_diamond", {}).items():
        builder.button(
            text=f"{coins}🪙 → {diamonds}💎",
            callback_data=f"shop:ex:c2d:{coins}",
        )
    builder.button(text="🔙 Дүкен мәзірі", callback_data="shop:menu")
    builder.adjust(1)
    return builder.as_markup()


def shop_back_keyboard() -> InlineKeyboardMarkup:
    """Дүкен мәзіріне қайту батырмасы"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 Дүкен мәзірі", callback_data="shop:menu")
    return builder.as_markup()
