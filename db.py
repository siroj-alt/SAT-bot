"""SQLite qatlami. Standart sqlite3 + asyncio.to_thread (qo'shimcha kutubxona kerak emas)."""
import asyncio
import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY,
  first_name TEXT, username TEXT,
  exam_date TEXT, target_score INTEGER,
  remind INTEGER NOT NULL DEFAULT 1,
  streak INTEGER NOT NULL DEFAULT 0, last_daily TEXT,
  is_blocked INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL, last_active INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS channels(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id INTEGER NOT NULL UNIQUE,
  title TEXT NOT NULL, username TEXT, invite_link TEXT,
  enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS tests(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  section TEXT NOT NULL DEFAULT 'full',
  topic TEXT NOT NULL DEFAULT '',
  minutes INTEGER NOT NULL DEFAULT 0,
  published INTEGER NOT NULL DEFAULT 0,
  daily_pool INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  test_id INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  text TEXT NOT NULL, photo_id TEXT,
  options TEXT NOT NULL, correct INTEGER NOT NULL,
  explanation TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_questions_test ON questions(test_id);

CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  test_id INTEGER REFERENCES tests(id) ON DELETE CASCADE,
  kind TEXT NOT NULL DEFAULT 'test',
  started_at REAL NOT NULL, deadline REAL, finished_at REAL,
  total INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0,
  question_ids TEXT NOT NULL, current INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id, finished_at);
CREATE TABLE IF NOT EXISTS attempt_answers(
  attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  chosen INTEGER NOT NULL, is_correct INTEGER NOT NULL,
  PRIMARY KEY(attempt_id, question_id)
);
CREATE TABLE IF NOT EXISTS mistakes(
  user_id INTEGER NOT NULL,
  question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
  PRIMARY KEY(user_id, question_id)
);
CREATE TABLE IF NOT EXISTS daily_answers(
  user_id INTEGER NOT NULL, day TEXT NOT NULL,
  question_id INTEGER NOT NULL, is_correct INTEGER NOT NULL,
  PRIMARY KEY(user_id, day)
);

CREATE TABLE IF NOT EXISTS categories(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS materials(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL, file_id TEXT, content TEXT,
  protect INTEGER NOT NULL DEFAULT 0,
  available_from TEXT,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS teacher_questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, text TEXT NOT NULL,
  created_at INTEGER NOT NULL, answered_at INTEGER
);
"""


# Mavjud bazalarga yangi ustunlar (ALTER TABLE). Yangi bazada ham shu yerdan qo'shiladi.
MIGRATIONS = [
    ("tests", "code", "TEXT"),
    ("tests", "file_id", "TEXT"),
    ("tests", "file_kind", "TEXT"),
    ("tests", "listed", "INTEGER NOT NULL DEFAULT 1"),
    ("tests", "is_key", "INTEGER NOT NULL DEFAULT 0"),
    ("materials", "code", "TEXT"),
    ("questions", "accepted", "TEXT"),
    ("attempt_answers", "answer_text", "TEXT"),
]
INDEXES = """
CREATE UNIQUE INDEX IF NOT EXISTS idx_tests_code ON tests(code) WHERE code IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_materials_code ON materials(code) WHERE code IS NOT NULL;
"""


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.lock = threading.Lock()
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        for table, col, ddl in MIGRATIONS:
            have = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if col not in have:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        self.conn.executescript(INDEXES)
        self.conn.commit()

    def transaction(self, fn):
        """fn(conn) ni bitta tranzaksiyada bajaradi; xato bo'lsa hammasi bekor qilinadi."""
        with self.lock:
            try:
                res = fn(self.conn)
                self.conn.commit()
                return res
            except Exception:
                self.conn.rollback()
                raise

    def run(self, sql: str, params: tuple, mode: str):
        with self.lock:
            cur = self.conn.execute(sql, params)
            if mode == "one":
                row = cur.fetchone()
                res = dict(row) if row else None
            elif mode == "all":
                res = [dict(r) for r in cur.fetchall()]
            elif mode == "insert":
                res = cur.lastrowid
            else:
                res = cur.rowcount
            self.conn.commit()
            return res


_db: Database | None = None


def init(path: str) -> None:
    global _db
    _db = Database(path)


async def transaction(fn):
    return await asyncio.to_thread(_db.transaction, fn)


async def execute(sql: str, params: tuple = ()) -> int:
    return await asyncio.to_thread(_db.run, sql, tuple(params), "exec")


async def insert(sql: str, params: tuple = ()) -> int:
    return await asyncio.to_thread(_db.run, sql, tuple(params), "insert")


async def one(sql: str, params: tuple = ()) -> dict | None:
    return await asyncio.to_thread(_db.run, sql, tuple(params), "one")


async def many(sql: str, params: tuple = ()) -> list[dict]:
    return await asyncio.to_thread(_db.run, sql, tuple(params), "all")


def _set_clause(fields: dict, allowed: set[str]) -> str:
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"Ruxsat etilmagan maydon: {bad}")
    return ", ".join(f"{k}=?" for k in fields)


# ------------------------------------------------------------------ foydalanuvchilar
USER_FIELDS = {"exam_date", "target_score", "remind", "streak", "last_daily", "is_blocked"}


async def upsert_user(uid: int, first_name: str | None, username: str | None) -> None:
    now = int(time.time())
    await execute(
        "INSERT INTO users(id, first_name, username, created_at, last_active) VALUES(?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET first_name=excluded.first_name, username=excluded.username, "
        "last_active=excluded.last_active, is_blocked=0",
        (uid, first_name or "", username, now, now),
    )


async def get_user(uid: int) -> dict | None:
    return await one("SELECT * FROM users WHERE id=?", (uid,))


async def set_user(uid: int, **fields) -> None:
    await execute(f"UPDATE users SET {_set_clause(fields, USER_FIELDS)} WHERE id=?", (*fields.values(), uid))


async def all_user_ids(active_only: bool = True) -> list[int]:
    sql = "SELECT id FROM users" + (" WHERE is_blocked=0" if active_only else "") + " ORDER BY id"
    return [r["id"] for r in await many(sql)]


async def count_users(active_only: bool = True) -> int:
    sql = "SELECT COUNT(*) AS n FROM users" + (" WHERE is_blocked=0" if active_only else "")
    return (await one(sql))["n"]


# ------------------------------------------------------------------ adminlar, sozlamalar
async def load_admins() -> set[int]:
    return {r["id"] for r in await many("SELECT id FROM admins")}


async def add_admin(uid: int) -> None:
    await execute("INSERT OR IGNORE INTO admins(id) VALUES(?)", (uid,))


async def remove_admin(uid: int) -> None:
    await execute("DELETE FROM admins WHERE id=?", (uid,))


async def get_setting(key: str, default: str = "") -> str:
    row = await one("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else default


async def set_setting(key: str, value: str) -> None:
    await execute(
        "INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


# ------------------------------------------------------------------ majburiy obuna kanallari
async def add_channel(chat_id: int, title: str, username: str | None, invite_link: str | None) -> int:
    await execute(
        "INSERT INTO channels(chat_id, title, username, invite_link) VALUES(?,?,?,?) "
        "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title, username=excluded.username, "
        "invite_link=COALESCE(excluded.invite_link, channels.invite_link), enabled=1",
        (chat_id, title, username, invite_link),
    )
    return (await one("SELECT id FROM channels WHERE chat_id=?", (chat_id,)))["id"]


async def list_channels(enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM channels" + (" WHERE enabled=1" if enabled_only else "") + " ORDER BY id"
    return await many(sql)


async def get_channel(cid: int) -> dict | None:
    return await one("SELECT * FROM channels WHERE id=?", (cid,))


async def toggle_channel(cid: int) -> None:
    await execute("UPDATE channels SET enabled=1-enabled WHERE id=?", (cid,))


async def set_channel_link(cid: int, link: str) -> None:
    await execute("UPDATE channels SET invite_link=? WHERE id=?", (link, cid))


async def delete_channel(cid: int) -> None:
    await execute("DELETE FROM channels WHERE id=?", (cid,))


# ------------------------------------------------------------------ testlar va savollar
TEST_FIELDS = {"title", "section", "topic", "minutes", "published", "daily_pool", "code", "file_id", "file_kind",
               "listed", "is_key"}


async def create_test(title: str, section: str, topic: str, minutes: int) -> int:
    return await insert(
        "INSERT INTO tests(title, section, topic, minutes, created_at) VALUES(?,?,?,?,?)",
        (title, section, topic, minutes, int(time.time())),
    )


async def get_test(tid: int) -> dict | None:
    return await one(
        "SELECT t.*, (SELECT COUNT(*) FROM questions q WHERE q.test_id=t.id) AS qcount FROM tests t WHERE t.id=?",
        (tid,),
    )


async def list_tests(section: str | None = None, published_only: bool = True) -> list[dict]:
    sql = "SELECT t.*, (SELECT COUNT(*) FROM questions q WHERE q.test_id=t.id) AS qcount FROM tests t WHERE 1=1"
    params: list = []
    if published_only:  # foydalanuvchilar uchun: faqat nashr qilingan va ro'yxatda ko'rinadiganlar
        sql += " AND t.published=1 AND t.listed=1"
    if section:
        sql += " AND t.section=?"
        params.append(section)
    return await many(sql + " ORDER BY t.id", tuple(params))


async def update_test(tid: int, **fields) -> None:
    await execute(f"UPDATE tests SET {_set_clause(fields, TEST_FIELDS)} WHERE id=?", (*fields.values(), tid))


async def delete_test(tid: int) -> None:
    await execute("DELETE FROM tests WHERE id=?", (tid,))


async def best_percent_by_test(uid: int) -> dict[int, int]:
    rows = await many(
        "SELECT test_id, MAX(100.0*correct/total) AS p FROM attempts "
        "WHERE user_id=? AND kind='test' AND finished_at IS NOT NULL AND total>0 GROUP BY test_id",
        (uid,),
    )
    return {r["test_id"]: round(r["p"]) for r in rows}


def _q(row: dict | None) -> dict | None:
    if row:
        row["options"] = json.loads(row["options"])
        acc = row.get("accepted")
        row["accepted"] = json.loads(acc) if acc else None  # son javobli savol: qabul qilinadigan shakllar
    return row


async def add_questions(test_id: int, items: list[dict], photo_id: str | None = None) -> int:
    """Savollarni qo'shadi. photo_id faqat birinchi savolga biriktiriladi."""
    pos = (await one("SELECT COALESCE(MAX(position),0) AS p FROM questions WHERE test_id=?", (test_id,)))["p"]
    for i, it in enumerate(items):
        pos += 1
        await insert(
            "INSERT INTO questions(test_id, position, text, photo_id, options, correct, explanation, topic) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                test_id, pos, it["text"], photo_id if i == 0 else None,
                json.dumps(it["options"], ensure_ascii=False), it["correct"],
                it.get("explanation", ""), it.get("topic", ""),
            ),
        )
    return len(items)


async def list_questions(test_id: int) -> list[dict]:
    return [_q(r) for r in await many("SELECT * FROM questions WHERE test_id=? ORDER BY position, id", (test_id,))]


async def get_question(qid: int) -> dict | None:
    return _q(await one("SELECT * FROM questions WHERE id=?", (qid,)))


async def get_questions(ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = await many(f"SELECT * FROM questions WHERE id IN ({marks})", tuple(ids))
    return {r["id"]: _q(r) for r in rows}


async def delete_question(qid: int) -> None:
    await execute("DELETE FROM questions WHERE id=?", (qid,))


async def set_test_key(test_id: int, answers: list, nopts: int) -> int:
    """Javoblar kalitidan savollar yaratadi (eski savollar o'chadi). Hammasi bitta tranzaksiyada.

    answers elementi: int (variant indeksi) yoki list[str] (son javobning qabul qilinadigan shakllari).
    """
    labels = json.dumps([chr(65 + i) for i in range(nopts)])

    def work(conn) -> int:
        conn.execute("DELETE FROM questions WHERE test_id=?", (test_id,))
        for i, a in enumerate(answers, 1):
            if isinstance(a, list):
                conn.execute(
                    "INSERT INTO questions(test_id, position, text, options, correct, accepted) VALUES(?,?,?,?,?,?)",
                    (test_id, i, f"{i}-savol", "[]", 0, json.dumps(a)),
                )
            else:
                conn.execute(
                    "INSERT INTO questions(test_id, position, text, options, correct) VALUES(?,?,?,?,?)",
                    (test_id, i, f"{i}-savol", labels, a),
                )
        conn.execute("UPDATE tests SET is_key=1 WHERE id=?", (test_id,))
        return len(answers)

    return await transaction(work)


# ------------------------------------------------------------------ kodlar
async def code_owner(code: str) -> dict | None:
    """Kod kimga tegishli: {'kind': 'test'|'material', 'row': {...}} yoki None."""
    row = await one("SELECT * FROM tests WHERE code=?", (code,))
    if row:
        return {"kind": "test", "row": row}
    row = await one("SELECT * FROM materials WHERE code=?", (code,))
    if row:
        return {"kind": "material", "row": row}
    return None


async def code_taken(code: str, kind: str | None = None, item_id: int | None = None) -> bool:
    """Kod band bo'lsa True (o'zi biriktirilgan elementni hisobga olmaydi)."""
    owner = await code_owner(code)
    if owner is None:
        return False
    return not (kind == owner["kind"] and item_id == owner["row"]["id"])


async def set_material_code(mid: int, code: str | None) -> None:
    await execute("UPDATE materials SET code=? WHERE id=?", (code, mid))


# ------------------------------------------------------------------ urinishlar
def _att(row: dict | None) -> dict | None:
    if row:
        row["question_ids"] = json.loads(row["question_ids"])
    return row


async def create_attempt(user_id: int, test_id: int | None, kind: str, qids: list[int], minutes: int = 0) -> int:
    now = time.time()
    deadline = now + minutes * 60 if minutes else None
    return await insert(
        "INSERT INTO attempts(user_id, test_id, kind, started_at, deadline, question_ids) VALUES(?,?,?,?,?,?)",
        (user_id, test_id, kind, now, deadline, json.dumps(qids)),
    )


async def get_attempt(aid: int) -> dict | None:
    return _att(await one("SELECT * FROM attempts WHERE id=?", (aid,)))


async def get_active_attempt(uid: int) -> dict | None:
    return _att(
        await one("SELECT * FROM attempts WHERE user_id=? AND finished_at IS NULL ORDER BY id DESC LIMIT 1", (uid,))
    )


async def set_attempt_progress(aid: int, current: int, qids: list[int] | None = None) -> None:
    if qids is None:
        await execute("UPDATE attempts SET current=? WHERE id=?", (current, aid))
    else:
        await execute("UPDATE attempts SET current=?, question_ids=? WHERE id=?", (current, json.dumps(qids), aid))


async def delete_attempt(aid: int) -> None:
    await execute("DELETE FROM attempts WHERE id=?", (aid,))


async def expired_attempts(now: float) -> list[dict]:
    return await many(
        "SELECT id FROM attempts WHERE finished_at IS NULL AND deadline IS NOT NULL AND deadline < ?", (now,)
    )


async def record_answer(attempt_id: int, qid: int, chosen: int, is_correct: bool, user_id: int,
                        text: str | None = None) -> bool:
    """Javobni saqlaydi (bir savolga bir marta). Xato bo'lsa xatolar daftariga qo'shadi.

    Son javobli savolda chosen=-1, o'quvchi yozgan javob esa text'da saqlanadi.
    """
    n = await execute(
        "INSERT OR IGNORE INTO attempt_answers(attempt_id, question_id, chosen, is_correct, answer_text) "
        "VALUES(?,?,?,?,?)",
        (attempt_id, qid, chosen, int(is_correct), text),
    )
    if not n:
        return False
    if is_correct:
        await execute("DELETE FROM mistakes WHERE user_id=? AND question_id=?", (user_id, qid))
    else:
        await execute(
            "INSERT OR IGNORE INTO mistakes(user_id, question_id) "
            "SELECT ?, q.id FROM questions q JOIN tests t ON t.id=q.test_id WHERE q.id=? AND t.is_key=0",
            (user_id, qid),
        )
    return True


async def attempt_answers(aid: int) -> dict[int, int]:
    rows = await many("SELECT question_id, chosen FROM attempt_answers WHERE attempt_id=?", (aid,))
    return {r["question_id"]: r["chosen"] for r in rows}


async def attempt_answer_texts(aid: int) -> dict[int, str]:
    """Son javobli savollarda o'quvchi yozgan javoblar."""
    rows = await many("SELECT question_id, answer_text FROM attempt_answers WHERE attempt_id=? AND answer_text IS NOT NULL", (aid,))
    return {r["question_id"]: r["answer_text"] for r in rows}


async def finish_attempt(aid: int) -> dict | None:
    """Urinishni yakunlaydi. Allaqachon yakunlangan bo'lsa None qaytaradi."""
    att = await get_attempt(aid)
    if not att or att["finished_at"]:
        return None
    total = len(set(att["question_ids"]))
    correct = (
        await one("SELECT COALESCE(SUM(is_correct),0) AS c FROM attempt_answers WHERE attempt_id=?", (aid,))
    )["c"]
    finished = time.time()
    if att["deadline"]:
        finished = min(finished, att["deadline"])
    n = await execute(
        "UPDATE attempts SET finished_at=?, total=?, correct=? WHERE id=? AND finished_at IS NULL",
        (finished, total, correct, aid),
    )
    return await get_attempt(aid) if n else None


async def user_attempts(uid: int, limit: int = 8) -> list[dict]:
    return await many(
        "SELECT a.*, COALESCE(t.title, 'Xatolar ustida ishlash') AS title FROM attempts a "
        "LEFT JOIN tests t ON t.id=a.test_id WHERE a.user_id=? AND a.finished_at IS NOT NULL "
        "ORDER BY a.finished_at DESC LIMIT ?",
        (uid, limit),
    )


async def user_summary(uid: int) -> dict:
    return await one(
        "SELECT COUNT(*) AS n, AVG(100.0*correct/total) AS avgp, MAX(100.0*correct/total) AS bestp "
        "FROM attempts WHERE user_id=? AND kind='test' AND finished_at IS NOT NULL AND total>0",
        (uid,),
    )


# ------------------------------------------------------------------ xatolar daftari
async def count_mistakes(uid: int) -> int:
    return (await one("SELECT COUNT(*) AS n FROM mistakes WHERE user_id=?", (uid,)))["n"]


async def list_mistake_ids(uid: int) -> list[int]:
    return [r["question_id"] for r in await many("SELECT question_id FROM mistakes WHERE user_id=?", (uid,))]


async def add_mistake(uid: int, qid: int) -> None:
    await execute("INSERT OR IGNORE INTO mistakes(user_id, question_id) VALUES(?,?)", (uid, qid))


async def remove_mistake(uid: int, qid: int) -> None:
    await execute("DELETE FROM mistakes WHERE user_id=? AND question_id=?", (uid, qid))


async def clear_mistakes(uid: int) -> None:
    await execute("DELETE FROM mistakes WHERE user_id=?", (uid,))


# ------------------------------------------------------------------ kunlik savol
async def daily_pool_ids() -> list[int]:
    rows = await many(
        "SELECT q.id FROM questions q JOIN tests t ON t.id=q.test_id "
        "WHERE t.published=1 AND t.daily_pool=1 AND t.is_key=0 ORDER BY q.id"
    )
    if not rows:
        rows = await many(
            "SELECT q.id FROM questions q JOIN tests t ON t.id=q.test_id "
            "WHERE t.published=1 AND t.is_key=0 ORDER BY q.id"
        )
    return [r["id"] for r in rows]


async def get_daily_answer(uid: int, day: str) -> dict | None:
    return await one("SELECT * FROM daily_answers WHERE user_id=? AND day=?", (uid, day))


async def save_daily_answer(uid: int, day: str, qid: int, is_correct: bool) -> bool:
    n = await execute(
        "INSERT OR IGNORE INTO daily_answers(user_id, day, question_id, is_correct) VALUES(?,?,?,?)",
        (uid, day, qid, int(is_correct)),
    )
    return bool(n)


async def reminder_targets(day: str) -> list[dict]:
    """Eslatma yoqilgan va bugungi kunlik savolga hali javob bermaganlar."""
    return await many(
        "SELECT u.id, u.first_name, u.streak, u.exam_date FROM users u "
        "WHERE u.is_blocked=0 AND u.remind=1 "
        "AND NOT EXISTS (SELECT 1 FROM daily_answers d WHERE d.user_id=u.id AND d.day=?)",
        (day,),
    )


# ------------------------------------------------------------------ materiallar
async def add_category(title: str) -> int:
    return await insert("INSERT INTO categories(title) VALUES(?)", (title,))


async def list_categories() -> list[dict]:
    return await many(
        "SELECT c.*, (SELECT COUNT(*) FROM materials m WHERE m.category_id=c.id) AS n FROM categories c ORDER BY c.id"
    )


async def get_category(cid: int) -> dict | None:
    return await one("SELECT * FROM categories WHERE id=?", (cid,))


async def delete_category(cid: int) -> None:
    await execute("DELETE FROM categories WHERE id=?", (cid,))


async def add_material(category_id: int, title: str, description: str, kind: str, file_id: str | None,
                       content: str | None, protect: bool, available_from: str | None) -> int:
    return await insert(
        "INSERT INTO materials(category_id, title, description, kind, file_id, content, protect, available_from, "
        "created_at) VALUES(?,?,?,?,?,?,?,?,?)",
        (category_id, title, description, kind, file_id, content, int(protect), available_from, int(time.time())),
    )


async def list_materials(category_id: int) -> list[dict]:
    return await many("SELECT * FROM materials WHERE category_id=? ORDER BY id", (category_id,))


async def get_material(mid: int) -> dict | None:
    return await one("SELECT * FROM materials WHERE id=?", (mid,))


async def delete_material(mid: int) -> None:
    await execute("DELETE FROM materials WHERE id=?", (mid,))


async def search_materials(query: str, today: str, limit: int = 15) -> list[dict]:
    like = f"%{query.lower()}%"
    return await many(
        "SELECT * FROM materials WHERE (LOWER(title) LIKE ? OR LOWER(description) LIKE ?) "
        "AND (available_from IS NULL OR available_from<=?) ORDER BY id DESC LIMIT ?",
        (like, like, today, limit),
    )


# ------------------------------------------------------------------ ustozga savollar
async def add_teacher_question(uid: int, text: str) -> int:
    return await insert(
        "INSERT INTO teacher_questions(user_id, text, created_at) VALUES(?,?,?)", (uid, text, int(time.time()))
    )


async def get_teacher_question(tid: int) -> dict | None:
    return await one("SELECT * FROM teacher_questions WHERE id=?", (tid,))


async def answer_teacher_question(tid: int) -> None:
    await execute("UPDATE teacher_questions SET answered_at=? WHERE id=?", (int(time.time()), tid))


# ------------------------------------------------------------------ statistika
async def stats_overview() -> dict:
    now = int(time.time())
    users = await one(
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(last_active>=?),0) AS d1, COALESCE(SUM(last_active>=?),0) AS d7, "
        "COALESCE(SUM(is_blocked),0) AS blocked FROM users",
        (now - 86400, now - 7 * 86400),
    )
    att = await one(
        "SELECT COUNT(*) AS n, AVG(100.0*correct/total) AS avgp FROM attempts "
        "WHERE kind='test' AND finished_at IS NOT NULL AND total>0"
    )
    top = await many(
        "SELECT t.title, COUNT(a.id) AS n, AVG(100.0*a.correct/a.total) AS avgp FROM attempts a "
        "JOIN tests t ON t.id=a.test_id WHERE a.kind='test' AND a.finished_at IS NOT NULL AND a.total>0 "
        "GROUP BY t.id ORDER BY n DESC LIMIT 5"
    )
    return {"users": users, "attempts": att, "top_tests": top,
            "tests": (await one("SELECT COUNT(*) AS n FROM tests"))["n"],
            "questions": (await one("SELECT COUNT(*) AS n FROM questions"))["n"],
            "materials": (await one("SELECT COUNT(*) AS n FROM materials"))["n"]}


async def topic_stats(user_id: int | None = None, since: float = 0, min_n: int = 3, limit: int = 5) -> list[dict]:
    """Mavzular bo'yicha to'g'ri javoblar ulushi (eng zaiflari birinchi)."""
    sql = (
        "SELECT COALESCE(NULLIF(q.topic,''), NULLIF(t.topic,''), 'Boshqa') AS topic, "
        "COUNT(*) AS n, SUM(aa.is_correct) AS ok FROM attempt_answers aa "
        "JOIN attempts a ON a.id=aa.attempt_id JOIN questions q ON q.id=aa.question_id "
        "JOIN tests t ON t.id=q.test_id WHERE a.finished_at IS NOT NULL AND a.finished_at>=?"
    )
    params: list = [since]
    if user_id is not None:
        sql += " AND a.user_id=?"
        params.append(user_id)
    sql += " GROUP BY 1 HAVING COUNT(*)>=? ORDER BY 1.0*SUM(aa.is_correct)/COUNT(*) ASC LIMIT ?"
    params += [min_n, limit]
    rows = await many(sql, tuple(params))
    for r in rows:
        r["pct"] = round(100 * r["ok"] / r["n"])
    return rows


async def test_stats(test_id: int) -> dict:
    summary = await one(
        "SELECT COUNT(*) AS n, COUNT(DISTINCT user_id) AS users, AVG(100.0*correct/total) AS avgp FROM attempts "
        "WHERE test_id=? AND kind='test' AND finished_at IS NOT NULL AND total>0",
        (test_id,),
    )
    qs = await many(
        "SELECT q.id, q.position, COUNT(aa.question_id) AS n, COALESCE(SUM(aa.is_correct),0) AS ok "
        "FROM questions q LEFT JOIN attempt_answers aa ON aa.question_id=q.id WHERE q.test_id=? "
        "GROUP BY q.id ORDER BY q.position",
        (test_id,),
    )
    return {"summary": summary, "questions": qs}


async def leaderboard(since: float) -> list[dict]:
    """Davr ichida har bir test bo'yicha eng yaxshi urinishdagi to'g'ri javoblar yig'indisi."""
    return await many(
        "SELECT u.id, u.first_name, u.username, SUM(b.best) AS pts, COUNT(*) AS tests FROM "
        "(SELECT user_id, test_id, MAX(correct) AS best FROM attempts "
        " WHERE kind='test' AND finished_at IS NOT NULL AND finished_at>=? GROUP BY user_id, test_id) b "
        "JOIN users u ON u.id=b.user_id GROUP BY u.id ORDER BY pts DESC, tests ASC, u.id ASC",
        (since,),
    )


async def report_data(uid: int, since: float) -> dict:
    return await one(
        "SELECT COUNT(*) AS n, AVG(100.0*correct/total) AS avgp, MAX(100.0*correct/total) AS bestp, "
        "COALESCE(SUM(total),0) AS answered FROM attempts "
        "WHERE user_id=? AND kind='test' AND finished_at>=? AND total>0",
        (uid, since),
    )


async def users_with_activity(since: float) -> list[int]:
    rows = await many(
        "SELECT DISTINCT a.user_id AS id FROM attempts a JOIN users u ON u.id=a.user_id "
        "WHERE a.finished_at>=? AND a.kind='test' AND u.is_blocked=0",
        (since,),
    )
    return [r["id"] for r in rows]


async def export_users() -> list[dict]:
    return await many(
        "SELECT u.id, u.first_name, u.username, u.exam_date, u.target_score, u.streak, u.is_blocked, u.created_at, "
        "(SELECT COUNT(*) FROM attempts a WHERE a.user_id=u.id AND a.finished_at IS NOT NULL) AS attempts, "
        "(SELECT AVG(100.0*a.correct/a.total) FROM attempts a WHERE a.user_id=u.id AND a.kind='test' "
        " AND a.finished_at IS NOT NULL AND a.total>0) AS avg_percent FROM users u ORDER BY u.id"
    )


async def export_results() -> list[dict]:
    return await many(
        "SELECT a.id, a.user_id, u.first_name, u.username, COALESCE(t.title, 'Xatolar ustida ishlash') AS test, "
        "a.kind, a.correct, a.total, a.started_at, a.finished_at FROM attempts a "
        "LEFT JOIN users u ON u.id=a.user_id LEFT JOIN tests t ON t.id=a.test_id "
        "WHERE a.finished_at IS NOT NULL ORDER BY a.finished_at"
    )
