"""Haftalik hisobot (foydalanuvchining o'zi va ota-onasi uchun)."""
import time
from datetime import date

import config
import db
from utils import esc


def days_left(exam_date: str | None) -> int | None:
    if not exam_date:
        return None
    return (date.fromisoformat(exam_date) - config.today()).days


async def build_report(uid: int) -> str | None:
    """Oxirgi 7 kun bo'yicha hisobot; faoliyat bo'lmasa None."""
    since = time.time() - 7 * 86400
    r = await db.report_data(uid, since)
    if not r or not r["n"]:
        return None
    user = await db.get_user(uid) or {}
    weak = await db.topic_stats(user_id=uid, since=since, min_n=3, limit=3)
    lines = [
        "📄 <b>Haftalik hisobot</b> (oxirgi 7 kun)",
        f"👤 {esc(user.get('first_name') or '')}",
        "",
        f"📝 Yechilgan testlar: <b>{r['n']}</b>",
        f"🎯 O'rtacha natija: <b>{round(r['avgp'])}%</b>",
        f"🏅 Eng yaxshi natija: <b>{round(r['bestp'])}%</b>",
        f"❓ Javob berilgan savollar: {r['answered']}",
        f"🔥 Kunlik savol streak: {user.get('streak', 0)} kun",
        f"❌ Xatolar daftarida: {await db.count_mistakes(uid)} ta",
    ]
    if weak:
        lines += ["", "⚠️ <b>Ustida ishlash kerak:</b>"]
        lines += [f"• {esc(t['topic'])} — {t['pct']}% to'g'ri" for t in weak]
    left = days_left(user.get("exam_date"))
    if left is not None and left >= 0:
        lines += ["", f"🗓 Imtihongacha: <b>{left}</b> kun"]
    return "\n".join(lines)
