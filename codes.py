"""Kirish kodlari: normallashtirish, yaratish, tekshirish."""
import re
import secrets
import time

import db

# O'xshash belgilar (0/O, 1/I/L) chiqarib tashlangan
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
PREFIX = "SF-"
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_\-]{2,19}$")

CODE_RULES = "3–20 ta belgi: lotin harflari, raqamlar, «-» yoki «_» (masalan: <code>SF-MATH1</code>)"


def normalize(raw: str) -> str:
    return (raw or "").strip().upper().replace(" ", "")


def is_valid(code: str) -> bool:
    return bool(CODE_RE.match(code))


async def generate() -> str:
    for _ in range(50):
        code = PREFIX + "".join(secrets.choice(ALPHABET) for _ in range(5))
        if not await db.code_taken(code):
            return code
    raise RuntimeError("Bo'sh kod topilmadi")


# Kodni topa olmagan urinishlarni cheklash (kodni taxmin qilib topishdan himoya)
_fails: dict[int, list[float]] = {}
MAX_FAILS, WINDOW = 10, 300


def too_many_fails(uid: int) -> bool:
    now = time.time()
    recent = [t for t in _fails.get(uid, []) if now - t < WINDOW]
    _fails[uid] = recent
    return len(recent) >= MAX_FAILS


def add_fail(uid: int) -> None:
    _fails.setdefault(uid, []).append(time.time())
