"""Fon vazifalari: muddati o'tgan testlarni yopish, kunlik eslatma, haftalik hisobot."""
import asyncio
import logging
import time

from aiogram import Bot

import config
import db
import reports
from handlers import quiz
from handlers.extras import daily_question
from utils import btn, esc, kb_of, mass_send

log = logging.getLogger(__name__)


async def expire_loop(bot: Bot) -> None:
    """Vaqti tugagan testlarni yopadi va natijani foydalanuvchiga yuboradi."""
    while True:
        try:
            for att in await db.expired_attempts(time.time()):
                await quiz.finish_and_show(bot, att["id"], timeout=True)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("expire_loop xatosi")
        await asyncio.sleep(30)


async def send_daily_reminders(bot: Bot) -> None:
    if await daily_question() is None:
        return
    today = config.today().isoformat()
    targets = {u["id"]: u for u in await db.reminder_targets(today)}

    async def send(uid: int) -> None:
        u = targets[uid]
        text = "🎯 <b>Kunlik savol tayyor!</b> Bir daqiqa ajrating va streakni davom ettiring."
        if u["streak"]:
            text += f"\n🔥 Hozirgi streak: <b>{u['streak']}</b> kun"
        left = reports.days_left(u["exam_date"])
        if left is not None and left >= 0:
            text += f"\n🗓 Imtihongacha {left} kun qoldi."
        await bot.send_message(uid, text + "\n\n«🎯 Kunlik savol» tugmasini bosing.")

    ok, fail = await mass_send(bot, list(targets), send)
    log.info("Kunlik eslatma: %s yuborildi, %s yuborilmadi", ok, fail)


async def send_weekly_reports(bot: Bot) -> None:
    ids = await db.users_with_activity(time.time() - 7 * 86400)

    async def send(uid: int) -> None:
        text = await reports.build_report(uid)
        if text:
            await bot.send_message(uid, text + "\n\n<i>Bu hisobotni ota-onangizga forward qilishingiz mumkin.</i>")

    ok, fail = await mass_send(bot, ids, send)
    log.info("Haftalik hisobot: %s yuborildi, %s yuborilmadi", ok, fail)


async def scheduler_loop(bot: Bot) -> None:
    """Har daqiqa tekshiradi; eslatma/hisobot kuniga (haftasiga) bir martadan yuboriladi."""
    while True:
        try:
            now = config.now_local()
            today = now.date().isoformat()
            h = config.DAILY_REMINDER_HOUR
            if h <= now.hour < h + 6 and await db.get_setting("last_daily_reminder") != today:
                await db.set_setting("last_daily_reminder", today)
                await send_daily_reminders(bot)

            iso = now.isocalendar()
            week_key = f"{iso.year}-W{iso.week}"
            if (now.weekday() == 6 and now.hour >= config.WEEKLY_REPORT_HOUR
                    and await db.get_setting("last_weekly_report") != week_key):
                await db.set_setting("last_weekly_report", week_key)
                await send_weekly_reports(bot)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("scheduler_loop xatosi")
        await asyncio.sleep(60)
