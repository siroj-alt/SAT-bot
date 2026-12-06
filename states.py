"""FSM holatlari."""
from aiogram.fsm.state import State, StatesGroup


class Ask(StatesGroup):
    text = State()


class Exam(StatesGroup):
    date = State()
    target = State()


class Search(StatesGroup):
    query = State()


class TeacherReply(StatesGroup):
    text = State()


class NewTest(StatesGroup):
    title = State()
    section = State()
    topic = State()
    minutes = State()


class EditTest(StatesGroup):
    value = State()


class AddQ(StatesGroup):
    active = State()


class NewCat(StatesGroup):
    title = State()


class NewMat(StatesGroup):
    content = State()
    title = State()
    date = State()
    protect = State()
    code = State()


class EnterCode(StatesGroup):
    code = State()


class EditCode(StatesGroup):
    value = State()


class AttachFile(StatesGroup):
    file = State()


class SetKey(StatesGroup):
    key = State()


class AddChannel(StatesGroup):
    ident = State()
    link = State()


class EditChannelLink(StatesGroup):
    link = State()


class Broadcast(StatesGroup):
    content = State()
    confirm = State()


class AddAdmin(StatesGroup):
    ident = State()


class EditSetting(StatesGroup):
    value = State()
