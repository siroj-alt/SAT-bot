"""Materiallar (foydalanuvchi qismi): kategoriyalar, ochish, qidirish."""
from datetime import date

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import config
import db
from states import Search
from utils import btn, esc, kb_of, pager, paginate, show

router = Router()
ICONS = {"document": "📄", "video": "🎬", "audio": "🎧", "photo": "🖼", "text": "📝", "link": "🔗"}


async def _categories_view() -> tuple[str, object]:
    cats = await db.list_categories()
    if not cats:
        return "📚 Materiallar hali qo'shilmagan.", None
    rows = [[btn(f"📁 {c['title']} ({c['n']})", f"mc:{c['id']}:0")] for c in cats]
    rows.append([btn("🔎 Qidirish", "ms")])
    return "📚 <b>Materiallar</b>\nKategoriyani tanlang:", kb_of(*rows)


async def open_menu(m: Message, state: FSMContext) -> None:
    text, kb = await _categories_view()
    await m.answer(text, reply_markup=kb)


@router.callback_query(F.data == "mcats")
async def back_to_categories(c: CallbackQuery) -> None:
    await c.answer()
    text, kb = await _categories_view()
    await show(c, text, kb)


def is_locked(mat: dict) -> bool:
    return bool(mat["available_from"]) and mat["available_from"] > config.today().isoformat()


def pretty_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.%Y")


@router.callback_query(F.data.startswith("mc:"))
async def category_view(c: CallbackQuery) -> None:
    _, cid, page = c.data.split(":")
    cat = await db.get_category(int(cid))
    await c.answer()
    if not cat:
        await show(c, "Kategoriya topilmadi.")
        return
    mats = await db.list_materials(cat["id"])
    chunk, page, pages = paginate(mats, int(page), 8)
    rows = []
    for mat in chunk:
        if is_locked(mat):
            rows.append([btn(f"🔒 {mat['title']} — {pretty_date(mat['available_from'])} dan", f"mi:{mat['id']}")])
        else:
            rows.append([btn(f"{ICONS.get(mat['kind'], '📄')} {mat['title']}", f"mi:{mat['id']}")])
    rows.append(pager(f"mc:{cat['id']}", page, pages))
    rows.append([btn("⬅️ Kategoriyalar", "mcats")])
    body = f"📁 <b>{esc(cat['title'])}</b>" + ("" if mats else "\n\nBu kategoriyada hozircha material yo'q.")
    await show(c, body, kb_of(*rows))


async def send_material(bot: Bot, uid: int, mat: dict) -> None:
    protect = bool(mat["protect"]) or (await db.get_setting("protect_all", "0")) == "1"
    caption = f"<b>{esc(mat['title'])}</b>"
    if mat["description"]:
        caption += f"\n{esc(mat['description'][:700])}"
    kind, fid = mat["kind"], mat["file_id"]
    if kind == "document":
        await bot.send_document(uid, fid, caption=caption, protect_content=protect)
    elif kind == "video":
        await bot.send_video(uid, fid, caption=caption, protect_content=protect)
    elif kind == "audio":
        await bot.send_audio(uid, fid, caption=caption, protect_content=protect)
    elif kind == "photo":
        await bot.send_photo(uid, fid, caption=caption, protect_content=protect)
    else:  # text, link
        await bot.send_message(uid, f"{caption}\n\n{esc(mat['content'] or '')}", protect_content=protect)


@router.callback_query(F.data.startswith("mi:"))
async def material_open(c: CallbackQuery) -> None:
    mat = await db.get_material(int(c.data.split(":")[1]))
    if not mat:
        await c.answer("Material topilmadi", show_alert=True)
        return
    if is_locked(mat):
        await c.answer(f"🔒 Bu material {pretty_date(mat['available_from'])} kuni ochiladi", show_alert=True)
        return
    await c.answer()
    await send_material(c.bot, c.from_user.id, mat)


# --------------------------------------------------------------------------- qidiruv
@router.callback_query(F.data == "ms")
async def search_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(Search.query)
    await c.bot.send_message(c.from_user.id, "🔎 Qidiruv so'zini yuboring (masalan: <i>grammar</i>). Bekor qilish: /cancel")


@router.message(Search.query, F.text)
async def search_run(m: Message, state: FSMContext) -> None:
    await state.clear()
    found = await db.search_materials(m.text.strip(), config.today().isoformat())
    if not found:
        await m.answer("😕 Hech narsa topilmadi. Boshqa so'z bilan urinib ko'ring.")
        return
    rows = [[btn(f"{ICONS.get(x['kind'], '📄')} {x['title']}", f"mi:{x['id']}")] for x in found]
    await m.answer(f"🔎 Topildi: {len(found)} ta", reply_markup=kb_of(*rows))
