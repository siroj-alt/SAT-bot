"""Majburiy obuna kanallarini boshqarish (faqat adminlar)."""
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import db
import subscription
from handlers.filters import IsAdmin
from states import AddChannel, EditChannelLink
from utils import btn, esc, kb_of, show

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

BACK_LIST = [btn("⬅️ Kanallar", "a:cl")]
LINK_RE = re.compile(r"^(https?://)?(t|telegram)\.me/\S+$", re.I)


async def _list_view() -> tuple[str, object]:
    chans = await db.list_channels()
    if chans:
        text = ("📢 <b>Majburiy obuna</b>\n\nFoydalanuvchilar quyidagi (yoqilgan) kanallarga obuna bo'lmaguncha "
                "botdan foydalana olmaydi. Adminlarga cheklov yo'q.")
    else:
        text = "📢 <b>Majburiy obuna</b>\n\nHozircha kanal qo'shilmagan — obuna talabi o'chiq."
    rows = [[btn(f"{'✅' if c['enabled'] else '⏸'} {c['title']}", f"a:c:{c['id']}")] for c in chans]
    rows.append([btn("➕ Kanal qo'shish", "a:ca")])
    rows.append([btn("⬅️ Admin panel", "a:home")])
    return text, kb_of(*rows)


@router.callback_query(F.data == "a:cl")
async def channels_list(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _list_view()
    await c.answer()
    await show(c, text, kb)


async def _detail_view(cid: int) -> tuple[str, object] | None:
    ch = await db.get_channel(cid)
    if not ch:
        return None
    link = ch["invite_link"] or (f"https://t.me/{ch['username']}" if ch["username"] else "—")
    text = (f"📢 <b>{esc(ch['title'])}</b>\n\n"
            f"🆔 <code>{ch['chat_id']}</code>\n"
            f"🔗 {esc(link)}\n"
            f"Holati: {'✅ yoqilgan' if ch['enabled'] else '⏸ o‘chirilgan (tekshirilmaydi)'}")
    kb = kb_of(
        [btn("⏸ O'chirish" if ch["enabled"] else "▶️ Yoqish", f"a:ct:{cid}")],
        [btn("🔍 Bot holatini tekshirish", f"a:cs:{cid}")],
        [btn("🔗 Havolani o'zgartirish", f"a:cu:{cid}")],
        [btn("🗑 Ro'yxatdan olib tashlash", f"a:cx:{cid}")],
        BACK_LIST,
    )
    return text, kb


@router.callback_query(F.data.regexp(r"^a:c:\d+$"))
async def channel_detail(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    view = await _detail_view(int(c.data.split(":")[2]))
    await c.answer()
    if view is None:
        await show(c, "Kanal topilmadi.", kb_of(BACK_LIST))
        return
    await show(c, *view)


@router.callback_query(F.data.startswith("a:ct:"))
async def channel_toggle(c: CallbackQuery) -> None:
    cid = int(c.data.split(":")[2])
    await db.toggle_channel(cid)
    subscription.clear_cache()
    await c.answer("Saqlandi")
    view = await _detail_view(cid)
    if view:
        await show(c, *view)


@router.callback_query(F.data.startswith("a:cs:"))
async def channel_status(c: CallbackQuery) -> None:
    ch = await db.get_channel(int(c.data.split(":")[2]))
    if not ch:
        await c.answer("Kanal topilmadi", show_alert=True)
        return
    try:
        me = await c.bot.get_chat_member(ch["chat_id"], c.bot.id)
        count = await c.bot.get_chat_member_count(ch["chat_id"])
    except TelegramAPIError as e:
        await c.answer(f"⚠️ Kanalga ulanib bo'lmadi: {e.message[:150]}", show_alert=True)
        return
    if me.status in ("administrator", "creator"):
        await c.answer(f"✅ Bot kanalda admin. A'zolar soni: {count}", show_alert=True)
    else:
        await c.answer("⚠️ Bot bu kanalda admin EMAS — obuna tekshiruvi ishlamaydi. "
                       "Botni kanalga admin qilib qo'shing.", show_alert=True)


@router.callback_query(F.data.startswith("a:cx:"))
async def channel_delete_ask(c: CallbackQuery) -> None:
    cid = int(c.data.split(":")[2])
    await c.answer()
    await show(c, "🗑 Kanalni majburiy obuna ro'yxatidan olib tashlaysizmi?",
               kb_of([btn("✅ Ha", f"a:cxy:{cid}"), btn("↩️ Yo'q", f"a:c:{cid}")]))


@router.callback_query(F.data.startswith("a:cxy:"))
async def channel_delete(c: CallbackQuery) -> None:
    await db.delete_channel(int(c.data.split(":")[2]))
    subscription.clear_cache()
    await c.answer("O'chirildi")
    text, kb = await _list_view()
    await show(c, text, kb)


# --------------------------------------------------------------------------- qo'shish
@router.callback_query(F.data == "a:ca")
async def channel_add_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(AddChannel.ident)
    await c.bot.send_message(
        c.from_user.id,
        "➕ <b>Kanal qo'shish</b>\n\n"
        "1️⃣ Avval botni kanalga <b>administrator</b> qilib qo'shing (a'zolarni ko'ra olishi uchun).\n"
        "2️⃣ Keyin quyidagilardan birini yuboring:\n"
        "• kanal <b>@username</b> yoki t.me havolasi\n"
        "• kanal ID si (<code>-100...</code>)\n"
        "• kanaldan <b>forward</b> qilingan istalgan xabar (yopiq kanal uchun qulay)\n\n"
        "Bekor qilish: /cancel",
    )


def _extract_ref(m: Message) -> int | str | None:
    origin = getattr(m, "forward_origin", None)
    chat = getattr(origin, "chat", None) if origin is not None else None
    if chat is None:
        chat = getattr(m, "forward_from_chat", None)
    if chat is not None:
        return chat.id
    if not m.text:
        return None
    text = m.text.strip()
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    match = re.fullmatch(r"(?:https?://)?(?:t|telegram)\.me/([A-Za-z0-9_]{4,})/?", text, re.I)
    if match:
        return "@" + match.group(1)
    if re.fullmatch(r"@[A-Za-z0-9_]{4,}", text):
        return text
    return None


@router.message(AddChannel.ident)
async def channel_add(m: Message, state: FSMContext) -> None:
    ref = _extract_ref(m)
    if ref is None:
        await m.answer("❌ Tushunmadim. @username, ID yoki kanaldan forward qilingan xabar yuboring.")
        return
    try:
        chat = await m.bot.get_chat(ref)
    except TelegramAPIError:
        await m.answer("❌ Kanal topilmadi. Bot kanalga qo'shilganini va ma'lumot to'g'ri ekanini tekshiring.")
        return
    if chat.type not in ("channel", "supergroup", "group"):
        await m.answer("❌ Bu kanal yoki guruh emas.")
        return
    try:
        me = await m.bot.get_chat_member(chat.id, m.bot.id)
    except TelegramAPIError:
        me = None
    if me is None or me.status not in ("administrator", "creator"):
        await m.answer("❌ Bot bu kanalda <b>admin emas</b>. Botni kanalga administrator qilib qo'shing va "
                       "qaytadan yuboring.")
        return

    link = f"https://t.me/{chat.username}" if chat.username else None
    if link is None:
        try:
            link = await m.bot.export_chat_invite_link(chat.id)
        except TelegramAPIError:
            link = None
    cid = await db.add_channel(chat.id, chat.title or str(chat.id), chat.username, link)
    subscription.clear_cache()
    if link is None:
        await state.set_state(AddChannel.link)
        await state.update_data(cid=cid)
        await m.answer("✅ Kanal qo'shildi, lekin havolani avtomatik olib bo'lmadi.\n"
                       "Kanalning taklif havolasini yuboring (masalan: https://t.me/+AbCd...).")
        return
    await state.clear()
    text, kb = await _list_view()
    await m.answer(f"✅ <b>{esc(chat.title or '')}</b> majburiy obunaga qo'shildi.\n\n" + text, reply_markup=kb)


@router.message(AddChannel.link, F.text)
@router.message(EditChannelLink.link, F.text)
async def channel_link_save(m: Message, state: FSMContext) -> None:
    link = m.text.strip()
    if not LINK_RE.match(link):
        await m.answer("❌ Bu t.me havolasiga o'xshamaydi. Masalan: https://t.me/+AbCdEf")
        return
    if not link.lower().startswith("http"):
        link = "https://" + link
    cid = (await state.get_data())["cid"]
    await state.clear()
    await db.set_channel_link(cid, link)
    text, kb = await _list_view()
    await m.answer("✅ Havola saqlandi.\n\n" + text, reply_markup=kb)


@router.callback_query(F.data.startswith("a:cu:"))
async def channel_link_edit(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(EditChannelLink.link)
    await state.update_data(cid=int(c.data.split(":")[2]))
    await c.bot.send_message(c.from_user.id, "🔗 Yangi taklif havolasini yuboring (https://t.me/...). Bekor: /cancel")
