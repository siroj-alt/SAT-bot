"""Asosiy menyu tugmalari. Tugma bosilganda har qanday yarim qolgan amal (FSM) bekor qilinadi."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import auth
import texts
from handlers import admin_main, enter_code, extras, materials, quiz

router = Router()

ACTIONS = {
    texts.BTN_TESTS: quiz.open_menu,
    texts.BTN_MATERIALS: materials.open_menu,
    texts.BTN_CODE: enter_code.open_prompt,
    texts.BTN_DAILY: extras.open_daily,
    texts.BTN_MISTAKES: quiz.open_mistakes,
    texts.BTN_RESULTS: extras.open_results,
    texts.BTN_RATING: extras.open_rating,
    texts.BTN_SCHEDULE: extras.open_schedule,
    texts.BTN_EXAM: extras.open_exam,
    texts.BTN_ASK: extras.open_ask,
    texts.BTN_INFO: extras.open_info,
    texts.BTN_ADMIN: admin_main.open_panel,
}


@router.message(F.text.in_(set(ACTIONS)))
async def menu_router(m: Message, state: FSMContext) -> None:
    if m.text == texts.BTN_ADMIN and not auth.is_admin(m.from_user.id):
        return
    await state.clear()
    await ACTIONS[m.text](m, state)
