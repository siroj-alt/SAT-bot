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
