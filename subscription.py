"""Majburiy obuna: foydalanuvchi admin belgilagan kanallarga a'zo ekanini tekshirish."""
import asyncio
import logging
import time

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
import db
from utils import esc

log = logging.getLogger(__name__)

# user_id -> oxirgi muvaffaqiyatli tekshiruv vaqti (faqat "hamma kanalga obuna" natijasi keshlanadi)
_ok_cache: dict[int, float] = {}


def clear_cache() -> None:
    _ok_cache.clear()


async def check_member(bot: Bot, chat_id: int, user_id: int) -> bool | None:
    """True — a'zo, False — a'zo emas, None — tekshirib bo'lmadi (bot kanalda admin emas va hokazo)."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except Exception as e:  # noqa: BLE001
        log.warning("Obuna tekshirib bo'lmadi (chat %s): %s", chat_id, e)
        return None
    if member.status in ("creator", "administrator", "member"):
        return True
    if member.status == "restricted":
        return bool(getattr(member, "is_member", False))
    return False


async def missing_channels(bot: Bot, user_id: int, use_cache: bool = True) -> list[dict]:
    """Foydalanuvchi hali a'zo bo'lmagan yoqilgan kanallar ro'yxati."""
    channels = await db.list_channels(enabled_only=True)
    if not channels:
        return []
    if use_cache and time.time() - _ok_cache.get(user_id, 0) < config.SUB_CACHE_SECONDS:
        return []
    results = await asyncio.gather(*(check_member(bot, c["chat_id"], user_id) for c in channels))
    missing = [c for c, ok in zip(channels, results) if ok is False]
    if not missing:
        _ok_cache[user_id] = time.time()
    return missing


def join_prompt(missing: list[dict], payload: str | None = None) -> tuple[str, InlineKeyboardMarkup]:
    """payload — /start havolasidagi ma'lumot (test yoki kod): obunadan keyin o'sha ochiladi."""
    rows = []
    for c in missing:
        link = c["invite_link"] or (f"https://t.me/{c['username']}" if c["username"] else None)
        if link:
            rows.append([InlineKeyboardButton(text=f"➕ {c['title']}", url=link)])
    check = "check_sub" + (f":{payload}" if payload else "")
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data=check)])
    names = "\n".join(f"• {esc(c['title'])}" for c in missing)
    text = (
        "🔒 Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:\n\n"
        f"{names}\n\nObuna bo'lgach, <b>«✅ Tekshirish»</b> tugmasini bosing."
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows)
