"""Teach-back quiz built from the safety checklist.

Questions are generated from extracted facts, not invented by a model, so
every correct answer is traceable to a line of the letter. A wrong answer
returns the plain sentence and the original line, and marks the point for
the nurse to go over before the patient leaves.
"""
from __future__ import annotations

import random
import re
from dataclasses import asdict, dataclass, field

from .extract import SafetyPoint
from .plain import glossary
from .plan import Plan

FREQS = ["once a day", "twice a day", "three times a day", "every 6 hours", "once a week", "only when needed"]
TIMES = ["in 3 days", "in 7 days", "in 2 weeks", "in 1 month", "in 6 weeks", "only if you feel worse"]


@dataclass
class Question:
    id: str
    point_id: str
    kind: str
    prompt: str
    options: list[str]
    answer: str
    explain: str
    lines: list[int]
    keywords: list[str] = field(default_factory=list)  # for free-text teach-back grading

    def to_dict(self) -> dict:
        return asdict(self)


def _days(text: str) -> float | None:
    m = re.search(r"(\d+) (day|week|month)", text)
    if not m:
        return None
    return int(m.group(1)) * {"day": 1, "week": 7, "month": 30}[m.group(2)]


def _too_close(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    if a == b or a in b or b in a:
        return True
    da, db = _days(a), _days(b)
    return da is not None and da == db


def _shuffle(correct: str, wrong: list[str], seed: str) -> list[str]:
    opts = [correct] + [w for w in dict.fromkeys(wrong) if w and not _too_close(w, correct)][:3]
    random.Random(seed).shuffle(opts)
    return opts


def _plain_for(plan: Plan, point: SafetyPoint) -> str:
    sents = [s.text for sec in plan.sections for s in sec.sentences if set(point.lines) & set(s.lines)]
    return " ".join(sents[:3])


def _norm_when(when: str) -> str:
    m = re.match(r"(in|within) (\d+) (\w+)", when)
    if not m:
        return when
    n, unit = m.group(2), m.group(3)
    unit = unit if n != "1" else unit.rstrip("s")
    return f"in {n} {unit}"


def make_quiz(points: list[SafetyPoint], plan: Plan, max_questions: int = 6) -> list[Question]:
    qs: list[Question] = []

    def add(p: SafetyPoint, kind: str, prompt: str, correct: str, wrong: list[str], keywords: list[str]):
        qs.append(Question(f"q{len(qs) + 1}", p.id, kind, prompt, _shuffle(correct, wrong, p.id), correct,
                           _plain_for(plan, p), p.lines, keywords))

    warnings = [p for p in points if p.kind == "warning"]
    emerg = [p for p in warnings if p.data["level"] == "emergency"]
    doctor = [p for p in warnings if p.data["level"] != "emergency"]
    meds = [p for p in points if p.kind == "medication"]
    stopped = [p for p in meds if p.data["status"] == "stopped"]
    changed = [p for p in meds if p.data["status"] == "changed"]
    new = [p for p in meds if p.data["status"] == "new"]
    follow = [p for p in points if p.kind == "follow_up" and p.data.get("when")]

    for p in emerg[:1]:
        add(p, "warning", f"What should you do if {_g(p.data['symptoms'])}?",
            "Call 911 or go to the emergency department right away",
            ["Wait until your next appointment", "Take an extra dose of your medicine", "Rest and check again tomorrow"],
            ["911", "emergency", "ambulance"])
    for p in doctor[:1]:
        who = p.data["who"]
        add(p, "warning", f"What should you do if {_g(p.data['symptoms'])}?",
            f"Call your {who} the same day",
            ["Do nothing, this is normal after a hospital stay", "Take an extra dose of your medicine", "Wait until your next appointment"],
            ["call", who, "doctor", "nurse", "clinic"])
    for p in stopped[:1]:
        n = p.data["name"]
        add(p, "medication", f"Your letter talks about {n}. What should you do with it now?",
            f"Stop taking {n}", [f"Keep taking {n} as before", f"Take {n} only on bad days", f"Take half the usual amount of {n}"],
            ["stop", "not take", "don't take", "no more"])
    for p in changed[:1]:
        d = p.data
        if d["old_dose"] and d["dose"]:
            add(p, "medication", f"What is your new dose of {d['name']}?", f"{d['dose']}",
                [d["old_dose"], _scale(d["dose"], 2), _scale(d["dose"], 0.5)], [d["dose"].split()[0]])
        elif d["old_name"]:
            add(p, "medication", f"Which inhaler or medicine should you use now instead of your old {d['old_name']}?",
                d["name"], [d["old_name"], "Both of them together", "None, stop all inhalers"], [d["name"].split("-")[0].lower()])
    for p in new[:2]:
        d = p.data
        if d["frequency"]:
            add(p, "medication", f"How often should you take your new medicine, {d['name']}?", d["frequency"],
                FREQS, d["frequency"].split()[:2])
    for p in follow[:1]:
        when = _norm_when(p.data["when"])
        what = glossary(p.data["what"])
        add(p, "follow_up", f"When is this follow-up: {what}?", when, TIMES, when.split()[1:2])

    # Order: emergencies first, then medicines, then visits; cap the length.
    return qs[:max_questions]


def _g(text: str) -> str:
    out = glossary(text)
    return out[0].lower() + out[1:] if out else out


def _scale(dose: str, factor: float) -> str:
    m = re.match(r"([\d.]+)\s*(.*)", dose)
    if not m:
        return dose
    v = float(m.group(1)) * factor
    v_str = str(int(v)) if v == int(v) else f"{v:g}"
    return f"{v_str} {m.group(2)}".strip()


@dataclass
class Grade:
    question_id: str
    correct: bool
    given: str
    feedback: str


def grade_choice(q: Question, given: str | None) -> Grade:
    ok = bool(given) and given.strip().lower() == q.answer.strip().lower()
    if ok:
        fb = "Correct."
    else:
        fb = f"Not quite. The right answer is: {q.answer}. In plain words: {q.explain}"
    return Grade(q.id, ok, given or "", fb)


_NEGATED = re.compile(r"\b(not|never|no|without|wait|ignore|nothing|won't|wouldn't|don't|dont)\b|n't\b", re.I)


def grade_free_text(q: Question, answer: str, backend=None) -> Grade:
    """Teach-back in the patient's own words. Keywords first; a model can judge when available."""
    a = (answer or "").lower()
    hit = any(k.lower() in a for k in q.keywords if k)
    if q.kind == "warning" and _NEGATED.search(a):
        hit = False  # "I would not call 911" contains the keyword but gets the answer wrong
    if backend is not None and answer.strip():
        try:
            verdict = backend.json(
                "You check whether a patient understood one discharge instruction. Reply with JSON {\"understood\": true or false, \"missing\": \"what they missed, in one short sentence\"}.",
                f"Instruction (correct answer): {q.answer}\nPlain explanation: {q.explain}\nQuestion: {q.prompt}\nPatient's answer: {answer}",
                max_tokens=200,
            ) or {}
            if isinstance(verdict.get("understood"), bool):
                hit = verdict["understood"] and not (q.kind == "warning" and _NEGATED.search(a))
                if not hit and verdict.get("missing"):
                    return Grade(q.id, False, answer, f"Let's go over this again: {verdict['missing']} {q.explain}")
        except Exception:  # noqa: BLE001 - fall back to keywords
            pass
    if hit:
        return Grade(q.id, True, answer, "Good, that matches your letter.")
    return Grade(q.id, False, answer, f"Let's go over this again. The answer is: {q.answer}. {q.explain}")
