"""SAT bot: ishga tushirish nuqtasi."""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import auth
import config
import db
import jobs
from handlers import (admin_channels, admin_codes, admin_main, admin_materials, admin_tests, common, enter_code, extras, materials,
                      menu, quiz)
from middlewares import UserAndSubMiddleware


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylga yoki muhit o'zgaruvchisiga yozing.")
    if not config.SUPER_ADMINS:
        logging.warning("ADMIN_IDS bo'sh — admin panelga hech kim kira olmaydi!")

    db.init(config.DB_PATH)
    auth.set_extra_admins(await db.load_admins())

    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())

    guard = UserAndSubMiddleware()
    dp.message.outer_middleware(guard)
    dp.callback_query.outer_middleware(guard)

    # Tartib muhim: avval /start, /cancel va menyu tugmalari (ular yarim qolgan amalni bekor qiladi),
    # keyin tugmalar (callback) va holatga bog'liq (FSM) ishlovchilar.
    for r in (common.router, menu.router, quiz.router, materials.router, extras.router,
              admin_main.router, admin_channels.router, admin_codes.router, admin_tests.router,
              admin_materials.router,
              enter_code.router):  # enter_code ENG OXIRIDA: u holatsiz matnni ushlaydi
        dp.include_router(r)

    await bot.delete_webhook(drop_pending_updates=False)
    me = await bot.get_me()
    logging.info("Bot ishga tushdi: @%s", me.username)

    tasks = [asyncio.create_task(jobs.expire_loop(bot)), asyncio.create_task(jobs.scheduler_loop(bot))]
    try:
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
