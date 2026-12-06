"""Kod bilan test yoki materialni ochish va kalitli testlarda javoblarni matn bilan yuborish.

Bu router ENG OXIRIDA ulanadi: boshqa holatga (FSM) bog'liq ishlovchilar va menyu tugmalari undan oldin ishlaydi.
"""
from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import codes
import db
from handlers import materials, quiz
from states import EnterCode

router = Router()

NOT_FOUND = "❌ Bunday kod topilmadi. Kodni tekshirib, qayta yuboring."
TOO_MANY = "⏳ Juda ko'p noto'g'ri urinish. 5 daqiqadan keyin qayta urinib ko'ring."


async def open_code(bot: Bot, uid: int, code: str) -> bool:
    """Kod topilsa, test kartasini yoki materialni yuboradi va True qaytaradi."""
    owner = await db.code_owner(code)
    if owner is None:
        return False
    row = owner["row"]
    if owner["kind"] == "test":
        await quiz.open_shared(bot, uid, row["id"], via_code=True)
    elif materials.is_locked(row):
        await bot.send_message(uid, f"🔒 Bu material {materials.pretty_date(row['available_from'])} kuni ochiladi.")
    else:
        await materials.send_material(bot, uid, row)
    return True


async def open_prompt(m: Message, state: FSMContext) -> None:
    await state.set_state(EnterCode.code)
    await m.answer("🔑 Ustoz bergan kodni yuboring (masalan: <code>SF-7K2M9</code>).\nBekor qilish: /cancel")


@router.message(EnterCode.code, F.text)
async def code_entered(m: Message, state: FSMContext) -> None:
    await state.clear()
    uid = m.from_user.id
    if codes.too_many_fails(uid):
        await m.answer(TOO_MANY)
        return
    code = codes.normalize(m.text)
    if not codes.is_valid(code) or not await open_code(m.bot, uid, code):
        codes.add_fail(uid)
        await m.answer(NOT_FOUND)


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def free_text(m: Message, state: FSMContext) -> None:
    """Menyu tugmasi bosilmasdan yozilgan matn: avval kod, keyin (kalitli test bo'lsa) javoblar."""
    uid, raw = m.from_user.id, m.text.strip()
    code = codes.normalize(raw)
    code_like = len(raw.split()) == 1 and len(raw) <= 30 and codes.is_valid(code)
    # «salom» kabi oddiy so'zlarga javob bermaymiz: kodga o'xshash (SF-..., raqam yoki «-»/«_» bor) bo'lsa gina
    strong = code_like and (code.startswith(codes.PREFIX) or any(ch.isdigit() or ch in "-_" for ch in code))
    limited = codes.too_many_fails(uid)
    if code_like and not limited and await open_code(m.bot, uid, code):
        return
    if await quiz.handle_text_answers(m, raw):
        return
    if not strong:
        return
    if limited:
        await m.answer(TOO_MANY)
        return
    codes.add_fail(uid)
    await m.answer(NOT_FOUND)
