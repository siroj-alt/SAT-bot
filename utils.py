"""Umumiy yordamchi funksiyalar."""
import asyncio
import logging
from datetime import datetime
from html import escape as esc  # noqa: F401  (boshqa modullar shu yerdan import qiladi)

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

import config
import db
import texts

log = logging.getLogger(__name__)


def main_menu(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [texts.BTN_TESTS, texts.BTN_MATERIALS],
        [texts.BTN_CODE, texts.BTN_DAILY],
        [texts.BTN_MISTAKES, texts.BTN_RESULTS],
        [texts.BTN_RATING, texts.BTN_SCHEDULE],
        [texts.BTN_EXAM, texts.BTN_ASK],
        [texts.BTN_INFO, texts.BTN_ADMIN] if is_admin else [texts.BTN_INFO],
    ]
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in row] for row in rows], resize_keyboard=True
    )


def paginate(items: list, page: int, per: int = 8) -> tuple[list, int, int]:
    pages = max(1, (len(items) + per - 1) // per)
    page = max(0, min(page, pages - 1))
    return items[page * per:(page + 1) * per], page, pages


def pager(prefix: str, page: int, pages: int) -> list[InlineKeyboardButton]:
    """Sahifalash qatori. Tugma ma'lumoti: `{prefix}:{sahifa}`."""
    if pages <= 1:
        return []
    row = []
    if page > 0:
        row.append(InlineKeyboardButton(text="⬅️", callback_data=f"{prefix}:{page - 1}"))
    row.append(InlineKeyboardButton(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        row.append(InlineKeyboardButton(text="➡️", callback_data=f"{prefix}:{page + 1}"))
    return row


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def kb_of(*rows: list[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


async def show(c: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None, **kw) -> None:
    """Xabarni tahrirlaydi; imkoni bo'lmasa (masalan rasmli xabar) yangisini yuboradi."""
    try:
        await c.message.edit_text(text, reply_markup=kb, **kw)
    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            return
        await safe_delete(c.message)
        await c.bot.send_message(c.from_user.id, text, reply_markup=kb, **kw)


async def safe_delete(msg) -> None:
    try:
        await msg.delete()
    except Exception:  # noqa: BLE001 - xabar allaqachon o'chgan bo'lishi mumkin
        pass


async def send_with_photo(bot: Bot, chat_id: int, text: str, photo: str | None, kb=None) -> None:
    """Rasmli savol: matn qisqa bo'lsa sarlavha sifatida, uzun bo'lsa alohida xabar bilan."""
    if photo:
        if len(text) <= 1000:
            await bot.send_photo(chat_id, photo, caption=text, reply_markup=kb)
            return
        await bot.send_photo(chat_id, photo)
    await bot.send_message(chat_id, text, reply_markup=kb)


def fmt_clock(ts: float) -> str:
    return datetime.fromtimestamp(ts, config.TZ).strftime("%H:%M")


def fmt_dt(ts: float) -> str:
    return datetime.fromtimestamp(ts, config.TZ).strftime("%d.%m %H:%M")


def fmt_dur(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def user_link(uid: int, name: str | None) -> str:
    return f'<a href="tg://user?id={uid}">{esc(name or str(uid))}</a>'


async def mass_send(bot: Bot, ids: list[int], send, progress=None) -> tuple[int, int]:
    """`send(uid)` ni hammaga yuboradi. Telegram chegarasiga rioya qiladi, bloklaganlarni belgilaydi."""
    ok = fail = 0
    for i, uid in enumerate(ids, 1):
        for _ in range(2):
            try:
                await send(uid)
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:
                await db.set_user(uid, is_blocked=1)
                fail += 1
                break
            except Exception as e:  # noqa: BLE001
                log.warning("Yuborilmadi %s: %s", uid, e)
                fail += 1
                break
        else:
            fail += 1
        await asyncio.sleep(0.05)
        if progress and i % 100 == 0:
            await progress(i, len(ids))
    return ok, fail
