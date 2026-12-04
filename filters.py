from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject

import auth


class IsAdmin(BaseFilter):
    async def __call__(self, event: TelegramObject) -> bool:
        user = getattr(event, "from_user", None)
        return bool(user and auth.is_admin(user.id))
