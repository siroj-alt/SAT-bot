"""Kunlik savol, natijalar, reyting, hisobot, ustozga savol, imtihon sanasi, jadval, ma'lumot."""
import time
from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import auth
import config
import db
import reports
import scoring
import texts
from handlers.quiz import LETTERS, feedback_text
from states import Ask, Exam
from utils import btn, esc, fmt_dt, kb_of, safe_delete, send_with_photo, show, user_link

router = Router()


# --------------------------------------------------------------------------- kunlik savol
async def daily_question() -> dict | None:
    ids = await db.daily_pool_ids()
    if not ids:
        return None
    return await db.get_question(ids[config.today().toordinal() % len(ids)])


async def open_daily(m: Message, state: FSMContext) -> None:
    uid, day = m.from_user.id, config.today().isoformat()
    user = await db.get_user(uid)
    q = await daily_question()
    if q is None:
        await m.answer("🎯 Hozircha kunlik savollar yo'q. Keyinroq qaytib keling!")
        return
    done = await db.get_daily_answer(uid, day)
    if done:
        await m.answer(f"🎯 <b>Kunlik savol</b>\n\nBugungi savolga javob bergansiz {'✅' if done['is_correct'] else '❌'}\n"
                       f"🔥 Streak: <b>{user['streak']}</b> kun\n\nErtaga yangi savol bo'ladi! 😉")
        return
    options = "\n".join(f"<b>{LETTERS[i]})</b> {esc(o)}" for i, o in enumerate(q["options"]))
    text = f"🎯 <b>Kunlik savol</b> · 🔥 Streak: {user['streak']}\n\n{esc(q['text'])}\n\n{options}"
    kb = kb_of([btn(LETTERS[i], f"dq:{q['id']}:{i}") for i in range(len(q["options"]))])
    await send_with_photo(m.bot, uid, text, q["photo_id"], kb)


@router.callback_query(F.data.startswith("dq:"))
async def daily_answer(c: CallbackQuery) -> None:
    _, qid, idx = c.data.split(":")
    uid, today = c.from_user.id, config.today()
    q = await daily_question()
    if q is None or q["id"] != int(qid):
        await c.answer("Bu savol eskirgan. Menyudan yangisini oching.", show_alert=True)
        await safe_delete(c.message)
        return
    correct = int(idx) == q["correct"]
    if not await db.save_daily_answer(uid, today.isoformat(), q["id"], correct):
        await c.answer("Bugun javob bergansiz", show_alert=True)
        return
    user = await db.get_user(uid)
    yesterday = (today - timedelta(days=1)).isoformat()
    streak = user["streak"] + 1 if user["last_daily"] == yesterday else 1
    await db.set_user(uid, streak=streak, last_daily=today.isoformat())
    if not correct:
        await db.add_mistake(uid, q["id"])
    await c.answer()
    await safe_delete(c.message)
    await c.bot.send_message(uid, f"{feedback_text(q, correct)}\n\n🔥 Streak: <b>{streak}</b> kun")


# --------------------------------------------------------------------------- natijalar va hisobot
async def open_results(m: Message, state: FSMContext) -> None:
    uid = m.from_user.id
    summary = await db.user_summary(uid)
    rows = await db.user_attempts(uid, 8)
    if not rows:
        await m.answer("📊 Hali natijalar yo'q. «📝 Testlar» bo'limidan test yeching!")
        return
    lines = ["📊 <b>Natijalarim</b>", ""]
    if summary["n"]:
        lines.append(f"Yechilgan testlar: <b>{summary['n']}</b> · o'rtacha: <b>{round(summary['avgp'])}%</b> · "
                     f"eng yaxshi: <b>{round(summary['bestp'])}%</b>\n")
    lines.append("<b>Oxirgi urinishlar:</b>")
    for r in rows:
        lines.append(f"• {fmt_dt(r['finished_at'])} — {esc(r['title'])}: {r['correct']}/{r['total']} "
                     f"({scoring.percent(r['correct'], r['total'])}%)")
    await m.answer("\n".join(lines), reply_markup=kb_of([btn("📄 Haftalik hisobot", "rep")]))


@router.callback_query(F.data == "rep")
async def report_cb(c: CallbackQuery) -> None:
    text = await reports.build_report(c.from_user.id)
    await c.answer()
    if text is None:
        await c.bot.send_message(c.from_user.id, "📄 Oxirgi 7 kunda yechilgan test yo'q.")
        return
    await c.bot.send_message(c.from_user.id, text + "\n\n<i>Bu xabarni ota-onangizga forward qilishingiz mumkin.</i>")


# --------------------------------------------------------------------------- reyting
PERIODS = {"week": ("Haftalik", 7), "month": ("Oylik", 30), "all": ("Umumiy", None)}


async def _leaderboard_text(uid: int, period: str) -> str:
    title, days = PERIODS[period]
    since = time.time() - days * 86400 if days else 0
    board = await db.leaderboard(since)
    if not board:
        return f"🏆 <b>{title} reyting</b>\n\nHozircha natijalar yo'q."
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"🏆 <b>{title} reyting</b>", "<i>Ball = har bir testdagi eng yaxshi urinishdagi to'g'ri javoblar yig'indisi</i>", ""]
    for i, r in enumerate(board[:10]):
        mark = medals[i] if i < 3 else f"{i + 1}."
        name = esc(r["first_name"] or r["username"] or str(r["id"]))
        me = " 👈" if r["id"] == uid else ""
        lines.append(f"{mark} {name} — <b>{r['pts']}</b>{me}")
    pos = next((i for i, r in enumerate(board) if r["id"] == uid), None)
    if pos is not None and pos >= 10:
        lines += ["…", f"{pos + 1}. Siz — <b>{board[pos]['pts']}</b>"]
    elif pos is None:
        lines += ["", "Siz hali reytingda yo'qsiz — test yeching!"]
    return "\n".join(lines)


def _lb_kb(active: str):
    return kb_of([btn(("• " if k == active else "") + v[0], f"lb:{k}") for k, v in PERIODS.items()])


async def open_rating(m: Message, state: FSMContext) -> None:
    await m.answer(await _leaderboard_text(m.from_user.id, "week"), reply_markup=_lb_kb("week"))


@router.callback_query(F.data.startswith("lb:"))
async def rating_cb(c: CallbackQuery) -> None:
    period = c.data.split(":")[1]
    if period not in PERIODS:
        await c.answer()
        return
    await c.answer()
    await show(c, await _leaderboard_text(c.from_user.id, period), _lb_kb(period))


# --------------------------------------------------------------------------- ustozga savol
async def open_ask(m: Message, state: FSMContext) -> None:
    await state.set_state(Ask.text)
    await m.answer("✉️ Savolingizni yozing (matn, rasm yoki ovozli xabar). Ustoz javob bergach, shu yerda ko'rasiz.\n"
                   "Bekor qilish: /cancel")


@router.message(Ask.text)
async def ask_receive(m: Message, state: FSMContext) -> None:
    await state.clear()
    u = m.from_user
    tid = await db.add_teacher_question(u.id, m.text or m.caption or "[media]")
    header = (f"✉️ <b>Yangi savol #{tid}</b>\n👤 {user_link(u.id, u.full_name)}"
              + (f" (@{esc(u.username)})" if u.username else "") + f"\n🆔 <code>{u.id}</code>")
    for admin_id in auth.all_admin_ids():
        try:
            await m.bot.copy_message(admin_id, m.chat.id, m.message_id)
            await m.bot.send_message(admin_id, header, reply_markup=kb_of([btn("↩️ Javob berish", f"tr:{tid}")]))
        except Exception:  # noqa: BLE001 - admin botni hali ishga tushirmagan bo'lishi mumkin
            pass
    await m.answer("✅ Savolingiz ustozga yuborildi. Javob kelganda shu yerga yuboriladi.")


# --------------------------------------------------------------------------- imtihon sanasi
def _exam_view(u: dict) -> tuple[str, object]:
    lines = ["🗓 <b>Imtihon sanasi</b>", ""]
    left = reports.days_left(u["exam_date"])
    if left is None:
        lines.append("Sana kiritilmagan.")
    else:
        d = datetime.fromisoformat(u["exam_date"]).strftime("%d.%m.%Y")
        lines.append(f"📅 {d} — " + (f"<b>{left}</b> kun qoldi" if left >= 0 else "o'tib ketgan"))
    lines.append(f"🎯 Maqsadli ball: <b>{u['target_score'] or '—'}</b>")
    lines.append(f"🔔 Kunlik eslatma: <b>{'yoqilgan' if u['remind'] else 'o‘chirilgan'}</b>")
    kb = kb_of([btn("📆 Sanani o'zgartirish", "ex:date")], [btn("🎯 Maqsadli ball", "ex:target")],
               [btn("🔕 Eslatmani o'chirish" if u["remind"] else "🔔 Eslatmani yoqish", "ex:remind")])
    return "\n".join(lines), kb


async def open_exam(m: Message, state: FSMContext) -> None:
    text, kb = _exam_view(await db.get_user(m.from_user.id))
    await m.answer(text, reply_markup=kb)


@router.callback_query(F.data == "ex:remind")
async def exam_remind(c: CallbackQuery) -> None:
    u = await db.get_user(c.from_user.id)
    await db.set_user(c.from_user.id, remind=0 if u["remind"] else 1)
    await c.answer("Saqlandi")
    text, kb = _exam_view(await db.get_user(c.from_user.id))
    await show(c, text, kb)


@router.callback_query(F.data == "ex:date")
async def exam_date_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(Exam.date)
    await c.bot.send_message(c.from_user.id, "📆 Imtihon sanasini <b>KK.OO.YYYY</b> ko'rinishida yuboring "
                                             "(masalan: 14.03.2027). Bekor qilish: /cancel")


@router.message(Exam.date, F.text)
async def exam_date_save(m: Message, state: FSMContext) -> None:
    raw = m.text.strip().replace("/", ".").replace("-", ".")
    try:
        d = datetime.strptime(raw, "%d.%m.%Y").date()
    except ValueError:
        await m.answer("❌ Format noto'g'ri. Masalan: 14.03.2027")
        return
    if d < config.today():
        await m.answer("❌ Sana o'tib ketgan. Kelajakdagi sanani kiriting.")
        return
    await state.clear()
    await db.set_user(m.from_user.id, exam_date=d.isoformat())
    text, kb = _exam_view(await db.get_user(m.from_user.id))
    await m.answer("✅ Saqlandi!\n\n" + text, reply_markup=kb)


@router.callback_query(F.data == "ex:target")
async def exam_target_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(Exam.target)
    await c.bot.send_message(c.from_user.id, "🎯 Maqsadli SAT ballingizni yuboring (400 dan 1600 gacha). "
                                             "Bekor qilish: /cancel")


@router.message(Exam.target, F.text)
async def exam_target_save(m: Message, state: FSMContext) -> None:
    raw = m.text.strip()
    if not raw.isdigit() or not 400 <= int(raw) <= 1600:
        await m.answer("❌ 400 dan 1600 gacha son kiriting.")
        return
    await state.clear()
    await db.set_user(m.from_user.id, target_score=int(raw))
    text, kb = _exam_view(await db.get_user(m.from_user.id))
    await m.answer("✅ Saqlandi!\n\n" + text, reply_markup=kb)


# --------------------------------------------------------------------------- jadval va ma'lumot
async def open_schedule(m: Message, state: FSMContext) -> None:
    text = await db.get_setting("schedule", "")
    await m.answer("📅 Dars jadvali\n\n" + (text or "Hozircha jadval kiritilmagan."), parse_mode=None)


async def open_info(m: Message, state: FSMContext) -> None:
    text = await db.get_setting("about", "")
    await m.answer("ℹ️ Ma'lumot\n\n" + (text or "Ma'lumot hali kiritilmagan."), parse_mode=None)
