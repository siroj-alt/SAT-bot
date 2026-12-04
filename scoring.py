"""Natijani hisoblash. Haqiqiy Digital SAT adaptiv bo'lgani uchun ball TAXMINIY."""


def percent(correct: int, total: int) -> int:
    return round(100 * correct / total) if total else 0


def estimate(section: str, correct: int, total: int) -> tuple[int | None, str]:
    """(taxminiy ball, shkala nomi). Bo'lim testi: 200-800, to'liq test: 400-1600."""
    if not total:
        return None, ""
    ratio = correct / total
    if section in ("rw", "math"):
        low, span, label = 200, 600, "200–800"
    else:
        low, span, label = 400, 1200, "400–1600"
    return low + round(ratio * span / 10) * 10, label
