"""Admin: test va materiallarga kirish kodi berish (yaratish, o'zgartirish, o'chirish)."""
from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import codes
import db
from handlers.filters import IsAdmin
from states import EditCode
from utils import btn, esc, kb_of, show

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


async def _row(kind: str, item_id: int) -> dict | None:
    return await (db.get_test(item_id) if kind == "t" else db.get_material(item_id))


def _back(kind: str, row: dict) -> str:
    return f"a:t:{row['id']}" if kind == "t" else f"a:mc:{row['category_id']}:0"


async def _set_code(kind: str, item_id: int, code: str | None) -> None:
    if kind == "t":
        await db.update_test(item_id, code=code)
    else:
        await db.set_material_code(item_id, code)


async def code_link(bot: Bot, code: str) -> str:
    me = await bot.get_me()
    return f"https://t.me/{me.username}?start=c_{code}"


async def _view(bot: Bot, kind: str, item_id: int) -> tuple[str, object] | None:
    row = await _row(kind, item_id)
    if row is None:
        return None
    what = "Test" if kind == "t" else "Material"
    lines = [f"🔑 <b>Kod</b> — {what}: {esc(row['title'])}", ""]
    rows = [[btn("🎲 Yangi kod yaratish" if row["code"] else "🎲 Avto kod yaratish", f"a:kg:{kind}:{item_id}")],
            [btn("✏️ O'zim yozaman", f"a:ke:{kind}:{item_id}")]]
    if row["code"]:
        lines += [f"Kod: <code>{row['code']}</code>", f"Havola: {await code_link(bot, row['code'])}", ""]
        rows.append([btn("🗑 Kodni o'chirish", f"a:kx:{kind}:{item_id}")])
    else:
        lines += ["Kod berilmagan.", ""]
    lines.append("O'quvchi kodni botga yozsa (yoki «🔑 Kod kiritish» orqali yuborsa) shu "
                 + ("test" if kind == "t" else "material") + " ochiladi. Havolani bossa ham ochiladi.")
    if kind == "t":
        lines.append("Testni ro'yxatdan yashirsangiz, uni faqat kodi borlar ocha oladi.")
    rows.append([btn("⬅️ Orqaga", _back(kind, row))])
    return "\n".join(lines), kb_of(*rows)


@router.callback_query(F.data.regexp(r"^a:kc:[tm]:\d+$"))
async def show_code(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    _, _, kind, item_id = c.data.split(":")
    view = await _view(c.bot, kind, int(item_id))
    await c.answer()
    if view is None:
        await show(c, "Topilmadi.")
        return
    await show(c, *view)


@router.callback_query(F.data.regexp(r"^a:kg:[tm]:\d+$"))
async def generate_code(c: CallbackQuery) -> None:
    _, _, kind, item_id = c.data.split(":")
    if await _row(kind, int(item_id)) is None:
        await c.answer("Topilmadi", show_alert=True)
        return
    await _set_code(kind, int(item_id), await codes.generate())
    await c.answer("Yangi kod yaratildi")
    await show(c, *(await _view(c.bot, kind, int(item_id))))


@router.callback_query(F.data.regexp(r"^a:kx:[tm]:\d+$"))
async def remove_code(c: CallbackQuery) -> None:
    _, _, kind, item_id = c.data.split(":")
    if await _row(kind, int(item_id)) is None:
        await c.answer("Topilmadi", show_alert=True)
        return
    await _set_code(kind, int(item_id), None)
    await c.answer("Kod o'chirildi")
    await show(c, *(await _view(c.bot, kind, int(item_id))))


@router.callback_query(F.data.regexp(r"^a:ke:[tm]:\d+$"))
async def custom_code_start(c: CallbackQuery, state: FSMContext) -> None:
    _, _, kind, item_id = c.data.split(":")
    await c.answer()
    await state.set_state(EditCode.value)
    await state.update_data(kind=kind, item_id=int(item_id))
    await c.bot.send_message(c.from_user.id, f"✏️ Yangi kodni yuboring.\n{codes.CODE_RULES}\nBekor qilish: /cancel")


@router.message(EditCode.value, F.text)
async def custom_code_save(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    code = codes.normalize(m.text)
    if not codes.is_valid(code):
        await m.answer(f"❌ Kod mos emas. {codes.CODE_RULES}")
        return
    if await db.code_taken(code, "test" if data["kind"] == "t" else "material", data["item_id"]):
        await m.answer("❌ Bu kod band. Boshqasini yozing.")
        return
    await state.clear()
    await _set_code(data["kind"], data["item_id"], code)
    view = await _view(m.bot, data["kind"], data["item_id"])
    await m.answer("✅ Kod saqlandi.\n\n" + view[0], reply_markup=view[1])
