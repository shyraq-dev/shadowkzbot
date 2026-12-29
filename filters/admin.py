"""
ShadowKZ Bot - Permission Helpers
Топ әкімшісі мен бот иесін тексеру
"""

from __future__ import annotations

from aiogram import Bot
from aiogram.enums import ChatMemberStatus


async def is_group_admin_or_owner(
    bot: Bot,
    chat_id: int,
    user_id: int,
    owner_id: int,
) -> bool:
    """Қолданушы топ әкімшісі немесе бот иесі екенін тексеру"""
    if user_id == owner_id:
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except Exception:
        return False
