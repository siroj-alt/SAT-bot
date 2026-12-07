"""Admin: testlar va savollarni boshqarish."""
import asyncio
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import db
import qparser
import texts
from handlers.admin_main import bg_tasks
from handlers.filters import IsAdmin
from handlers.quiz import LETTERS
from qparser import parse_questions
from states import AddQ, AttachFile, EditTest, NewTest, SetKey
from utils import btn, esc, kb_of, mass_send, pager, paginate, show

log = logging.getLogger(__name__)
router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

BACK_TESTS = [btn("⬅️ Testlar", "a:tl:0")]

FORMAT_HELP = (
    "➕ <b>Savol qo'shish</b>\n\n"
    "Savollarni quyidagi formatda yuboring (bir nechta savolni <code>---</code> yoki bo'sh qator bilan ajrating):\n\n"
    "<pre>1. Savol matni\n"
    "A) birinchi variant\n"
    "B) ikkinchi variant\n"
    "C) uchinchi variant\n"
    "D) to'rtinchi variant\n"
    "Javob: B\n"
    "Izoh: nega B to'g'ri (ixtiyoriy)\n"
    "Mavzu: Algebra (ixtiyoriy)</pre>\n\n"
    "🖼 <b>Rasmli savol:</b> rasm yuboring va savol matnini shu formatda <b>izoh (caption)</b> qilib yozing.\n"
    "📄 <b>Ko'p savol:</b> hammasini .txt fayl qilib yuboring (uzun xabar Telegramda bo'linib ketadi).\n\n"
    "Tugatish: /done"
)


# --------------------------------------------------------------------------- ro'yxat va karta
@router.callback_query(F.data.startswith("a:tl:"))
async def tests_list(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await c.answer()
    await _render_tests(c, int(c.data.split(":")[2]))


async def _render_tests(c: CallbackQuery, page: int) -> None:
    tests = await db.list_tests(published_only=False)
    chunk, page, pages = paginate(tests, page, 8)
    rows = [[btn(f"{'✅' if t['published'] else '🚫'} {t['title']} · {t['qcount']}", f"a:t:{t['id']}")] for t in chunk]
    rows.append(pager("a:tl", page, pages))
    rows.append([btn("➕ Yangi test", "a:tn")])
    rows.append([btn("⬅️ Admin panel", "a:home")])
    text = "📝 <b>Testlar</b>\n✅ nashr qilingan · 🚫 qoralama · raqam = savollar soni"
    if not tests:
        text += "\n\nHozircha test yo'q."
    await show(c, text, kb_of(*rows))


async def _card(tid: int) -> tuple[str, object] | None:
    t = await db.get_test(tid)
    if not t:
        return None
    text = (
        f"📝 <b>{esc(t['title'])}</b> (#{t['id']})\n"
        f"Bo'lim: {texts.SECTIONS.get(t['section'], t['section'])}\n"
        f"Mavzu: {esc(t['topic']) or '—'}\n"
        f"Vaqt: {str(t['minutes']) + ' daqiqa' if t['minutes'] else 'cheklanmagan'}\n"
        f"Savollar: <b>{t['qcount']}</b>\n"
        f"Holati: {'✅ nashr qilingan' if t['published'] else '🚫 qoralama (foydalanuvchilarga ko‘rinmaydi)'}\n"
        f"🎯 Kunlik savol manbai: {'ha' if t['daily_pool'] else 'yo‘q'}\n"
        f"📎 Fayl: {'bor' if t['file_id'] else 'yo‘q'} · 🧮 Javoblar kaliti: {'ha' if t['is_key'] else 'yo‘q'}\n"
        f"🔑 Kod: {('<code>' + t['code'] + '</code>') if t['code'] else 'yo‘q'}\n"
        f"👁 Ro'yxatda: {'ko‘rinadi' if t['listed'] else 'yashirin (faqat kod bilan)'}"
    )
    if not t["listed"] and not t["code"]:
        text += "\n⚠️ Yashirin va kodsiz — hech kim bu testni ocha olmaydi."
    i = tid
    kb = kb_of(
        [btn("➕ Savol qo'shish", f"a:tq:{i}"), btn("📋 Savollar", f"a:tql:{i}:0")],
        [btn("🚫 Nashrdan olish" if t["published"] else "✅ Nashr qilish", f"a:tp:{i}")],
        [btn("📎 Fayl", f"a:tf:{i}"), btn("🧮 Javoblar kaliti", f"a:tk:{i}")],
        [btn("🔑 Kod", f"a:kc:t:{i}"), btn("👁 Ro'yxatda ko'rinish", f"a:tv:{i}")],
        [btn("🎯 Kunlik savol manbasi: " + ("o‘chirish" if t["daily_pool"] else "yoqish"), f"a:td:{i}")],
        [btn("✏️ Nomi", f"a:te:{i}:title"), btn("✏️ Mavzu", f"a:te:{i}:topic"), btn("⏱ Vaqt", f"a:te:{i}:minutes")],
        [btn("📊 Statistika", f"a:ts:{i}"), btn("📢 E'lon qilish", f"a:ta:{i}")],
        *([[btn("🔗 Ulashish havolasi", f"sh:{i}")]] if t["listed"] and t["published"] else []),
        [btn("🗑 O'chirish", f"a:tx:{i}")],
        BACK_TESTS,
    )
    return text, kb


@router.callback_query(F.data.regexp(r"^a:t:\d+$"))
async def test_card(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    view = await _card(int(c.data.split(":")[2]))
    await c.answer()
    if view is None:
        await show(c, "Test topilmadi.", kb_of(BACK_TESTS))
        return
    await show(c, *view)


@router.callback_query(F.data.startswith("a:tp:"))
async def toggle_publish(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    if not t["published"] and t["qcount"] == 0:
        await c.answer("Avval savollar qo'shing", show_alert=True)
        return
    await db.update_test(tid, published=0 if t["published"] else 1)
    await c.answer("Saqlandi")
    await show(c, *(await _card(tid)))


@router.callback_query(F.data.startswith("a:td:"))
async def toggle_daily(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await db.update_test(tid, daily_pool=0 if t["daily_pool"] else 1)
    await c.answer("Saqlandi")
    await show(c, *(await _card(tid)))


# --------------------------------------------------------------------------- yangi test
@router.callback_query(F.data == "a:tn")
async def new_test(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await state.set_state(NewTest.title)
    await c.bot.send_message(c.from_user.id, "📝 Yangi test nomini yuboring (masalan: <i>Algebra — 1-mashq</i>).\n"
                                             "Bekor qilish: /cancel")


@router.message(NewTest.title, F.text)
async def nt_title(m: Message, state: FSMContext) -> None:
    await state.update_data(title=m.text.strip()[:100])
    await state.set_state(NewTest.section)
    await m.answer("Bo'limni tanlang:",
                   reply_markup=kb_of(*[[btn(label, f"a:sec:{key}")] for key, label in texts.SECTIONS.items()]))


@router.callback_query(NewTest.section, F.data.startswith("a:sec:"))
async def nt_section(c: CallbackQuery, state: FSMContext) -> None:
    key = c.data.split(":")[2]
    if key not in texts.SECTIONS:
        await c.answer()
        return
    await state.update_data(section=key)
    await state.set_state(NewTest.topic)
    await c.answer()
    await show(c, f"Bo'lim: {texts.SECTIONS[key]}")
    await c.bot.send_message(c.from_user.id, "Mavzuni yuboring (masalan: <i>Algebra</i>, <i>Grammar</i>). "
                                             "Mavzu statistikada \"qiyin mavzular\"ni topish uchun kerak. "
                                             "Kerak bo'lmasa «-» yuboring.")


@router.message(NewTest.topic, F.text)
async def nt_topic(m: Message, state: FSMContext) -> None:
    topic = "" if m.text.strip() == "-" else m.text.strip()[:60]
    await state.update_data(topic=topic)
    await state.set_state(NewTest.minutes)
    await m.answer("Vaqt chegarasi necha daqiqa? Faqat raqam yuboring. <b>0</b> — cheklanmagan.")


@router.message(NewTest.minutes, F.text)
async def nt_minutes(m: Message, state: FSMContext) -> None:
    raw = m.text.strip()
    if not raw.isdigit() or int(raw) > 600:
        await m.answer("❌ 0 dan 600 gacha raqam yuboring.")
        return
    data = await state.get_data()
    await state.clear()
    tid = await db.create_test(data["title"], data["section"], data["topic"], int(raw))
    text, kb = await _card(tid)
    await m.answer("✅ Test yaratildi (hozircha qoralama). Endi savollar qo'shing:\n\n" + text, reply_markup=kb)


# --------------------------------------------------------------------------- tahrirlash
EDIT_PROMPTS = {"title": "yangi nomni", "topic": "yangi mavzuni («-» — mavzusiz)", "minutes": "daqiqani (raqam, 0 — cheklanmagan)"}


@router.callback_query(F.data.startswith("a:te:"))
async def edit_start(c: CallbackQuery, state: FSMContext) -> None:
    _, _, tid, field = c.data.split(":")
    if field not in EDIT_PROMPTS:
        await c.answer()
        return
    await c.answer()
    await state.set_state(EditTest.value)
    await state.update_data(tid=int(tid), field=field)
    await c.bot.send_message(c.from_user.id, f"✏️ {EDIT_PROMPTS[field].capitalize()} yuboring. Bekor qilish: /cancel")


@router.message(EditTest.value, F.text)
async def edit_save(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field, raw = data["field"], m.text.strip()
    if field == "minutes":
        if not raw.isdigit() or int(raw) > 600:
            await m.answer("❌ 0 dan 600 gacha raqam yuboring.")
            return
        value = int(raw)
    elif field == "topic":
        value = "" if raw == "-" else raw[:60]
    else:
        value = raw[:100]
    await state.clear()
    await db.update_test(data["tid"], **{field: value})
    view = await _card(data["tid"])
    await m.answer("✅ Saqlandi.\n\n" + view[0], reply_markup=view[1])


# --------------------------------------------------------------------------- savol qo'shish
@router.callback_query(F.data.startswith("a:tq:"))
async def addq_start(c: CallbackQuery, state: FSMContext) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if t and t["is_key"]:
        await c.answer("Bu kalit testi: savol qo'shib bo'lmaydi. «🧮 Javoblar kaliti» orqali kalitni almashtiring.",
                       show_alert=True)
        return
    await c.answer()
    await state.set_state(AddQ.active)
    await state.update_data(test_id=tid)
    await c.bot.send_message(c.from_user.id, FORMAT_HELP, reply_markup=kb_of([btn("✅ Tugatish", f"a:tqd:{tid}")]))


async def _finish_addq(bot, chat_id: int, state: FSMContext, tid: int) -> None:
    await state.clear()
    view = await _card(tid)
    if view:
        await bot.send_message(chat_id, view[0], reply_markup=view[1])


@router.callback_query(F.data.startswith("a:tqd:"))
async def addq_done_btn(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    await _finish_addq(c.bot, c.from_user.id, state, int(c.data.split(":")[2]))


@router.message(AddQ.active, Command("done"))
async def addq_done_cmd(m: Message, state: FSMContext) -> None:
    tid = (await state.get_data())["test_id"]
    await _finish_addq(m.bot, m.chat.id, state, tid)


async def _ingest(m: Message, state: FSMContext, raw: str, photo_id: str | None = None) -> None:
    tid = (await state.get_data())["test_id"]
    questions, errors = parse_questions(raw)
    added = await db.add_questions(tid, questions, photo_id) if questions else 0
    total = (await db.get_test(tid))["qcount"]
    parts = []
    if added:
        parts.append(f"✅ {added} ta savol qo'shildi. Testda jami: <b>{total}</b>.")
        if photo_id and added > 1:
            parts.append("ℹ️ Rasm faqat birinchi savolga biriktirildi.")
    if errors:
        parts.append("⚠️ O'qilmadi:\n" + "\n".join(f"• {esc(e)}" for e in errors[:10]))
    if not added and not errors:
        parts.append("❌ Savol topilmadi. Formatni tekshiring (/done — tugatish).")
    parts.append("Yana yuborishingiz yoki /done bosishingiz mumkin.")
    await m.answer("\n\n".join(parts), reply_markup=kb_of([btn("✅ Tugatish", f"a:tqd:{tid}")]))


@router.message(AddQ.active, F.document)
async def addq_file(m: Message, state: FSMContext) -> None:
    doc = m.document
    if not (doc.file_name or "").lower().endswith(".txt") or (doc.file_size or 0) > 1_000_000:
        await m.answer("❌ Faqat .txt fayl (1 MB gacha) qabul qilinadi.")
        return
    buf = await m.bot.download(doc)
    await _ingest(m, state, buf.read().decode("utf-8-sig", errors="replace"))


@router.message(AddQ.active, F.photo)
async def addq_photo(m: Message, state: FSMContext) -> None:
    if not m.caption:
        await m.answer("❌ Rasm bilan birga savol matnini izoh (caption) qilib yozing.")
        return
    await _ingest(m, state, m.caption, m.photo[-1].file_id)


@router.message(AddQ.active, F.text)
async def addq_text(m: Message, state: FSMContext) -> None:
    await _ingest(m, state, m.text)


# --------------------------------------------------------------------------- fayl, kalit, ko'rinish
@router.callback_query(F.data.startswith("a:tv:"))
async def toggle_listed(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await db.update_test(tid, listed=0 if t["listed"] else 1)
    await c.answer("Saqlandi")
    await show(c, *(await _card(tid)))


@router.callback_query(F.data.startswith("a:tf:"))
async def file_start(c: CallbackQuery, state: FSMContext) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await c.answer()
    await state.set_state(AttachFile.file)
    await state.update_data(tid=tid)
    rows = [[btn("🗑 Faylni olib tashlash", f"a:tfx:{tid}")]] if t["file_id"] else []
    await c.bot.send_message(
        c.from_user.id,
        "📎 Test faylini yuboring (PDF/hujjat yoki rasm). O'quvchi testni boshlaganda shu fayl yuboriladi.\n"
        "Bekor qilish: /cancel",
        reply_markup=kb_of(*rows),
    )


@router.message(AttachFile.file, F.document | F.photo)
async def file_save(m: Message, state: FSMContext) -> None:
    tid = (await state.get_data())["tid"]
    await state.clear()
    if m.document:
        await db.update_test(tid, file_id=m.document.file_id, file_kind="document")
    else:
        await db.update_test(tid, file_id=m.photo[-1].file_id, file_kind="photo")
    view = await _card(tid)
    await m.answer("✅ Fayl biriktirildi.\n\n" + view[0], reply_markup=view[1])


@router.message(AttachFile.file)
async def file_wrong(m: Message, state: FSMContext) -> None:
    await m.answer("❌ Hujjat (PDF, DOCX...) yoki rasm yuboring. Bekor qilish: /cancel")


@router.callback_query(F.data.startswith("a:tfx:"))
async def file_remove(c: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    tid = int(c.data.split(":")[2])
    await db.update_test(tid, file_id=None, file_kind=None)
    await c.answer("Fayl olib tashlandi")
    view = await _card(tid)
    await c.message.answer(view[0], reply_markup=view[1])


@router.callback_query(F.data.startswith("a:tk:"))
async def key_start(c: CallbackQuery, state: FSMContext) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await c.answer()
    await state.set_state(SetKey.key)
    await state.update_data(tid=tid)
    warn = (f"\n\n⚠️ Testda hozir <b>{t['qcount']}</b> ta savol bor — kalit yuborsangiz, hammasi o'chib, "
            f"kalitdagi savollar bilan almashadi." if t["qcount"] else "")
    await c.bot.send_message(
        c.from_user.id,
        "🧮 <b>Javoblar kaliti</b>\n\nFayldagi (PDF) savollarning to'g'ri javoblarini yuboring. "
        "Bot har biri uchun «N-savol» yaratadi, o'quvchi javoblarini bot tekshiradi.\n\n"
        + qparser.KEY_HELP + warn + "\n\nBekor qilish: /cancel",
    )


@router.message(SetKey.key, F.text)
async def key_save(m: Message, state: FSMContext) -> None:
    try:
        answers = qparser.parse_answer_key(m.text)
    except qparser.AnswerFormatError as e:
        await m.answer(f"❌ {e}\n\n{qparser.KEY_HELP}")
        return
    tid = (await state.get_data())["tid"]
    await state.clear()
    n = await db.set_test_key(tid, answers, qparser.options_for(answers))
    view = await _card(tid)
    t = await db.get_test(tid)
    note = "" if t["file_id"] else "\n📎 Endi «Fayl» tugmasi orqali test faylini biriktiring."
    if not t["published"]:
        note += "\n✅ Tayyor bo'lsa, «Nashr qilish» ni bosing."
    n_open = sum(1 for x in answers if isinstance(x, list))
    kinds = f"{n - n_open} ta A–{chr(64 + qparser.options_for(answers))} variantli" + (f", {n_open} ta son javobli" if n_open else "")
    await m.answer(f"✅ Kalit saqlandi: <b>{n}</b> ta savol ({kinds}).{note}\n\n"
                   + view[0], reply_markup=view[1])


# --------------------------------------------------------------------------- savollar ro'yxati
@router.callback_query(F.data.startswith("a:tql:"))
async def questions_list(c: CallbackQuery) -> None:
    _, _, tid, page = c.data.split(":")
    await c.answer()
    await _render_questions(c, int(tid), int(page))


async def _render_questions(c: CallbackQuery, tid: int, page: int) -> None:
    qs = await db.list_questions(tid)
    if not qs:
        await show(c, "Bu testda hali savol yo'q.", kb_of([btn("⬅️ Test", f"a:t:{tid}")]))
        return
    chunk, page, pages = paginate(qs, page, 5)
    lines = ["📋 <b>Savollar</b>", ""]
    rows = []
    for q in chunk:
        preview = esc(q["text"].replace("\n", " ")[:70])
        right = esc(" | ".join(q["accepted"])) if q["accepted"] else LETTERS[q["correct"]]
        lines.append(f"<b>{q['position']}.</b> {'🖼 ' if q['photo_id'] else ''}{preview} → <b>{right}</b>")
        rows.append([btn(f"🗑 {q['position']}-savolni o'chirish", f"a:qd:{q['id']}:{tid}")])
    rows.append(pager(f"a:tql:{tid}", page, pages))
    rows.append([btn("⬅️ Test", f"a:t:{tid}")])
    await show(c, "\n".join(lines), kb_of(*rows))


@router.callback_query(F.data.startswith("a:qd:"))
async def question_delete(c: CallbackQuery) -> None:
    _, _, qid, tid = c.data.split(":")
    t = await db.get_test(int(tid))
    if t and t["is_key"]:
        await c.answer("Kalit testida savolni o'chirib bo'lmaydi. Kalitni qayta yuklang.", show_alert=True)
        return
    await db.delete_question(int(qid))
    await c.answer("O'chirildi")
    await _render_questions(c, int(tid), 0)


# --------------------------------------------------------------------------- statistika, e'lon, o'chirish
@router.callback_query(F.data.startswith("a:ts:"))
async def test_stats(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    st = await db.test_stats(tid)
    s = st["summary"]
    lines = [f"📊 <b>{esc(t['title'])}</b>", ""]
    if not s["n"]:
        lines.append("Hali hech kim bu testni yakunlamagan.")
    else:
        lines.append(f"Urinishlar: <b>{s['n']}</b> · foydalanuvchilar: <b>{s['users']}</b> · "
                     f"o'rtacha: <b>{round(s['avgp'])}%</b>")
        answered = sorted((q for q in st["questions"] if q["n"]), key=lambda q: q["ok"] / q["n"])
        if answered:
            lines += ["", "⚠️ <b>Eng qiyin savollar</b> (to'g'ri javoblar ulushi):"]
            lines += [f"• {q['position']}-savol — {round(100 * q['ok'] / q['n'])}% ({q['n']} javob)" for q in answered[:8]]
    await c.answer()
    await show(c, "\n".join(lines), kb_of([btn("⬅️ Test", f"a:t:{tid}")]))


@router.callback_query(F.data.startswith("a:ta:"))
async def announce_ask(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t or not t["published"]:
        await c.answer("Avval testni nashr qiling", show_alert=True)
        return
    n = await db.count_users(active_only=True)
    await c.answer()
    await show(c, f"📢 «{esc(t['title'])}» testi haqida <b>{n}</b> ta foydalanuvchiga xabar yuboraymi?",
               kb_of([btn("✅ Yuborish", f"a:tay:{tid}"), btn("↩️ Yo'q", f"a:t:{tid}")]))


@router.callback_query(F.data.startswith("a:tay:"))
async def announce_send(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    t = await db.get_test(tid)
    if not t:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await c.answer("Yuborish boshlandi")
    await show(c, "⏳ E'lon yuborilmoqda...")
    text = (f"🆕 <b>Yangi test!</b>\n\n📝 {esc(t['title'])}\n{texts.SECTIONS.get(t['section'], '')}\n"
            f"Savollar: {t['qcount']} ta")
    kb = kb_of([btn("▶️ Ochish", f"ts:{tid}")])

    async def run() -> None:
        async def send(uid: int) -> None:
            await c.bot.send_message(uid, text, reply_markup=kb)

        ok, fail = await mass_send(c.bot, await db.all_user_ids(), send)
        await c.bot.send_message(c.from_user.id, f"✅ E'lon yuborildi: {ok} ta yetdi, {fail} ta yetmadi.")

    task = asyncio.create_task(run())
    bg_tasks.add(task)
    task.add_done_callback(bg_tasks.discard)


@router.callback_query(F.data.startswith("a:tx:"))
async def delete_ask(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[2])
    await c.answer()
    await show(c, "🗑 Testni o'chirasizmi? <b>Savollar, foydalanuvchilarning shu test bo'yicha natijalari va "
                  "xatolar daftaridagi yozuvlar ham o'chadi.</b> Bu amalni qaytarib bo'lmaydi.",
               kb_of([btn("✅ Ha, o'chirish", f"a:txy:{tid}"), btn("↩️ Yo'q", f"a:t:{tid}")]))


@router.callback_query(F.data.startswith("a:txy:"))
async def delete_do(c: CallbackQuery) -> None:
    await db.delete_test(int(c.data.split(":")[2]))
    await c.answer("O'chirildi")
    await _render_tests(c, 0)
