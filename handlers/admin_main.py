"""Admin panel: bosh menyu, statistika, e'lon yuborish, eksport, adminlar, sozlamalar, ustozga javob."""
import asyncio
import csv
import io
import logging
from datetime import datetime

from aiogram import F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import auth
import config
import db
from handlers.filters import IsAdmin
from states import AddAdmin, Broadcast, EditSetting, TeacherReply
from utils import btn, esc, kb_of, mass_send, show

log = logging.getLogger(__name__)
router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

bg_tasks: set[asyncio.Task] = set()  # fon vazifalariga havolani saqlab turish (GC o'chirib yubormasligi uchun)

SETTING_LABELS = {
    "welcome": "👋 Salomlashuv matni",
    "schedule": "📅 Dars jadvali (onlayn dars havolalari ham shu yerda)",
    "about": "ℹ️ Ma'lumot (ustoz, aloqa)",
}


def home_kb():
    return kb_of(
        [btn("📝 Testlar", "a:tl:0"), btn("📚 Materiallar", "a:ml")],
        [btn("📢 Majburiy obuna", "a:cl"), btn("📊 Statistika", "a:st")],
        [btn("📨 E'lon yuborish", "a:bc"), btn("📤 Eksport", "a:ex")],
        [btn("👥 Adminlar", "a:al"), btn("⚙️ Sozlamalar", "a:se")],
    )


HOME_TEXT = "👑 <b>Admin panel</b>"


async def open_panel(m: Message, state: FSMContext) -> None:
    await m.answer(HOME_TEXT, reply_markup=home_kb())


@router.message(Command("admin"))
async def cmd_admin(m: Message, state: FSMContext) -> None:
    await state.clear()
    await open_panel(m, state)


@router.callback_query(F.data == "a:home")
async def home(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await c.answer()
    await show(c, HOME_TEXT, home_kb())


BACK_HOME = [btn("⬅️ Admin panel", "a:home")]


# --------------------------------------------------------------------------- statistika
@router.callback_query(F.data == "a:st")
async def stats(c: CallbackQuery) -> None:
    s = await db.stats_overview()
    u, a = s["users"], s["attempts"]
    lines = [
        "📊 <b>Statistika</b>",
        "",
        f"👥 Foydalanuvchilar: <b>{u['total']}</b> (24 soatda faol: {u['d1']}, 7 kunda: {u['d7']}, bloklagan: {u['blocked']})",
        f"📝 Testlar: {s['tests']} · ❓ Savollar: {s['questions']} · 📚 Materiallar: {s['materials']}",
        f"✅ Yakunlangan urinishlar: <b>{a['n']}</b>" + (f" · o'rtacha: <b>{round(a['avgp'])}%</b>" if a["n"] else ""),
    ]
    if s["top_tests"]:
        lines += ["", "🔥 <b>Eng ko'p yechilgan testlar:</b>"]
        lines += [f"• {esc(t['title'])} — {t['n']} marta, o'rtacha {round(t['avgp'])}%" for t in s["top_tests"]]
    weak = await db.topic_stats(min_n=5, limit=5)
    if weak:
        lines += ["", "⚠️ <b>Eng qiyin mavzular</b> (to'g'ri javoblar ulushi):"]
        lines += [f"• {esc(t['topic'])} — {t['pct']}% ({t['n']} javob)" for t in weak]
    await c.answer()
    await show(c, "\n".join(lines), kb_of(BACK_HOME))


# --------------------------------------------------------------------------- e'lon yuborish
@router.callback_query(F.data == "a:bc")
async def bc_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(Broadcast.content)
    await c.bot.send_message(c.from_user.id, "📨 Foydalanuvchilarga yuboriladigan xabarni yuboring "
                                             "(matn, rasm, video, fayl — hammasi bo'ladi).\nBekor qilish: /cancel")


@router.message(Broadcast.content)
async def bc_content(m: Message, state: FSMContext) -> None:
    await state.update_data(chat_id=m.chat.id, message_id=m.message_id)
    await state.set_state(Broadcast.confirm)
    n = await db.count_users(active_only=True)
    await m.bot.copy_message(m.chat.id, m.chat.id, m.message_id)
    await m.answer(f"⬆️ Shu xabar <b>{n}</b> ta foydalanuvchiga yuboriladi. Tasdiqlaysizmi?",
                   reply_markup=kb_of([btn("✅ Yuborish", "a:bcy"), btn("❌ Bekor qilish", "a:bcn")]))


@router.callback_query(Broadcast.confirm, F.data == "a:bcy")
async def bc_confirm(c: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    await c.answer("Yuborish boshlandi")
    status = await c.message.edit_text("⏳ Yuborilmoqda...")
    task = asyncio.create_task(_run_broadcast(c.bot, status, data["chat_id"], data["message_id"]))
    bg_tasks.add(task)
    task.add_done_callback(bg_tasks.discard)


@router.callback_query(F.data == "a:bcn")
async def bc_cancel(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await c.answer()
    await show(c, "❌ Bekor qilindi.", kb_of(BACK_HOME))


async def _run_broadcast(bot, status: Message, from_chat: int, message_id: int) -> None:
    ids = await db.all_user_ids(active_only=True)

    async def send(uid: int) -> None:
        await bot.copy_message(uid, from_chat, message_id)

    async def progress(done: int, total: int) -> None:
        try:
            await status.edit_text(f"⏳ Yuborilmoqda... {done}/{total}")
        except Exception:  # noqa: BLE001
            pass

    ok, fail = await mass_send(bot, ids, send, progress)
    await status.edit_text(f"✅ E'lon yuborildi.\nYetib bordi: <b>{ok}</b>\nYetmadi (bot bloklangan va h.k.): {fail}",
                           reply_markup=kb_of(BACK_HOME))


# --------------------------------------------------------------------------- eksport
@router.callback_query(F.data == "a:ex")
async def export_menu(c: CallbackQuery) -> None:
    await c.answer()
    await show(c, "📤 <b>Eksport</b> (CSV, Excel'da ochiladi)",
               kb_of([btn("👥 Foydalanuvchilar", "a:ex:u")], [btn("📝 Test natijalari", "a:ex:r")], BACK_HOME))


def _fmt_ts(ts) -> str:
    return datetime.fromtimestamp(ts, config.TZ).strftime("%Y-%m-%d %H:%M") if ts else ""


def _csv_file(name: str, headers: list[str], rows: list[list]) -> BufferedInputFile:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return BufferedInputFile(("﻿" + buf.getvalue()).encode("utf-8"), filename=name)


@router.callback_query(F.data == "a:ex:u")
async def export_users(c: CallbackQuery) -> None:
    rows = await db.export_users()
    data = [[r["id"], r["first_name"], r["username"] or "", r["exam_date"] or "", r["target_score"] or "",
             r["streak"], r["attempts"], round(r["avg_percent"]) if r["avg_percent"] is not None else "",
             "ha" if r["is_blocked"] else "", _fmt_ts(r["created_at"])] for r in rows]
    await c.answer()
    await c.message.answer_document(_csv_file(
        "foydalanuvchilar.csv",
        ["ID", "Ism", "Username", "Imtihon sanasi", "Maqsad ball", "Streak", "Urinishlar", "O'rtacha %",
         "Bot bloklangan", "Qo'shilgan"], data))


@router.callback_query(F.data == "a:ex:r")
async def export_results(c: CallbackQuery) -> None:
    rows = await db.export_results()
    data = [[r["id"], r["user_id"], r["first_name"] or "", r["username"] or "", r["test"], r["kind"],
             r["correct"], r["total"], round(100 * r["correct"] / r["total"]) if r["total"] else 0,
             _fmt_ts(r["finished_at"])] for r in rows]
    await c.answer()
    await c.message.answer_document(_csv_file(
        "natijalar.csv",
        ["Urinish ID", "User ID", "Ism", "Username", "Test", "Turi", "To'g'ri", "Jami", "Foiz", "Tugagan vaqt"], data))


# --------------------------------------------------------------------------- adminlar
async def _admins_view() -> tuple[str, object]:
    rows = [[btn(f"🗑 {uid}", f"a:ar:{uid}")] for uid in auth.extra_ids()]
    lines = ["👥 <b>Adminlar</b>", "", "Asosiy (o'chirib bo'lmaydi): "
             + (", ".join(f"<code>{i}</code>" for i in sorted(config.SUPER_ADMINS)) or "—")]
    lines.append("Qo'shimcha: " + (", ".join(f"<code>{i}</code>" for i in auth.extra_ids()) or "yo'q"))
    return "\n".join(lines), kb_of(*rows, [btn("➕ Admin qo'shish", "a:aa")], BACK_HOME)


@router.callback_query(F.data == "a:al")
async def admins_list(c: CallbackQuery) -> None:
    text, kb = await _admins_view()
    await c.answer()
    await show(c, text, kb)


@router.callback_query(F.data == "a:aa")
async def admin_add_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(AddAdmin.ident)
    await c.bot.send_message(c.from_user.id, "Yangi adminning Telegram ID raqamini yuboring "
                                             "(ID ni @userinfobot orqali bilish mumkin). Bekor qilish: /cancel")


@router.message(AddAdmin.ident, F.text)
async def admin_add_save(m: Message, state: FSMContext) -> None:
    raw = m.text.strip()
    if not raw.isdigit():
        await m.answer("❌ Faqat raqamli ID yuboring.")
        return
    await state.clear()
    uid = int(raw)
    await db.add_admin(uid)
    auth.add_extra(uid)
    text, kb = await _admins_view()
    await m.answer("✅ Admin qo'shildi.\n\n" + text, reply_markup=kb)


@router.callback_query(F.data.startswith("a:ar:"))
async def admin_remove(c: CallbackQuery) -> None:
    uid = int(c.data.split(":")[2])
    await db.remove_admin(uid)
    auth.remove_extra(uid)
    await c.answer("O'chirildi")
    text, kb = await _admins_view()
    await show(c, text, kb)


# --------------------------------------------------------------------------- sozlamalar
async def _settings_view() -> tuple[str, object]:
    protect = (await db.get_setting("protect_all", "0")) == "1"
    rows = [[btn(label, f"a:sv:{key}")] for key, label in SETTING_LABELS.items()]
    rows.append([btn(f"🔒 Materiallarni himoyalash: {'YOQILGAN' if protect else 'o‘chiq'}", "a:sp")])
    text = ("⚙️ <b>Sozlamalar</b>\n\n🔒 Himoya yoqilsa, foydalanuvchilar materiallarni forward qila olmaydi "
            "va saqlay olmaydi (barcha materiallar uchun).")
    return text, kb_of(*rows, BACK_HOME)


@router.callback_query(F.data == "a:se")
async def settings_menu(c: CallbackQuery) -> None:
    text, kb = await _settings_view()
    await c.answer()
    await show(c, text, kb)


@router.callback_query(F.data == "a:sp")
async def settings_protect(c: CallbackQuery) -> None:
    cur = (await db.get_setting("protect_all", "0")) == "1"
    await db.set_setting("protect_all", "0" if cur else "1")
    await c.answer("Saqlandi")
    text, kb = await _settings_view()
    await show(c, text, kb)


@router.callback_query(F.data.startswith("a:sv:"))
async def setting_edit_start(c: CallbackQuery, state: FSMContext) -> None:
    key = c.data.split(":")[2]
    if key not in SETTING_LABELS:
        await c.answer()
        return
    await c.answer()
    await state.set_state(EditSetting.value)
    await state.update_data(key=key)
    current = await db.get_setting(key, "")
    await c.bot.send_message(
        c.from_user.id,
        f"{SETTING_LABELS[key]}\n\nHozirgi matn:\n{current or '(bo‘sh)'}\n\n"
        "Yangi matnni yuboring (oddiy matn, havolalar ishlaydi). Tozalash uchun «-» yuboring. Bekor: /cancel",
        parse_mode=None,
    )


@router.message(EditSetting.value, F.text)
async def setting_edit_save(m: Message, state: FSMContext) -> None:
    key = (await state.get_data())["key"]
    await state.clear()
    value = "" if m.text.strip() == "-" else m.text
    await db.set_setting(key, value)
    text, kb = await _settings_view()
    await m.answer("✅ Saqlandi.\n\n" + text, reply_markup=kb)


# --------------------------------------------------------------------------- ustozga savolga javob
@router.callback_query(F.data.startswith("tr:"))
async def reply_start(c: CallbackQuery, state: FSMContext) -> None:
    tid = int(c.data.split(":")[1])
    q = await db.get_teacher_question(tid)
    if not q:
        await c.answer("Savol topilmadi", show_alert=True)
        return
    await c.answer()
    await state.set_state(TeacherReply.text)
    await state.update_data(tid=tid)
    await c.bot.send_message(c.from_user.id, f"↩️ #{tid}-savolga javobingizni yuboring (matn, rasm, ovoz...). "
                                             "Bekor qilish: /cancel")


@router.message(TeacherReply.text)
async def reply_send(m: Message, state: FSMContext) -> None:
    tid = (await state.get_data())["tid"]
    await state.clear()
    q = await db.get_teacher_question(tid)
    if not q:
        await m.answer("Savol topilmadi.")
        return
    try:
        await m.bot.send_message(q["user_id"], f"👨‍🏫 <b>Ustoz javobi</b> (#{tid}):")
        await m.bot.copy_message(q["user_id"], m.chat.id, m.message_id)
    except TelegramForbiddenError:
        await db.set_user(q["user_id"], is_blocked=1)
        await m.answer("❌ Foydalanuvchi botni bloklagan, javob yetmadi.")
        return
    await db.answer_teacher_question(tid)
    await m.answer("✅ Javob yuborildi.")
