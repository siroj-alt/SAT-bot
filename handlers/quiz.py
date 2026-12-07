"""Testlar: ro'yxat, yechish (taymer bilan), natija, xatolarni ko'rish, xatolar daftari bo'yicha mashq."""
import random
import time
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message

import db
import qparser
import scoring
import texts
from utils import btn, esc, fmt_clock, fmt_dur, kb_of, pager, paginate, safe_delete, send_with_photo, show

router = Router()
LETTERS = "ABCDE"
MISTAKE_BATCH = 10
MISTAKES_TITLE = "❌ Xatolar ustida ishlash"


# --------------------------------------------------------------------------- ro'yxat
def _sections_kb():
    return kb_of(*[[btn(label, f"tl:{key}:0")] for key, label in texts.SECTIONS.items()])


async def open_menu(m: Message, state: FSMContext) -> None:
    await m.answer("📝 <b>Testlar</b>\nBo'limni tanlang:", reply_markup=_sections_kb())


@router.callback_query(F.data == "tmenu")
async def back_to_sections(c: CallbackQuery) -> None:
    await c.answer()
    await show(c, "📝 <b>Testlar</b>\nBo'limni tanlang:", _sections_kb())


@router.callback_query(F.data.startswith("tl:"))
async def tests_list(c: CallbackQuery) -> None:
    _, section, page = c.data.split(":")
    tests = [t for t in await db.list_tests(section=section) if t["qcount"] > 0]
    back = [btn("⬅️ Bo'limlar", "tmenu")]
    await c.answer()
    if not tests:
        await show(c, f"{texts.SECTIONS.get(section, '')}\n\nHozircha testlar yo'q.", kb_of(back))
        return
    best = await db.best_percent_by_test(c.from_user.id)
    chunk, page, pages = paginate(tests, int(page), 8)
    rows = []
    for t in chunk:
        mark = f"✅{best[t['id']]}% " if t["id"] in best else ""
        rows.append([btn(f"{mark}{t['title']} · {t['qcount']} savol", f"ts:{t['id']}")])
    rows.append(pager(f"tl:{section}", page, pages))
    rows.append(back)
    await show(c, f"{texts.SECTIONS.get(section, '')} — testni tanlang:", kb_of(*rows))


async def _card(test: dict, uid: int) -> tuple[str, object]:
    best = (await db.best_percent_by_test(uid)).get(test["id"])
    lines = [f"📝 <b>{esc(test['title'])}</b>", f"Bo'lim: {texts.SECTIONS.get(test['section'], '')}"]
    if test["topic"]:
        lines.append(f"Mavzu: {esc(test['topic'])}")
    lines.append(f"Savollar: {test['qcount']} ta")
    lines.append(f"⏰ Vaqt: {test['minutes']} daqiqa" if test["minutes"] else "⏰ Vaqt: cheklanmagan")
    if test["file_id"]:
        lines.append("📎 Test fayli bilan (boshlaganingizda yuboriladi)")
    if best is not None:
        lines.append(f"🏅 Sizning eng yaxshi natijangiz: {best}%")
    rows = [[btn("▶️ Boshlash", f"tb:{test['id']}")]]
    if test["listed"]:  # faqat kod bilan ochiladigan testni ulashish havolasi bilan tarqatib bo'lmaydi
        rows.append([btn("📤 Ulashish", f"sh:{test['id']}")])
    rows.append([btn("⬅️ Orqaga", f"tl:{test['section']}:0")])
    return "\n".join(lines), kb_of(*rows)


@router.callback_query(F.data.startswith("ts:"))
async def test_card(c: CallbackQuery) -> None:
    test = await db.get_test(int(c.data.split(":")[1]))
    if not test or not test["published"]:
        await c.answer("Test topilmadi", show_alert=True)
        return
    await c.answer()
    text, kb = await _card(test, c.from_user.id)
    await show(c, text, kb)


async def open_shared(bot: Bot, uid: int, tid: int, via_code: bool = False) -> None:
    """Havola yoki kod orqali kelgan foydalanuvchiga test kartasini yuboradi."""
    test = await db.get_test(tid)
    if (not test or not test["published"] or not test["qcount"]
            or (not test["listed"] and not via_code)):
        await bot.send_message(uid, "😕 Bu test topilmadi yoki hozir mavjud emas.")
        return
    text, kb = await _card(test, uid)
    await bot.send_message(uid, text, reply_markup=kb)


@router.callback_query(F.data.startswith("sh:"))
async def share_test(c: CallbackQuery) -> None:
    test = await db.get_test(int(c.data.split(":")[1]))
    if not test or not test["published"] or not test["listed"]:
        await c.answer("Bu testni ulashib bo'lmaydi", show_alert=True)
        return
    me = await c.bot.get_me()
    link = f"https://t.me/{me.username}?start=test_{test['id']}"
    msg = f"📝 {test['title']} — {me.first_name} botida test yeching!"
    share_url = f"https://t.me/share/url?url={quote(link)}&text={quote(msg)}"
    await c.answer()
    await c.bot.send_message(
        c.from_user.id,
        f"📤 <b>{esc(test['title'])}</b> havolasi:\n\n{link}\n\nDo'stlaringizga yuboring.",
        reply_markup=kb_of([InlineKeyboardButton(text="📤 Telegramda yuborish", url=share_url)]),
    )


async def send_test_file(bot: Bot, uid: int, test: dict) -> None:
    if not test["file_id"]:
        return
    protect = (await db.get_setting("protect_all", "0")) == "1"
    caption = f"📎 <b>{esc(test['title'])}</b>"
    if test["file_kind"] == "photo":
        await bot.send_photo(uid, test["file_id"], caption=caption, protect_content=protect)
    else:
        await bot.send_document(uid, test["file_id"], caption=caption, protect_content=protect)


@router.callback_query(F.data.startswith("tf:"))
async def resend_file(c: CallbackQuery) -> None:
    test = await db.get_test(int(c.data.split(":")[1]))
    if not test or not test["published"] or not test["file_id"]:
        await c.answer("Fayl topilmadi", show_alert=True)
        return
    await c.answer()
    await send_test_file(c.bot, c.from_user.id, test)


# --------------------------------------------------------------------------- boshlash
async def _expire_if_needed(bot: Bot, att: dict) -> bool:
    if att["deadline"] and time.time() > att["deadline"] + 3:
        await finish_and_show(bot, att["id"], timeout=True)
        return True
    return False


async def _blocked_by_active(c: CallbackQuery, then: str) -> bool:
    """Tugallanmagan urinish bo'lsa, davom ettirish/bekor qilishni so'raydi."""
    active = await db.get_active_attempt(c.from_user.id)
    if active and await _expire_if_needed(c.bot, active):
        active = None
    if not active:
        return False
    await c.answer()
    await show(
        c,
        "⚠️ Sizda tugallanmagan test bor.\nDavom ettirasizmi yoki bekor qilib, yangisini boshlaymizmi?",
        kb_of([btn("▶️ Davom etish", f"tc:{active['id']}")],
              [btn("🗑 Bekor qilib, yangisini boshlash", f"tx:{active['id']}:{then}")]),
    )
    return True


@router.callback_query(F.data.startswith("tb:"))
async def begin_test(c: CallbackQuery) -> None:
    tid = int(c.data.split(":")[1])
    test = await db.get_test(tid)
    if not test or not test["published"]:
        await c.answer("Test mavjud emas", show_alert=True)
        return
    if await _blocked_by_active(c, f"t{tid}"):
        return
    await _launch_test(c, test)


async def _launch_test(c: CallbackQuery, test: dict) -> None:
    qs = await db.list_questions(test["id"])
    if not qs:
        await c.answer("Testda savollar yo'q", show_alert=True)
        return
    aid = await db.create_attempt(c.from_user.id, test["id"], "test", [q["id"] for q in qs], test["minutes"])
    await c.answer()
    await safe_delete(c.message)
    info = f"🚀 <b>{esc(test['title'])}</b> boshlandi!\nSavollar: {len(qs)} ta"
    if test["minutes"]:
        info += f"\n⏰ Vaqt: {test['minutes']} daqiqa"
    if test["is_key"]:
        info += ("\n\n✍️ Javoblarni tugmalar bilan belgilang yoki hammasini bitta xabarda yuboring.\n"
                 + qparser.USER_HELP)
    await c.bot.send_message(c.from_user.id, info)
    await send_test_file(c.bot, c.from_user.id, test)
    await send_question(c.bot, await db.get_attempt(aid))


@router.callback_query(F.data.startswith("tx:"))
async def cancel_and_restart(c: CallbackQuery) -> None:
    _, aid, then = c.data.split(":")
    att = await db.get_attempt(int(aid))
    if att and att["user_id"] == c.from_user.id and not att["finished_at"]:
        await db.delete_attempt(att["id"])
    if then == "m":
        await _launch_mistakes(c)
        return
    test = await db.get_test(int(then[1:]))
    if test and test["published"]:
        await _launch_test(c, test)
    else:
        await c.answer("Test mavjud emas", show_alert=True)


@router.callback_query(F.data.startswith("tc:"))
async def continue_attempt(c: CallbackQuery) -> None:
    att = await db.get_attempt(int(c.data.split(":")[1]))
    if not att or att["user_id"] != c.from_user.id or att["finished_at"]:
        await c.answer("Bu test yakunlangan", show_alert=True)
        await safe_delete(c.message)
        return
    if await _expire_if_needed(c.bot, att):
        await c.answer("⏰ Vaqt tugagan edi", show_alert=True)
        return
    await c.answer()
    await safe_delete(c.message)
    await send_question(c.bot, att)


# --------------------------------------------------------------------------- savol berish
async def send_question(bot: Bot, att: dict) -> None:
    qids, cur = att["question_ids"], att["current"]
    if cur >= len(qids):
        await finish_and_show(bot, att["id"])
        return
    q = await db.get_question(qids[cur])
    if q is None:  # admin savolni o'chirib yuborgan
        await db.set_attempt_progress(att["id"], cur + 1)
        att["current"] = cur + 1
        await send_question(bot, att)
        return

    test = None
    if att["test_id"]:
        test = await db.get_test(att["test_id"])
        title = test["title"] if test else "Test"
    else:
        title = MISTAKES_TITLE
    head = f"<b>{esc(title)}</b> · {cur + 1}/{len(qids)}"
    if qids.index(q["id"]) < cur:
        head += " 🔁"
    if att["deadline"]:
        head += f"\n⏰ Tugash vaqti: <b>{fmt_clock(att['deadline'])}</b>"
    if test and test["is_key"]:  # variantlar faylda; botda faqat harflar yoki son javob
        if q["accepted"]:
            text = (f"{head}\n\n<b>{esc(q['text'])}</b>\n🔢 Javobni son bilan yozing "
                    f"(masalan: <code>12</code>, <code>3/4</code> yoki <code>0.75</code>)")
        else:
            text = f"{head}\n\n<b>{esc(q['text'])}</b>\nJavobni tanlang 👇"
        if cur == 0:
            text += "\n\n✍️ Yoki hamma javoblarni bitta xabarda yuboring: <code>1A 2B 3=12...</code>"
    else:
        options = "\n".join(f"<b>{LETTERS[i]})</b> {esc(o)}" for i, o in enumerate(q["options"]))
        text = f"{head}\n\n{esc(q['text'])}\n\n{options}"

    aid = att["id"]
    answers = [btn(LETTERS[i], f"ans:{aid}:{q['id']}:{i}") for i in range(len(q["options"]))]
    extra = []
    if qids.count(q["id"]) == 1 and cur < len(qids) - 1:
        extra.append(btn("⏭ O'tkazish", f"sk:{aid}:{q['id']}"))
    if test and test["file_id"]:
        extra.append(btn("📎 Fayl", f"tf:{test['id']}"))
    extra.append(btn("🏁 Yakunlash", f"fin:{aid}"))
    await send_with_photo(bot, att["user_id"], text, q["photo_id"], kb_of(answers, extra))


async def _live_attempt(c: CallbackQuery, aid: int, qid: int) -> dict | None:
    """Tugmani bosgan foydalanuvchining joriy savoli ekanini tekshiradi."""
    att = await db.get_attempt(aid)
    if not att or att["user_id"] != c.from_user.id or att["finished_at"]:
        await c.answer("Bu test allaqachon yakunlangan", show_alert=True)
        await safe_delete(c.message)
        return None
    if await _expire_if_needed(c.bot, att):
        await c.answer("⏰ Vaqt tugadi!", show_alert=True)
        await safe_delete(c.message)
        return None
    qids = att["question_ids"]
    if att["current"] >= len(qids) or qids[att["current"]] != qid:
        await c.answer("Bu savol allaqachon o'tgan")
        await safe_delete(c.message)
        return None
    return att


def feedback_text(q: dict, correct: bool) -> str:
    if correct:
        s = "✅ <b>To'g'ri!</b>"
    else:
        right = q["correct"]
        s = f"❌ <b>Noto'g'ri.</b> To'g'ri javob: <b>{LETTERS[right]}) {esc(q['options'][right])}</b>"
    if q["explanation"]:
        s += f"\n\n💡 {esc(q['explanation'])}"
    return s


@router.callback_query(F.data.startswith("ans:"))
async def on_answer(c: CallbackQuery) -> None:
    _, aid, qid, idx = c.data.split(":")
    att = await _live_attempt(c, int(aid), int(qid))
    if not att:
        return
    q = await db.get_question(int(qid))
    chosen = int(idx)
    correct = q is not None and chosen == q["correct"]
    if q is None or not await db.record_answer(att["id"], q["id"], chosen, correct, att["user_id"]):
        await c.answer()
        return
    await db.set_attempt_progress(att["id"], att["current"] + 1)
    att["current"] += 1
    await c.answer()
    await safe_delete(c.message)
    if att["kind"] == "mistakes":  # mashq rejimi: darhol izoh ko'rsatiladi
        await c.bot.send_message(att["user_id"], feedback_text(q, correct),
                                 reply_markup=kb_of([btn("➡️ Keyingi", f"nx:{att['id']}")]))
    else:
        await send_question(c.bot, att)


@router.callback_query(F.data.startswith("nx:"))
async def on_next(c: CallbackQuery) -> None:
    att = await db.get_attempt(int(c.data.split(":")[1]))
    await c.answer()
    await safe_delete(c.message)
    if att and att["user_id"] == c.from_user.id and not att["finished_at"]:
        await send_question(c.bot, att)


@router.callback_query(F.data.startswith("sk:"))
async def on_skip(c: CallbackQuery) -> None:
    _, aid, qid = c.data.split(":")
    att = await _live_attempt(c, int(aid), int(qid))
    if not att:
        return
    qids = att["question_ids"] + [int(qid)]
    await db.set_attempt_progress(att["id"], att["current"] + 1, qids)
    att["question_ids"], att["current"] = qids, att["current"] + 1
    await c.answer("O'tkazildi — oxirida yana qaytadi")
    await safe_delete(c.message)
    await send_question(c.bot, att)


@router.callback_query(F.data.startswith("fin:"))
async def on_finish_ask(c: CallbackQuery) -> None:
    aid = int(c.data.split(":")[1])
    await c.answer()
    await c.bot.send_message(
        c.from_user.id, "🏁 Testni hozir yakunlaysizmi? Javob berilmagan savollar xato hisoblanadi.",
        reply_markup=kb_of([btn("✅ Ha, yakunlash", f"fy:{aid}"), btn("↩️ Davom etish", "fc")]),
    )


@router.callback_query(F.data == "fc")
async def on_finish_cancel(c: CallbackQuery) -> None:
    await c.answer()
    await safe_delete(c.message)


@router.callback_query(F.data.startswith("fy:"))
async def on_finish_yes(c: CallbackQuery) -> None:
    att = await db.get_attempt(int(c.data.split(":")[1]))
    await c.answer()
    await safe_delete(c.message)
    if att and att["user_id"] == c.from_user.id and not att["finished_at"]:
        await finish_and_show(c.bot, att["id"])


# --------------------------------------------------------------------------- natija
async def finish_and_show(bot: Bot, att_id: int, timeout: bool = False) -> None:
    att = await db.finish_attempt(att_id)
    if not att:
        return
    test = await db.get_test(att["test_id"]) if att["test_id"] else None
    title = test["title"] if test else MISTAKES_TITLE
    total, correct = att["total"], att["correct"]
    lines = [f"🏁 <b>{esc(title)}</b> — natija"]
    if timeout:
        lines.append("⏰ Vaqt tugadi, test avtomatik yakunlandi.")
    lines.append(f"✅ To'g'ri: <b>{correct}/{total}</b> ({scoring.percent(correct, total)}%)")
    if test:
        est, label = scoring.estimate(test["section"], correct, total)
        if est is not None:
            lines.append(f"📈 Taxminiy SAT bali: <b>~{est}</b> ({label} shkala)")
    lines.append(f"⏱ Sarflangan vaqt: {fmt_dur(att['finished_at'] - att['started_at'])}")
    rows = []
    if correct < total:
        rows.append([btn("❌ Xatolarni ko'rish", f"rv:{att['id']}")])
    if test:
        rows.append([btn("🏆 Reyting", "lb:week"), btn("📝 Boshqa testlar", f"tl:{test['section']}:0")])
    try:
        await bot.send_message(att["user_id"], "\n".join(lines), reply_markup=kb_of(*rows))
    except TelegramForbiddenError:
        await db.set_user(att["user_id"], is_blocked=1)


@router.callback_query(F.data.startswith("rv:"))
async def review(c: CallbackQuery) -> None:
    att = await db.get_attempt(int(c.data.split(":")[1]))
    if not att or att["user_id"] != c.from_user.id or not att["finished_at"]:
        await c.answer("Natija topilmadi", show_alert=True)
        return
    await c.answer()
    qids = list(dict.fromkeys(att["question_ids"]))
    questions = await db.get_questions(qids)
    given = await db.attempt_answers(att["id"])
    texts = await db.attempt_answer_texts(att["id"])
    test = await db.get_test(att["test_id"]) if att["test_id"] else None
    keyed = bool(test and test["is_key"])
    blocks = []
    for n, qid in enumerate(qids, 1):
        q = questions.get(qid)
        if not q or given.get(qid) == q["correct"] and not q["accepted"]:
            continue
        if q["accepted"]:  # son javobli savol
            if qid in texts and qparser.is_correct_text(texts[qid], q["accepted"]):
                continue
            mine = esc(texts[qid]) if qid in texts else "—"
            blocks.append(f"<b>{n}-savol:</b> sizniki {mine} · to'g'ri <b>{esc(' yoki '.join(q['accepted']))}</b>")
            continue
        chosen = given.get(qid)
        if keyed:
            mine = LETTERS[chosen] if chosen is not None else "—"
            blocks.append(f"<b>{n}-savol:</b> sizniki {mine} · to'g'ri <b>{LETTERS[q['correct']]}</b>")
            continue
        mine = f"{LETTERS[chosen]}) {esc(q['options'][chosen])}" if chosen is not None else "javob berilmagan"
        right = f"{LETTERS[q['correct']]}) {esc(q['options'][q['correct']])}"
        body = esc(q["text"])
        if q["photo_id"]:
            body = "🖼 (rasmli savol)\n" + body
        block = f"<b>{n}.</b> {body}\n❌ Sizniki: {mine}\n✅ To'g'ri: <b>{right}</b>"
        if q["explanation"]:
            block += f"\n💡 {esc(q['explanation'])}"
        blocks.append(block)
    if not blocks:
        await c.bot.send_message(c.from_user.id, "🎉 Xato yo'q!")
        return
    sep = "\n" if keyed else "\n\n"
    chunk, size = [], 0
    for block in blocks:
        if chunk and size + len(block) > 3800:
            await c.bot.send_message(c.from_user.id, sep.join(chunk))
            chunk, size = [], 0
        chunk.append(block)
        size += len(block) + 2
    if chunk:
        await c.bot.send_message(c.from_user.id, sep.join(chunk))


# --------------------------------------------------------------------------- xatolar daftari
async def open_mistakes(m: Message, state: FSMContext) -> None:
    n = await db.count_mistakes(m.from_user.id)
    if not n:
        await m.answer("🎉 Xatolar daftaringiz bo'sh. Testlar yechganingizda xato qilgan savollaringiz shu yerga "
                       "tushadi, keyin ularni qayta ishlab chiqishingiz mumkin.")
        return
    await m.answer(
        f"❌ <b>Xatolar daftari</b>\n\nTo'plangan xatolar: <b>{n}</b> ta.\n"
        f"Mashqda har savoldan keyin izoh ko'rsatiladi. To'g'ri javob bergan savolingiz daftardan chiqadi.",
        reply_markup=kb_of([btn(f"▶️ Mashq boshlash (max {MISTAKE_BATCH} ta)", "mp:start")],
                           [btn("🗑 Daftarni tozalash", "mp:clear")]),
    )


@router.callback_query(F.data == "mp:start")
async def mistakes_start(c: CallbackQuery) -> None:
    if await _blocked_by_active(c, "m"):
        return
    await _launch_mistakes(c)


async def _launch_mistakes(c: CallbackQuery) -> None:
    ids = await db.list_mistake_ids(c.from_user.id)
    if not ids:
        await c.answer("Xatolar daftari bo'sh", show_alert=True)
        return
    random.shuffle(ids)
    ids = ids[:MISTAKE_BATCH]
    aid = await db.create_attempt(c.from_user.id, None, "mistakes", ids)
    await c.answer()
    await safe_delete(c.message)
    await c.bot.send_message(c.from_user.id, f"🚀 <b>{MISTAKES_TITLE}</b>\nSavollar: {len(ids)} ta")
    await send_question(c.bot, await db.get_attempt(aid))


@router.callback_query(F.data == "mp:clear")
async def mistakes_clear(c: CallbackQuery) -> None:
    await db.clear_mistakes(c.from_user.id)
    await c.answer("Daftar tozalandi")
    await show(c, "🗑 Xatolar daftari tozalandi.")


# --------------------------------------------------------------------------- javoblarni matn bilan yuborish
_pending: dict[int, tuple[int, dict[int, "qparser.UserAnswer"]]] = {}  # user_id -> (urinish, tasdiqlanmagan javoblar)


async def _record(att: dict, q: dict, ans) -> bool:
    """Bitta javobni tekshirib saqlaydi. ans: variant indeksi (int) yoki son matni (str)."""
    if q["accepted"]:
        return await db.record_answer(att["id"], q["id"], -1, qparser.is_correct_text(ans, q["accepted"]),
                                      att["user_id"], text=ans)
    return await db.record_answer(att["id"], q["id"], ans, ans == q["correct"], att["user_id"])


async def _grade_text(bot: Bot, att: dict, parsed: dict[int, "qparser.UserAnswer"]) -> None:
    qids = list(dict.fromkeys(att["question_ids"]))
    questions = await db.get_questions(qids)
    for pos, ans in parsed.items():
        q = questions.get(qids[pos])
        if q and (isinstance(ans, str) or ans < len(q["options"])):
            await _record(att, q, ans)
    await finish_and_show(bot, att["id"])


async def _answer_current_open(m: Message, att: dict, raw: str) -> bool:
    """Tugmalar bilan yechayotganda son javobli savolga faqat javobni yozish (masalan «12» yoki «3/4»)."""
    if len(raw.split()) != 1 or qparser.normalize_number(raw) is None:
        return False
    qids = att["question_ids"]
    if att["current"] >= len(qids):
        return False
    q = await db.get_question(qids[att["current"]])
    if not q or not q["accepted"]:
        return False
    value = qparser.normalize_number(raw)
    if not await _record(att, q, value):
        return True
    await db.set_attempt_progress(att["id"], att["current"] + 1)
    att["current"] += 1
    await send_question(m.bot, att)
    return True


async def handle_text_answers(m: Message, raw: str) -> bool:
    """Foydalanuvchi kalitli testni yechayotgan bo'lsa, matnni javoblar sifatida tekshiradi.

    Matn javob sifatida ishlangan bo'lsa True (xato xabari ham ishlov hisoblanadi), kalitli test yo'q bo'lsa False.
    """
    uid = m.from_user.id
    att = await db.get_active_attempt(uid)
    test = await db.get_test(att["test_id"]) if att and att["test_id"] else None
    if not att or not test or not test["is_key"]:
        return False
    if await _expire_if_needed(m.bot, att):
        return True
    if await _answer_current_open(m, att, raw):
        return True
    qids = list(dict.fromkeys(att["question_ids"]))
    questions = await db.get_questions(qids)
    open_pos = {i for i, qid in enumerate(qids) if questions.get(qid) and questions[qid]["accepted"]}
    try:
        parsed = qparser.parse_user_answers(raw, len(qids), open_pos)
    except qparser.AnswerFormatError as e:
        await m.answer(f"❌ {e}\n\n{qparser.USER_HELP}")
        return True
    for pos, ans in parsed.items():
        if isinstance(ans, int):
            nopts = len(questions[qids[pos]]["options"])
            if ans >= nopts:
                await m.answer(f"❌ {pos + 1}-savolda faqat {LETTERS[0]}–{LETTERS[nopts - 1]} variantlari bor.")
                return True
    given = await db.attempt_answers(att["id"])
    answered = {i for i, qid in enumerate(qids) if qid in given} | set(parsed)
    missing = len(qids) - len(answered)
    if missing:
        _pending[uid] = (att["id"], parsed)
        await m.answer(
            f"📝 {len(parsed)} ta javob qabul qilindi, testda {len(qids)} ta savol bor. "
            f"Javobsiz {missing} ta savol xato hisoblanadi.\n\nTekshiraymi?",
            reply_markup=kb_of([btn("✅ Tekshirish", "ta:ok"), btn("✏️ Qayta yuborish", "ta:no")]),
        )
        return True
    await _grade_text(m.bot, att, parsed)
    return True


@router.callback_query(F.data == "ta:ok")
async def text_answers_ok(c: CallbackQuery) -> None:
    pend = _pending.pop(c.from_user.id, None)
    await c.answer()
    await safe_delete(c.message)
    att = await db.get_attempt(pend[0]) if pend else None
    if not att or att["user_id"] != c.from_user.id or att["finished_at"]:
        await c.bot.send_message(c.from_user.id, "Bu so'rov eskirgan. Javoblarni qayta yuboring.")
        return
    if await _expire_if_needed(c.bot, att):
        return
    await _grade_text(c.bot, att, pend[1])


@router.callback_query(F.data == "ta:no")
async def text_answers_no(c: CallbackQuery) -> None:
    _pending.pop(c.from_user.id, None)
    await c.answer()
    await safe_delete(c.message)
    await c.bot.send_message(c.from_user.id, "✏️ Javoblarni qayta yuboring yoki tugmalar bilan davom eting.")
