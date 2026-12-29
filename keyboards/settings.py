"""
ShadowKZ Bot - Group Settings Keyboard
Топ баптауларының inline пернетақтасы
"""

from __future__ import annotations

from typing import Any, Mapping

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

TIMER_PRESETS: dict[str, tuple[int, ...]] = {
    "registration_time": (30, 60, 90, 120),
    "night_time": (30, 45, 60, 90),
    "discussion_time": (30, 60, 90, 120),
    "voting_time": (30, 45, 60, 90),
}


def next_timer_preset(key: str, current: int) -> int:
    """Берілген таймер баптауының келесі мәнін қайтару"""
    presets = TIMER_PRESETS[key]
    if current not in presets:
        return presets[0]
    idx = presets.index(current)
    return presets[(idx + 1) % len(presets)]


def settings_keyboard(group: Mapping[str, Any]) -> InlineKeyboardMarkup:
    """Топ баптауларының inline батырмалары"""
    builder = InlineKeyboardBuilder()
    silent_on = bool(group.get("silent_mode", 0))
    bonus_on = bool(group.get("neutral_bonus_win", 1))

    builder.button(
        text=f"⏱ Тіркеу: {group.get('registration_time', 60)}с",
        callback_data="settings:cycle:registration_time",
    )
    builder.button(
        text=f"🌙 Түн: {group.get('night_time', 60)}с",
        callback_data="settings:cycle:night_time",
    )
    builder.button(
        text=f"💬 Талқылау: {group.get('discussion_time', 60)}с",
        callback_data="settings:cycle:discussion_time",
    )
    builder.button(
        text=f"🗳 Дауыс: {group.get('voting_time', 45)}с",
        callback_data="settings:cycle:voting_time",
    )
    builder.button(
        text=f"🔇 Үнсіз режим: {'ҚОСУЛЫ' if silent_on else 'ӨШІРУЛІ'}",
        callback_data="settings:toggle:silent_mode",
    )
    builder.button(
        text=f"⚖️ Бейтарап бонус: {'ҚОСУЛЫ' if bonus_on else 'ӨШІРУЛІ'}",
        callback_data="settings:toggle:neutral_bonus_win",
    )
    builder.button(text="✅ Жабу", callback_data="settings:close")
    builder.adjust(2, 2, 1, 1, 1)
    return builder.as_markup()
