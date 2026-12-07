"""Matndan savollarni o'qish.

Format (savollar `---` yoki bo'sh qator bilan ajratiladi):

    1. Savol matni
    A) variant
    B) variant
    C) variant
    D) variant
    Javob: B
    Izoh: nega B to'g'ri (ixtiyoriy)
    Mavzu: Algebra (ixtiyoriy)
"""
import re
from fractions import Fraction

OPT_RE = re.compile(r"^\s*\(?([A-Ea-e])[\)\.\:]\s*(.*)$")
ANS_RE = re.compile(
    r"^\s*(?:javob|to.?g.?ri\s+javob|answer|correct\s+answer|ответ)\s*[:\-=]\s*\(?([A-Ea-e1-5])\)?\s*\.?\s*$",
    re.I,
)
EXP_RE = re.compile(r"^\s*(?:izoh|tushuntirish|explanation)\s*[:\-]\s*(.*)$", re.I)
TOP_RE = re.compile(r"^\s*(?:mavzu|topic)\s*[:\-]\s*(.*)$", re.I)
SEP_RE = re.compile(r"^\s*-{3,}\s*$")
NUM_RE = re.compile(r"^\s*\d{1,3}\s*[\.\)]\s+")


def _new() -> dict:
    return {
        "text": [],
        "options": [],
        "answer": None,
        "expl": [],
        "topic": "",
        "mode": "text",
        "closed": False,
        "empty": True,
    }


def _validate(cur: dict) -> str | None:
    if not "".join(cur["text"]).strip():
        return "savol matni yo'q"
    if len(cur["options"]) < 2:
        return "kamida 2 ta variant (A, B, ...) kerak"
    if cur["answer"] is None:
        return "to'g'ri javob ko'rsatilmagan (Javob: B)"
    if cur["answer"] >= len(cur["options"]):
        return "javob harfi variantlar ichida yo'q"
    return None


def _pack(cur: dict) -> dict:
    return {
        "text": "\n".join(cur["text"]).strip(),
        "options": [o.strip() for o in cur["options"]],
        "correct": cur["answer"],
        "explanation": "\n".join(cur["expl"]).strip(),
        "topic": cur["topic"].strip(),
    }


def parse_questions(raw: str) -> tuple[list[dict], list[str]]:
    """(savollar, xatolar). Har bir savol: text, options, correct, explanation, topic."""
    questions: list[dict] = []
    errors: list[str] = []
    state = {"cur": _new(), "count": 0}

    def finalize() -> None:
        cur = state["cur"]
        state["cur"] = _new()
        if cur["empty"]:
            return
        state["count"] += 1
        err = _validate(cur)
        if err:
            errors.append(f"{state['count']}-savol: {err}")
        else:
            questions.append(_pack(cur))

    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if SEP_RE.match(line):
            finalize()
            continue
        if not line.strip():
            cur = state["cur"]
            if cur["answer"] is not None:
                cur["closed"] = True
            elif cur["mode"] == "text" and cur["text"]:
                cur["text"].append("")
            continue

        m_opt, m_ans = OPT_RE.match(line), ANS_RE.match(line)
        m_exp, m_top = EXP_RE.match(line), TOP_RE.match(line)
        cur = state["cur"]

        # Javobdan keyin kelgan oddiy qator / variant yangi savolni boshlaydi
        if cur["answer"] is not None and not (m_exp or m_top):
            continues_expl = cur["mode"] == "expl" and not cur["closed"] and not (m_opt or m_ans)
            if not continues_expl:
                finalize()
                cur = state["cur"]

        cur["empty"] = False
        if m_ans:
            g = m_ans.group(1)
            cur["answer"] = int(g) - 1 if g.isdigit() else ord(g.upper()) - 65
            cur["mode"] = "after"
            cur["closed"] = False
        elif m_exp:
            cur["expl"] = [m_exp.group(1)]
            cur["mode"] = "expl"
            cur["closed"] = False
        elif m_top:
            cur["topic"] = m_top.group(1)
        elif m_opt:
            cur["options"].append(m_opt.group(2))
            cur["mode"] = "opt"
        elif cur["mode"] == "opt" and cur["options"] and cur["answer"] is None:
            cur["options"][-1] += " " + line.strip()
        elif cur["mode"] == "expl":
            cur["expl"].append(line.strip())
        else:
            cur["text"].append(NUM_RE.sub("", line) if not cur["text"] else line)
    finalize()
    return questions, errors


# --------------------------------------------------------------------------- javoblar kaliti
class AnswerFormatError(ValueError):
    """Javoblar qatori noto'g'ri formatda."""


_CYR = str.maketrans("АВСЕавсе", "ABCEabce")  # kirill harflar lotinga o'xshash bo'lgani uchun almashtiriladi
MAX_KEY = 200
MAX_VALUE_LEN = 20

# Kalitdagi javob: variant indeksi (int: 0=A, 1=B...) yoki son javobning qabul qilinadigan shakllari (list[str])
KeyAnswer = int | list[str]
# O'quvchi javobi: variant indeksi (int) yoki matn (str)
UserAnswer = int | str

_MC_TOKEN = re.compile(r"^(\d{1,3})[.)\-:=]?([A-E])$")
_OPEN_TOKEN = re.compile(r"^(\d{1,3})[=:](.+)$")
_NUMBER = re.compile(r"^[-+]?(?:\d+/\d+|\d*\.\d+|\d+\.?)$")

KEY_HELP = (
    "Javoblarni shu ko'rinishlardan birida yuboring:\n"
    "• <code>1A 2B 3C 4D</code>\n"
    "• <code>1-A, 2-B, 3-C</code>\n"
    "• <code>ABCDABCD</code> (faqat harflar, tartib bilan)\n\n"
    "🔢 <b>Son javobli</b> savollar uchun <code>raqam=javob</code>:\n"
    "• <code>1A 2B 3=12 4=3/4 5=-0.5</code>\n"
    "• Bir javobni bir necha shaklda qabul qilish: <code>6=1/3|0.333|0.3333</code> "
    "(<code>|</code> bilan ajrating; <code>1/2</code> yozilsa <code>0.5</code> ham avtomatik to'g'ri hisoblanadi)"
)

USER_HELP = (
    "Javoblarni shu ko'rinishlardan birida yuboring:\n"
    "• <code>1A 2B 3C 4D</code>\n"
    "• <code>ABCDABCD</code> (faqat harflar, tartib bilan)\n"
    "• son javob: <code>3=12</code> yoki <code>4=3/4</code> (<code>0.75</code> deb yozsangiz ham bo'ladi)\n"
    "• aralash: <code>1A 2B 3=12 4=3/4</code>\n"
    "Son javobli savolni tugma bilan yechayotgan bo'lsangiz, faqat javobning o'zini yozing: <code>12</code>"
)


def _split(raw: str) -> list[str]:
    """Bo'sh joy, «;» va vergul bilan ajratadi (raqamlar orasidagi vergul o'nlik belgisi sifatida qoladi)."""
    t = raw.strip()
    t = re.sub(r"\s*\|\s*", "|", t)  # «1/2 | 0.5» -> «1/2|0.5»
    t = re.sub(r"(\d)\s*([=:])\s*", r"\1\2", t)  # «3 = 12» -> «3=12»
    return [p for p in re.split(r"\s+|;|,(?!\d)|(?<!\d),", t) if p]


def normalize_number(raw: str) -> str | None:
    """Son ko'rinishini tozalaydi: «−1,5» -> «-1.5». Son bo'lmasa None."""
    t = raw.strip().replace("−", "-").replace("–", "-").replace(",", ".")
    if not t or len(t) > MAX_VALUE_LEN or not _NUMBER.match(t):
        return None
    return t.lstrip("+")


def to_fraction(raw: str) -> Fraction | None:
    t = normalize_number(raw)
    if t is None:
        return None
    try:
        return Fraction(t)
    except (ValueError, ZeroDivisionError):
        return None


def is_correct_text(given: str, accepted: list[str]) -> bool:
    """Son javob to'g'rimi: 1/2 = 0.5 = .5 = 2/4; qo'shimcha shakllar ham (accepted) tekshiriladi."""
    g = to_fraction(given)
    if g is None:
        return False
    return any(g == to_fraction(a) for a in accepted)


def _letters_only(t: str) -> bool:
    return not re.search(r"[^A-E\s.\-,;]", t)


def _scan(raw: str, for_key: bool) -> tuple[str, list]:
    """('seq', [idx...]) yoki ('num', [(n, idx|[forms] yoki matn), ...])."""
    if not raw or not raw.strip():
        raise AnswerFormatError("Javoblar topilmadi.")
    t = raw.translate(_CYR).replace("−", "-")
    if not re.search(r"\d", t):
        u = t.upper()
        if not _letters_only(u):
            rest = re.sub(r"[A-E\s.\-,;]", "", u)
            raise AnswerFormatError(f"Faqat A–E harflari bo'lishi kerak (tushunarsiz: «{rest[:10]}»).")
        return "seq", [ord(ch) - 65 for ch in re.findall(r"[A-E]", u)]
    items: list[tuple[int, UserAnswer | list[str]]] = []
    for tok in _split(t):
        m = _MC_TOKEN.match(tok.upper())
        if m:
            items.append((int(m.group(1)), ord(m.group(2)) - 65))
            continue
        m = _OPEN_TOKEN.match(tok)
        if m:
            parts = [p for p in m.group(2).split("|") if p]
            forms = [normalize_number(p) for p in parts]
            if not parts or None in forms or (not for_key and len(forms) != 1):
                shown = m.group(2)[:15]
                raise AnswerFormatError(f"«{m.group(1)}-savol» javobi son bo'lishi kerak (masalan 12, 3/4, -0.5), «{shown}» emas.")
            forms = list(dict.fromkeys(forms))
            items.append((int(m.group(1)), forms if for_key else forms[0]))
            continue
        raise AnswerFormatError(
            f"Tushunarsiz: «{tok[:12]}». Test javobi: 1A, son javobi: 3=12 (javoblarni bo'sh joy bilan ajrating).")
    return "num", items


def parse_answer_key(raw: str) -> list[KeyAnswer]:
    """Admin kaliti: har bir savol uchun variant indeksi (0=A...) yoki son javob shakllari ro'yxati."""
    kind, items = _scan(raw, for_key=True)
    if kind == "seq":
        answers: list[KeyAnswer] = list(items)
    else:
        nums = [n for n, _ in items]
        if len(set(nums)) != len(nums):
            raise AnswerFormatError("Ba'zi raqamlar takrorlangan.")
        if sorted(nums) != list(range(1, len(nums) + 1)):
            raise AnswerFormatError("Raqamlar 1 dan boshlab ketma-ket bo'lishi kerak (1, 2, 3...).")
        answers = [a for _, a in sorted(items, key=lambda x: x[0])]
    if not answers:
        raise AnswerFormatError("Javoblar topilmadi.")
    if len(answers) > MAX_KEY:
        raise AnswerFormatError(f"Savollar {MAX_KEY} tadan oshmasligi kerak.")
    return answers


def options_for(answers: list[KeyAnswer]) -> int:
    """Variantlar soni: kamida 4 (A–D), kalitda E bo'lsa 5. Son javoblar hisobga olinmaydi."""
    return max([4] + [a + 1 for a in answers if isinstance(a, int)])


def parse_user_answers(raw: str, n: int, open_pos: set[int] | None = None) -> dict[int, UserAnswer]:
    """O'quvchi javoblari: {savol tartibi (0 dan): variant indeksi yoki son matni}. Qisman bo'lishi mumkin.

    open_pos — son javobli savollar o'rinlari (0 dan). Faqat harflardan iborat qisqa yozuv (ABCD) shunday
    testlarda mumkin emas, chunki harflar tartibini aniqlab bo'lmaydi.
    """
    open_pos = open_pos or set()
    kind, items = _scan(raw, for_key=False)
    if kind == "seq":
        if open_pos:
            raise AnswerFormatError("Bu testda son javobli savollar bor, shuning uchun raqam bilan yozing: 1A 2B 3=12")
        if len(items) > n:
            raise AnswerFormatError(f"Javoblar soni ({len(items)} ta) savollar sonidan ({n} ta) ko'p.")
        return dict(enumerate(items))
    result: dict[int, UserAnswer] = {}
    for num, val in items:
        if not 1 <= num <= n:
            raise AnswerFormatError(f"{num}-savol yo'q (testda {n} ta savol bor).")
        pos = num - 1
        if pos in open_pos and isinstance(val, int):
            raise AnswerFormatError(f"{num}-savol son javobli: <code>{num}=12</code> ko'rinishida yozing.")
        if pos not in open_pos and isinstance(val, str):
            raise AnswerFormatError(f"{num}-savolda variantlar bor: <code>{num}A</code> ko'rinishida yozing.")
        result[pos] = val
    return result
