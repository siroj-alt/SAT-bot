"""Har bir yangilanishda: foydalanuvchini saqlash va majburiy obunani tekshirish."""
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

import auth
import db
import subscription


class UserAndSubMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user is None or user.is_bot:
            return await handler(event, data)
        if isinstance(event, Message) and event.chat.type != "private":
            return None  # bot faqat shaxsiy chatda ishlaydi

        await db.upsert_user(user.id, user.first_name, user.username)

        if auth.is_admin(user.id):
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and (event.data or "").startswith("check_sub"):
            return await handler(event, data)

        bot = data["bot"]
        missing = await subscription.missing_channels(bot, user.id)
        if not missing:
            return await handler(event, data)

        payload = None
        if isinstance(event, Message) and event.text and event.text.startswith("/start "):
            payload = event.text.split(maxsplit=1)[1].strip()[:40]
        text, kb = subscription.join_prompt(missing, payload)
        if isinstance(event, CallbackQuery):
            await event.answer("Avval kanallarga obuna bo'ling", show_alert=True)
        await bot.send_message(user.id, text, reply_markup=kb)
        return None
