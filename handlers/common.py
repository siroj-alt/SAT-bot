"""/start, /menu, /cancel, obunani tekshirish tugmasi."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import auth
import codes
import db
import subscription
import texts
from handlers import enter_code, quiz
from utils import esc, main_menu, safe_delete

router = Router()


async def _welcome(bot, uid: int, name: str) -> None:
    welcome = await db.get_setting("welcome", "") or texts.DEFAULT_WELCOME
    await bot.send_message(uid, f"Assalomu alaykum, {esc(name)}! 👋\n\n{esc(welcome)}",
                           reply_markup=main_menu(auth.is_admin(uid)))


async def _deeplink(bot, uid: int, payload: str | None) -> None:
    """/start havolasidagi ma'lumot: `test_<id>` (ulashilgan test) yoki `c_<KOD>` (kod havolasi)."""
    if not payload:
        return
    if payload.startswith("test_") and payload[5:].isdigit():
        await quiz.open_shared(bot, uid, int(payload[5:]))
    elif payload.startswith("c_"):
        code = codes.normalize(payload[2:])
        if not codes.too_many_fails(uid) and codes.is_valid(code) and await enter_code.open_code(bot, uid, code):
            return
        codes.add_fail(uid)
        await bot.send_message(uid, "😕 Bu havola eskirgan yoki kod o'zgartirilgan.")


@router.message(CommandStart())
async def cmd_start(m: Message, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    await _welcome(m.bot, m.from_user.id, m.from_user.first_name or "")
    await _deeplink(m.bot, m.from_user.id, command.args)


@router.message(Command("menu"))
async def cmd_menu(m: Message, state: FSMContext) -> None:
    await state.clear()
    await m.answer("Asosiy menyu 👇", reply_markup=main_menu(auth.is_admin(m.from_user.id)))


@router.message(Command("cancel"))
async def cmd_cancel(m: Message, state: FSMContext) -> None:
    await state.clear()
    await m.answer("Bekor qilindi.", reply_markup=main_menu(auth.is_admin(m.from_user.id)))


@router.callback_query(F.data.startswith("check_sub"))
async def check_sub(c: CallbackQuery) -> None:
    payload = c.data.partition(":")[2] or None
    missing = await subscription.missing_channels(c.bot, c.from_user.id, use_cache=False)
    if missing:
        await c.answer("❗️ Hali hamma kanalga obuna bo'lmagansiz", show_alert=True)
        text, kb = subscription.join_prompt(missing, payload)
        try:
            await c.message.edit_text(text, reply_markup=kb)
        except Exception:  # noqa: BLE001 - matn o'zgarmagan bo'lsa Telegram xato beradi
            pass
        return
    await c.answer("✅ Rahmat!")
    await safe_delete(c.message)
    await _welcome(c.bot, c.from_user.id, c.from_user.first_name or "")
    await _deeplink(c.bot, c.from_user.id, payload)


@router.callback_query(F.data == "noop")
async def noop(c: CallbackQuery) -> None:
    await c.answer()
