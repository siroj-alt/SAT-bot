"""Adminlarni aniqlash."""
import config

_extra: set[int] = set()


def set_extra_admins(ids) -> None:
    _extra.clear()
    _extra.update(ids)


def add_extra(uid: int) -> None:
    _extra.add(uid)


def remove_extra(uid: int) -> None:
    _extra.discard(uid)


def is_admin(uid: int) -> bool:
    return uid in config.SUPER_ADMINS or uid in _extra


def all_admin_ids() -> set[int]:
    return set(config.SUPER_ADMINS) | set(_extra)


def extra_ids() -> list[int]:
    return sorted(_extra)
