"""Sozlamalar (.env yoki muhit o'zgaruvchilaridan)."""
import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv bo'lmasa ham ishlayveradi
    pass


def _ids(raw: str) -> set[int]:
    return {int(x) for x in raw.replace(" ", "").split(",") if x.strip().lstrip("-").isdigit()}


BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# Asosiy (o'chirib bo'lmaydigan) adminlar. Qo'shimcha adminlarni bot ichidan qo'shish mumkin.
SUPER_ADMINS: set[int] = _ids(os.getenv("ADMIN_IDS", ""))
DB_PATH = os.getenv("DB_PATH", "data/bot.db")
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Tashkent"))

DAILY_REMINDER_HOUR = int(os.getenv("DAILY_REMINDER_HOUR", "9"))  # kunlik savol eslatmasi
WEEKLY_REPORT_HOUR = int(os.getenv("WEEKLY_REPORT_HOUR", "18"))  # yakshanba kuni hisobot
SUB_CACHE_SECONDS = 60  # obuna tekshiruvi natijasi keshi


def now_local() -> datetime:
    return datetime.now(TZ)


def today() -> date:
    return now_local().date()
