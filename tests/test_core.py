import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import codes  # noqa: E402
import db  # noqa: E402
import qparser  # noqa: E402
import scoring  # noqa: E402
from qparser import parse_questions  # noqa: E402

SAMPLE = """
1. What is 2+2?
A) 3
B) 4
C) 5
D) 6
Javob: B
Izoh: 2+2=4
Mavzu: Arifmetika

---
Choose the correct form:
She ___ to school.
A. go
B. goes
C. going
D. gone
Answer: B
Izoh: Singular subject
takes -es.

2) Third question
a) one
b) two
Javob: 1

Fourth, no answer given
A) x
B) y
"""


def run(coro):
    return asyncio.run(coro)


def test_parser_basic():
    qs, errs = parse_questions(SAMPLE)
    assert len(qs) == 3
    assert qs[0]["text"] == "What is 2+2?"
    assert qs[0]["options"] == ["3", "4", "5", "6"]
    assert qs[0]["correct"] == 1
    assert qs[0]["explanation"] == "2+2=4"
    assert qs[0]["topic"] == "Arifmetika"
    assert qs[1]["text"] == "Choose the correct form:\nShe ___ to school."
    assert qs[1]["correct"] == 1
    assert qs[1]["explanation"] == "Singular subject\ntakes -es."
    assert qs[2]["correct"] == 0 and qs[2]["text"] == "Third question"
    assert len(errs) == 1 and "javob" in errs[0]


def test_parser_without_separators():
    raw = "Q one\nA) a\nB) b\nJavob: A\n\nQ two\nA) a\nB) b\nC) c\nJavob: C\n"
    qs, errs = parse_questions(raw)
    assert not errs and [q["correct"] for q in qs] == [0, 2]


def test_parser_errors():
    qs, errs = parse_questions("Faqat matn\nA) bitta\nJavob: A")
    assert not qs and "2 ta variant" in errs[0]
    qs, errs = parse_questions("Savol\nA) a\nB) b\nJavob: D")
    assert not qs and "ichida yo'q" in errs[0]
    assert parse_questions("") == ([], [])


def test_scoring():
    assert scoring.percent(7, 10) == 70 and scoring.percent(0, 0) == 0
    assert scoring.estimate("math", 10, 10) == (800, "200–800")
    assert scoring.estimate("full", 0, 10) == (400, "400–1600")
    assert scoring.estimate("rw", 5, 10) == (500, "200–800")


def test_db_flow(tmp_path):
    async def go():
        db.init(str(tmp_path / "t.db"))
        await db.upsert_user(1, "Ali", "ali")
        await db.upsert_user(2, "Vali", None)
        tid = await db.create_test("Algebra 1", "math", "Algebra", 10)
        qs, _ = parse_questions(SAMPLE)
        assert await db.add_questions(tid, qs[:2], photo_id="PH") == 2
        lst = await db.list_questions(tid)
        assert lst[0]["photo_id"] == "PH" and lst[1]["photo_id"] is None and lst[0]["position"] == 1
        await db.update_test(tid, published=1, daily_pool=1)
        assert (await db.list_tests("math"))[0]["qcount"] == 2
        assert await db.list_tests("rw") == []

        qids = [q["id"] for q in lst]
        aid = await db.create_attempt(1, tid, "test", qids, 10)
        att = await db.get_attempt(aid)
        assert att["deadline"] and (await db.get_active_attempt(1))["id"] == aid
        assert await db.record_answer(aid, qids[0], 1, True, 1) is True
        assert await db.record_answer(aid, qids[0], 0, False, 1) is False  # ikkinchi marta yo'q
        assert await db.record_answer(aid, qids[1], 0, False, 1) is True
        assert await db.list_mistake_ids(1) == [qids[1]]
        done = await db.finish_attempt(aid)
        assert done["correct"] == 1 and done["total"] == 2 and done["finished_at"]
        assert await db.finish_attempt(aid) is None
        assert await db.get_active_attempt(1) is None
        assert (await db.best_percent_by_test(1)) == {tid: 50}

        # xato to'g'rilansa daftardan chiqadi
        aid2 = await db.create_attempt(1, None, "mistakes", [qids[1]])
        await db.record_answer(aid2, qids[1], 1, True, 1)
        assert await db.count_mistakes(1) == 0

        # skip mantiqi: bir savol ikki marta ro'yxatda -> total unikal
        aid3 = await db.create_attempt(2, tid, "test", qids + [qids[0]])
        assert (await db.finish_attempt(aid3))["total"] == 2

        board = await db.leaderboard(0)
        assert board[0]["id"] == 1 and board[0]["pts"] == 1
        rep = await db.report_data(1, 0)
        assert rep["n"] == 1 and round(rep["avgp"]) == 50
        topics = await db.topic_stats(user_id=1, min_n=1)
        assert topics and topics[0]["topic"] in ("Arifmetika", "Algebra")
        st = await db.stats_overview()
        assert st["users"]["total"] == 2 and st["tests"] == 1
        ts = await db.test_stats(tid)
        assert ts["summary"]["n"] == 2 and len(ts["questions"]) == 2

        # muddati o'tgan urinish
        aid4 = await db.create_attempt(1, tid, "test", qids, 1)
        assert await db.expired_attempts(time.time()) == []
        assert (await db.expired_attempts(time.time() + 120))[0]["id"] == aid4

        # kunlik savol
        assert await db.daily_pool_ids() == qids
        assert await db.save_daily_answer(1, "2026-12-04", qids[0], True) is True
        assert await db.save_daily_answer(1, "2026-12-04", qids[0], True) is False
        targets = await db.reminder_targets("2026-12-04")
        assert [t["id"] for t in targets] == [2]

        # kanallar
        cid = await db.add_channel(-100123, "Kanal", "kanal", "https://t.me/kanal")
        assert (await db.list_channels(enabled_only=True))[0]["id"] == cid
        await db.toggle_channel(cid)
        assert await db.list_channels(enabled_only=True) == []
        await db.add_channel(-100123, "Kanal 2", None, None)  # qayta qo'shilsa yoqiladi, havola saqlanadi
        ch = await db.get_channel(cid)
        assert ch["enabled"] == 1 and ch["title"] == "Kanal 2" and ch["invite_link"] == "https://t.me/kanal"

        # materiallar
        cat = await db.add_category("Grammar")
        await db.add_material(cat, "Commas PDF", "qoidalar", "document", "FID", None, True, None)
        await db.add_material(cat, "Kelajak", "", "text", None, "matn", False, "2999-01-01")
        assert len(await db.list_categories()) == 1 and (await db.list_categories())[0]["n"] == 2
        found = await db.search_materials("comma", "2026-12-04")
        assert len(found) == 1 and found[0]["protect"] == 1
        assert await db.search_materials("kelajak", "2026-12-04") == []

        # sozlamalar, adminlar
        assert await db.get_setting("x", "def") == "def"
        await db.set_setting("x", "1")
        await db.set_setting("x", "2")
        assert await db.get_setting("x") == "2"
        await db.add_admin(5)
        assert await db.load_admins() == {5}

        # test o'chirilsa hammasi ketadi
        await db.delete_test(tid)
        assert await db.list_questions(tid) == [] and await db.count_mistakes(1) == 0

        await db.set_user(1, streak=3, remind=0)
        assert (await db.get_user(1))["streak"] == 3
        try:
            await db.set_user(1, id=9)
            raise AssertionError("ruxsat etilmagan maydon o'tib ketdi")
        except ValueError:
            pass

    run(go())


def test_answer_key_parser():
    assert qparser.parse_answer_key("1A 2B 3C 4D") == [0, 1, 2, 3]
    assert qparser.parse_answer_key("1-A, 2-B, 3-C") == [0, 1, 2]
    assert qparser.parse_answer_key("abcd") == [0, 1, 2, 3]
    assert qparser.parse_answer_key("1.a 2.b") == [0, 1]
    assert qparser.options_for([0, 1, 2]) == 4 and qparser.options_for([0, 4]) == 5
    for bad in ("", "1-A 2-Z", "1-A 2-B 3-", "salom dunyo"):
        try:
            qparser.parse_answer_key(bad)
            raise AssertionError(f"rad etilishi kerak edi: {bad!r}")
        except qparser.AnswerFormatError:
            pass
    assert qparser.parse_user_answers("1-A 3-C", 3) == {0: 0, 2: 2}
    assert qparser.parse_user_answers("ABC", 3) == {0: 0, 1: 1, 2: 2}
    try:
        qparser.parse_user_answers("1-F", 3)
        raise AssertionError("F variant rad etilishi kerak")
    except qparser.AnswerFormatError:
        pass


def test_codes():
    assert codes.normalize(" sf-7k2m9 ") == "SF-7K2M9"
    assert codes.is_valid("SF-7K2M9") and codes.is_valid("MATH_1")
    assert not codes.is_valid("A") and not codes.is_valid("bad code") and not codes.is_valid("X" * 21)
    codes._fails.clear()
    for _ in range(codes.MAX_FAILS):
        assert not codes.too_many_fails(1)
        codes.add_fail(1)
    assert codes.too_many_fails(1) and not codes.too_many_fails(2)
    codes._fails.clear()


def test_db_codes_and_keys(tmp_path):
    async def go():
        db.init(str(tmp_path / "k.db"))
        t1 = await db.create_test("Mock", "full", "", 0)
        t2 = await db.create_test("Boshqa", "math", "", 0)
        cat = await db.add_category("Kat")
        mid = await db.add_material(cat, "Fayl", "", "text", None, "matn", False, None)
        code = await codes.generate()
        assert code.startswith("SF-") and codes.is_valid(code)
        await db.update_test(t1, code=code)
        assert (await db.code_owner(code))["kind"] == "test"
        assert await db.code_taken(code) and not await db.code_taken(code, "test", t1)
        assert await db.code_taken(code, "material", mid)
        try:  # kod ikki testda bo'lolmaydi
            await db.update_test(t2, code=code)
            raise AssertionError("dublikat kod o'tib ketdi")
        except Exception as e:
            assert not isinstance(e, AssertionError)
        await db.update_test(t1, code=None)
        await db.set_material_code(mid, code)
        assert (await db.code_owner(code))["kind"] == "material"
        assert await db.code_owner("SF-NOPE1") is None

        # kalit testi
        assert await db.set_test_key(t1, [0, 1, 2, 3, 0], 4) == 5
        t = await db.get_test(t1)
        assert t["is_key"] == 1 and t["qcount"] == 5
        qs = await db.list_questions(t1)
        assert [q["correct"] for q in qs] == [0, 1, 2, 3, 0] and qs[0]["options"] == ["A", "B", "C", "D"]
        # kalitni almashtirish eskisini o'chiradi
        assert await db.set_test_key(t1, [1, 1], 4) == 2 and (await db.get_test(t1))["qcount"] == 2
        qs = await db.list_questions(t1)
        # xato kalitli testda daftarga tushmaydi, kunlik savolga ham
        await db.upsert_user(1, "A", None)
        await db.update_test(t1, published=1, daily_pool=1)
        aid = await db.create_attempt(1, t1, "test", [q["id"] for q in qs])
        await db.record_answer(aid, qs[0]["id"], 0, False, 1)
        assert await db.count_mistakes(1) == 0
        assert not (set(await db.daily_pool_ids()) & {q["id"] for q in qs})
        # yashirin test ro'yxatda ko'rinmaydi, admin ko'radi
        assert [x["id"] for x in await db.list_tests()] == [t1]
        await db.update_test(t1, listed=0)
        assert await db.list_tests() == []
        assert len(await db.list_tests(published_only=False)) == 2

    run(go())


def test_migration_keeps_old_data(tmp_path):
    """Eski bazada (yangi ustunlarsiz) ma'lumot saqlanib, ustunlar qo'shilishi kerak."""
    import sqlite3

    path = str(tmp_path / "old.db")
    con = sqlite3.connect(path)
    con.executescript(
        "CREATE TABLE tests(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, section TEXT NOT NULL,"
        " topic TEXT NOT NULL DEFAULT '', minutes INTEGER NOT NULL DEFAULT 0, published INTEGER NOT NULL DEFAULT 0,"
        " daily_pool INTEGER NOT NULL DEFAULT 0, created_at TEXT);"
        "INSERT INTO tests(title, section) VALUES('Eski test', 'math');"
        "CREATE TABLE materials(id INTEGER PRIMARY KEY AUTOINCREMENT, category_id INTEGER, title TEXT);"
        "INSERT INTO materials(category_id, title) VALUES(1, 'Eski material');"
    )
    con.commit()
    con.close()

    async def go():
        db.init(path)
        t = (await db.list_tests(published_only=False))[0]
        assert t["title"] == "Eski test" and t["listed"] == 1 and t["is_key"] == 0 and t["code"] is None
        db.init(path)  # ikkinchi marta ishga tushirish xato bermaydi

    run(go())


def test_numeric_answers():
    key = qparser.parse_answer_key("1A 2B 3=12 4=3/4 5=-0.5 6=1/3 | 0.333|0.3333")
    assert key == [0, 1, ["12"], ["3/4"], ["-0.5"], ["1/3", "0.333", "0.3333"]]
    assert qparser.options_for(key) == 4
    assert qparser.parse_answer_key("1=0,5 2A") == [["0.5"], 0]
    for bad in ("1=abc", "3-12", "1=1/0x", "1A 3=5"):
        try:
            qparser.parse_answer_key(bad)
            raise AssertionError(f"rad etilishi kerak edi: {bad!r}")
        except qparser.AnswerFormatError:
            pass
    ok = qparser.is_correct_text
    # bir javobning turli yozilishi
    assert ok("0.5", ["1/2"]) and ok(".5", ["1/2"]) and ok("2/4", ["1/2"]) and ok("0,5", ["1/2"])
    assert ok("12.0", ["12"]) and ok("+12", ["12"]) and ok("-3/2", ["-1.5"])
    # qo'shimcha shakllar faqat aytilganda
    assert not ok("0.33", ["1/3"]) and ok("0.333", ["1/3", "0.333"])
    assert not ok("abc", ["1"]) and not ok("1/0", ["1"]) and not ok("", ["1"])
    # o'quvchi javoblari
    assert qparser.parse_user_answers("1A 2=12 3=3/4", 3, {1, 2}) == {0: 0, 1: "12", 2: "3/4"}
    for bad, op in (("1A 2B", {1}), ("ABC", {1}), ("1=5", set()), ("1=1/2|0.5", {0})):
        try:
            qparser.parse_user_answers(bad, 3, op)
            raise AssertionError(f"rad etilishi kerak edi: {bad!r}")
        except qparser.AnswerFormatError:
            pass


def test_db_numeric_key(tmp_path):
    async def go():
        db.init(str(tmp_path / "n.db"))
        tid = await db.create_test("Mock", "math", "", 0)
        assert await db.set_test_key(tid, [0, ["1/2", "0.5"], 2], 4) == 3
        qs = await db.list_questions(tid)
        assert qs[0]["accepted"] is None and qs[1]["accepted"] == ["1/2", "0.5"] and qs[1]["options"] == []
        await db.upsert_user(1, "A", None)
        aid = await db.create_attempt(1, tid, "test", [q["id"] for q in qs])
        assert await db.record_answer(aid, qs[1]["id"], -1, True, 1, text="0.5")
        assert await db.attempt_answer_texts(aid) == {qs[1]["id"]: "0.5"}
        assert (await db.finish_attempt(aid))["correct"] == 1

    run(go())
