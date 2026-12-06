"""Admin: materiallar (kategoriyalar, fayllar, vaqtli ochilish, himoya)."""
import os
from datetime import datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import codes
import db
from handlers.admin_codes import code_link
from handlers.filters import IsAdmin
from handlers.materials import ICONS
from states import NewCat, NewMat
from utils import btn, esc, kb_of, pager, paginate, show

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

BACK_LIST = [btn("⬅️ Materiallar", "a:ml")]


# --------------------------------------------------------------------------- kategoriyalar
async def _cats_view() -> tuple[str, object]:
    cats = await db.list_categories()
    rows = [[btn(f"📁 {c['title']} ({c['n']})", f"a:mc:{c['id']}:0")] for c in cats]
    rows.append([btn("➕ Kategoriya", "a:mcn"), btn("➕ Material", "a:mn")])
    rows.append([btn("⬅️ Admin panel", "a:home")])
    text = "📚 <b>Materiallar</b>" + ("" if cats else "\n\nHozircha kategoriya yo'q. Avval kategoriya yarating.")
    return text, kb_of(*rows)


@router.callback_query(F.data == "a:ml")
async def materials_home(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _cats_view()
    await c.answer()
    await show(c, text, kb)


@router.callback_query(F.data == "a:mcn")
async def cat_new(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(NewCat.title)
    await c.bot.send_message(c.from_user.id, "📁 Kategoriya nomini yuboring (masalan: <i>Grammar</i>). Bekor: /cancel")


@router.message(NewCat.title, F.text)
async def cat_save(m: Message, state: FSMContext) -> None:
    await state.clear()
    await db.add_category(m.text.strip()[:60])
    text, kb = await _cats_view()
    await m.answer("✅ Kategoriya qo'shildi.\n\n" + text, reply_markup=kb)


async def _render_category(c: CallbackQuery, cid: int, page: int) -> None:
    cat = await db.get_category(cid)
    if not cat:
        await show(c, "Kategoriya topilmadi.", kb_of(BACK_LIST))
        return
    mats = await db.list_materials(cid)
    chunk, page, pages = paginate(mats, page, 6)
    lines = [f"📁 <b>{esc(cat['title'])}</b>", ""]
    rows = []
    for mat in chunk:
        flags = ((" 🔐" if mat["protect"] else "") + (f" 🔒{mat['available_from']}" if mat["available_from"] else "")
                 + (f" 🔑<code>{mat['code']}</code>" if mat["code"] else ""))
        lines.append(f"{ICONS.get(mat['kind'], '📄')} {esc(mat['title'])}{flags}")
        rows.append([btn(f"🔑 {mat['title'][:22]}", f"a:kc:m:{mat['id']}"), btn("🗑", f"a:md:{mat['id']}:{cid}")])
    if not mats:
        lines.append("Bu kategoriyada material yo'q.")
    else:
        lines += ["", "🔐 himoyalangan · 🔒 ochilish sanasi · 🔑 kod", "Tugmalar: 🔑 — kod berish, 🗑 — o'chirish"]
    rows.append(pager(f"a:mc:{cid}", page, pages))
    rows.append([btn("➕ Material qo'shish", f"a:mnc:{cid}")])
    rows.append([btn("🗑 Kategoriyani o'chirish", f"a:mcx:{cid}")])
    rows.append(BACK_LIST)
    await show(c, "\n".join(lines), kb_of(*rows))


@router.callback_query(F.data.startswith("a:mc:"))
async def category_view(c: CallbackQuery) -> None:
    _, _, cid, page = c.data.split(":")
    await c.answer()
    await _render_category(c, int(cid), int(page))


@router.callback_query(F.data.startswith("a:mcx:"))
async def cat_delete_ask(c: CallbackQuery) -> None:
    cid = int(c.data.split(":")[2])
    await c.answer()
    await show(c, "🗑 Kategoriya va undagi <b>barcha materiallar</b> o'chadi. Davom etamizmi?",
               kb_of([btn("✅ Ha", f"a:mcxy:{cid}"), btn("↩️ Yo'q", f"a:mc:{cid}:0")]))


@router.callback_query(F.data.startswith("a:mcxy:"))
async def cat_delete(c: CallbackQuery) -> None:
    await db.delete_category(int(c.data.split(":")[2]))
    text, kb = await _cats_view()
    await c.answer("O'chirildi")
    await show(c, text, kb)


@router.callback_query(F.data.startswith("a:md:"))
async def material_delete(c: CallbackQuery) -> None:
    _, _, mid, cid = c.data.split(":")
    await db.delete_material(int(mid))
    await c.answer("O'chirildi")
    await _render_category(c, int(cid), 0)


# --------------------------------------------------------------------------- yangi material
@router.callback_query(F.data == "a:mn")
async def material_pick_category(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    cats = await db.list_categories()
    await c.answer()
    if not cats:
        await show(c, "Avval kategoriya yarating.", kb_of([btn("➕ Kategoriya", "a:mcn")], BACK_LIST))
        return
    rows = [[btn(f"📁 {x['title']}", f"a:mnc:{x['id']}")] for x in cats]
    await show(c, "Qaysi kategoriyaga qo'shamiz?", kb_of(*rows, BACK_LIST))


@router.callback_query(F.data.startswith("a:mnc:"))
async def material_start(c: CallbackQuery, state: FSMContext) -> None:
    cid = int(c.data.split(":")[2])
    await c.answer()
    await state.set_state(NewMat.content)
    await state.update_data(cid=cid)
    await c.bot.send_message(
        c.from_user.id,
        "📎 Materialni yuboring:\n• fayl (PDF, DOCX...), video, audio yoki rasm — izohi (caption) tavsif bo'ladi\n"
        "• yoki matn / havola\n\nBekor qilish: /cancel",
    )


def _extract(m: Message) -> dict | None:
    if m.document:
        name = os.path.splitext(m.document.file_name or "")[0]
        return {"kind": "document", "file_id": m.document.file_id, "hint": name, "desc": m.caption or ""}
    if m.video:
        return {"kind": "video", "file_id": m.video.file_id, "hint": m.video.file_name or "Video",
                "desc": m.caption or ""}
    if m.audio:
        return {"kind": "audio", "file_id": m.audio.file_id, "hint": m.audio.title or m.audio.file_name or "Audio",
                "desc": m.caption or ""}
    if m.photo:
        return {"kind": "photo", "file_id": m.photo[-1].file_id, "hint": "Rasm", "desc": m.caption or ""}
    if m.text:
        text = m.text.strip()
        kind = "link" if text.lower().startswith(("http://", "https://")) else "text"
        return {"kind": kind, "content": text, "hint": text.split("\n")[0][:50], "desc": ""}
    return None


@router.message(NewMat.content)
async def material_content(m: Message, state: FSMContext) -> None:
    info = _extract(m)
    if info is None:
        await m.answer("❌ Bu turdagi xabar qabul qilinmaydi. Fayl, video, audio, rasm yoki matn yuboring.")
        return
    await state.update_data(**info)
    await state.set_state(NewMat.title)
    await m.answer(f"Material sarlavhasini yuboring yoki «-» yuboring (avtomatik: <i>{esc(info['hint'] or 'Material')}</i>).")


@router.message(NewMat.title, F.text)
async def material_title(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    title = (data["hint"] or "Material") if m.text.strip() == "-" else m.text.strip()
    await state.update_data(title=title[:100])
    await state.set_state(NewMat.date)
    await m.answer("📅 Qachondan ochiq bo'lsin? Sanani <b>KK.OO.YYYY</b> ko'rinishida yuboring (masalan: 20.12.2026) "
                   "yoki hozir ochish uchun tugmani bosing.",
                   reply_markup=kb_of([btn("✅ Hozir ochiq", "a:mds")]))


async def _ask_protect(target, state: FSMContext) -> None:
    await state.set_state(NewMat.protect)
    await target.answer("🔐 Materialni himoyalaymizmi? (foydalanuvchi forward qila olmaydi va saqlay olmaydi)",
                        reply_markup=kb_of([btn("🔐 Himoyalash", "a:mpy"), btn("🔓 Himoyasiz", "a:mpn")]))


@router.callback_query(NewMat.date, F.data == "a:mds")
async def material_date_now(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.update_data(available_from=None)
    await _ask_protect(c.message, state)


@router.message(NewMat.date, F.text)
async def material_date(m: Message, state: FSMContext) -> None:
    raw = m.text.strip().replace("/", ".").replace("-", ".")
    try:
        d = datetime.strptime(raw, "%d.%m.%Y").date()
    except ValueError:
        await m.answer("❌ Format noto'g'ri. Masalan: 20.12.2026")
        return
    await state.update_data(available_from=d.isoformat())
    await _ask_protect(m, state)


@router.callback_query(NewMat.protect, F.data.in_({"a:mpy", "a:mpn"}))
async def material_protect(c: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(protect=c.data == "a:mpy")
    await state.set_state(NewMat.code)
    await c.answer()
    await show(
        c,
        "🔑 Materialga kirish kodi berasizmi? O'quvchi kodni botga yozsa, shu material chiqadi.\n\n"
        f"Yoki o'z kodingizni yozib yuboring ({codes.CODE_RULES}).",
        kb_of([btn("🎲 Avto kod", "a:mka")], [btn("➡️ Kodsiz", "a:mkn")]),
    )


async def _finish_material(bot, state: FSMContext, code: str | None) -> tuple[str, object]:
    data = await state.get_data()
    await state.clear()
    mid = await db.add_material(
        data["cid"], data["title"], data.get("desc", ""), data["kind"], data.get("file_id"),
        data.get("content"), data.get("protect", False), data.get("available_from"),
    )
    text = f"✅ Material qo'shildi: <b>{esc(data['title'])}</b>"
    if code:
        await db.set_material_code(mid, code)
        text += f"\n🔑 Kod: <code>{code}</code>\nHavola: {await code_link(bot, code)}"
    return text, kb_of([btn("➕ Yana material", f"a:mnc:{data['cid']}")],
                       [btn("📁 Kategoriya", f"a:mc:{data['cid']}:0")])


@router.callback_query(NewMat.code, F.data == "a:mka")
async def material_code_auto(c: CallbackQuery, state: FSMContext) -> None:
    text, kb = await _finish_material(c.bot, state, await codes.generate())
    await c.answer("Saqlandi")
    await show(c, text, kb)


@router.callback_query(NewMat.code, F.data == "a:mkn")
async def material_code_none(c: CallbackQuery, state: FSMContext) -> None:
    text, kb = await _finish_material(c.bot, state, None)
    await c.answer("Saqlandi")
    await show(c, text, kb)


@router.message(NewMat.code, F.text)
async def material_code_custom(m: Message, state: FSMContext) -> None:
    code = codes.normalize(m.text)
    if not codes.is_valid(code):
        await m.answer(f"❌ Kod mos emas. {codes.CODE_RULES}")
        return
    if await db.code_taken(code):
        await m.answer("❌ Bu kod band. Boshqasini yozing.")
        return
    text, kb = await _finish_material(m.bot, state, code)
    await m.answer(text, reply_markup=kb)
