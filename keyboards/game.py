"""
ShadowKZ Bot - Game Inline Keyboards
Тіркеу, түнгі әрекеттер, Сиқыршы таңдауы және дауыс беру батырмалары
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def registration_keyboard(game_id: int) -> InlineKeyboardMarkup:
    """Ойынға тіркелу / шығу батырмалары"""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Қосылу", callback_data=f"join:{game_id}")
    builder.button(text="🚪 Шығу", callback_data=f"leave:{game_id}")
    builder.adjust(2)
    return builder.as_markup()


def wizard_choice_keyboard(game_id: int, day_number: int) -> InlineKeyboardMarkup:
    """Сиқыршының түнгі режим таңдауы"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🛡 Блоктау", callback_data=f"wizard_mode:{game_id}:{day_number}:block")
    builder.button(text="🔮 Жорамал жасау", callback_data=f"wizard_mode:{game_id}:{day_number}:hint")
    builder.adjust(1)
    return builder.as_markup()


def night_action_keyboard(
    game_id: int,
    day_number: int,
    action_type: str,
    targets: Iterable[Mapping[str, Any]],
    *,
    include_skip: bool = True,
) -> InlineKeyboardMarkup:
    """Түнгі әрекет нысанасын таңдау батырмалары"""
    builder = InlineKeyboardBuilder()
    for target in targets:
        uid = int(target["user_id"])
        name = str(target.get("full_name", uid))
        builder.button(
            text=name,
            callback_data=f"night:{game_id}:{day_number}:{action_type}:{uid}",
        )
    if include_skip:
        builder.button(
            text="⏭ Өткізіп жіберу",
            callback_data=f"night:{game_id}:{day_number}:{action_type}:0",
        )
    builder.adjust(2)
    return builder.as_markup()


def voting_keyboard(
    game_id: int,
    day_number: int,
    alive_players: Iterable[Mapping[str, Any]],
) -> InlineKeyboardMarkup:
    """Күндізгі дауыс беру батырмалары"""
    builder = InlineKeyboardBuilder()
    for player in alive_players:
        uid = int(player["user_id"])
        name = str(player.get("full_name", uid))
        builder.button(
            text=f"🗳 {name}",
            callback_data=f"vote:{game_id}:{day_number}:{uid}",
        )
    builder.button(
        text="⏭ Өткізіп жіберу",
        callback_data=f"vote:{game_id}:{day_number}:0",
    )
    builder.adjust(2)
    return builder.as_markup()
