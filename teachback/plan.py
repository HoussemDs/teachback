"""Build the cited plain-language care plan."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .extract import SafetyPoint, drug_names
from .letter import Letter, Line
from .plain import glossary, template_for_point
from .readability import fk_grade
from .verify import check_sentence

PLAN_GROUPS = [
    ("why", "Why you were in the hospital", ["DIAGNOSIS", "COURSE"]),
    ("meds", "Your medicines", ["MEDICATIONS"]),
    ("home", "Taking care of yourself at home", ["SELF_CARE", "OTHER"]),
    ("visits", "Your appointments", ["FOLLOW_UP"]),
    ("help", "When to get help", ["WARNING_SIGNS"]),
]
KIND_GROUP = {"medication": "meds", "warning": "help", "follow_up": "visits"}

SYSTEM_PROMPT = """You turn hospital discharge letters into plain language for patients and families.
Rules:
1. Write in {language}, at about a grade {grade} reading level: short sentences (under 15 words), everyday words. Explain any medical word in simple terms.
2. Use ONLY facts from the numbered lines you are given. Never add a medicine, dose, number, time, reason or advice that is not in those lines.
3. Keep every medicine name, dose, number, time limit and warning exactly as written. Keep "do not", "stop" and "avoid" instructions.
4. Address the patient as "you". Start instructions with a verb when you can (Take, Stop, Call, Weigh).
5. Every sentence must list the line numbers it comes from.
Answer with JSON only, in this shape:
{{"sentences": [{{"text": "<one plain sentence about these lines>", "lines": [<line number>]}}]}}"""

SIMPLER = "Your sentences are still too hard. Rewrite them shorter and simpler, at a grade {grade} level, same rules, same JSON shape."


@dataclass
class PlanSentence:
    text: str
    lines: list[int]
    origin: str  # model | fallback | repair | rules
    issues: list[str] = field(default_factory=list)


@dataclass
class PlanSection:
    key: str
    title: str
    sentences: list[PlanSentence] = field(default_factory=list)
    rejected: list[PlanSentence] = field(default_factory=list)
    grade: float = 0.0


@dataclass
class Plan:
    sections: list[PlanSection]
    language: str
    engine: str

    def text(self) -> str:
        return " ".join(s.text for sec in self.sections for s in sec.sentences)

    def to_dict(self) -> dict:
        return asdict(self)

    def cited_lines(self, origins: tuple[str, ...] | None = None) -> set[int]:
        out: set[int] = set()
        for sec in self.sections:
            for s in sec.sentences:
                if origins is None or s.origin in origins:
                    out.update(s.lines)
        return out


def _group_lines(letter: Letter, points: list[SafetyPoint]) -> dict[str, list[Line]]:
    by_line_kind = {p.lines[0]: p.kind for p in points}
    groups: dict[str, list[Line]] = {k: [] for k, _, _ in PLAN_GROUPS}
    for line in letter.content_lines():
        if line.section == "HEADER":
            continue
        key = KIND_GROUP.get(by_line_kind.get(line.no, ""))
        if not key:
            key = next((k for k, _, secs in PLAN_GROUPS if line.section in secs), None)
        if key:
            groups[key].append(line)
    return groups


def _rules_sentences(lines: list[Line], points: list[SafetyPoint], origin: str) -> list[PlanSentence]:
    out = []
    for line in lines:
        pts = [p for p in points if line.no in p.lines]
        if pts:
            texts = [t for p in pts for t in template_for_point(p)]
        else:
            texts = [glossary(x.strip()) for x in re.split(r"(?<=\.)\s+", line.text.strip()) if x.strip()]
        out += [PlanSentence(t, [line.no], origin) for t in texts if t.strip()]
    return out


def _ask_model(backend, title: str, lines: list[Line], language: str, grade: int, previous: dict | None = None) -> list[dict]:
    numbered = "\n".join(f"[{l.no}] {l.text.strip()}" for l in lines)
    user = f"Section: {title}\nNumbered lines from the letter:\n{numbered}"
    system = SYSTEM_PROMPT.format(language=language, grade=grade)
    if previous is not None:
        import json as _json
        user += "\n\nYour previous answer:\n" + _json.dumps(previous) + "\n\n" + SIMPLER.format(grade=grade)
    data = backend.json(system, user) or {}
    items = data.get("sentences") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    clean = []
    for it in items:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text", "")).strip()
        raw_lines = it.get("lines") or it.get("source_lines") or []
        if isinstance(raw_lines, (int, str)):
            raw_lines = [raw_lines]
        nums = []
        for x in raw_lines:
            try:
                nums.append(int(str(x).strip().lstrip("L[").rstrip("]")))
            except ValueError:
                pass
        if text:
            clean.append({"text": text, "lines": nums})
    return clean


def _verify_model_output(items, letter, points, lines, drugs) -> tuple[list[PlanSentence], list[PlanSentence]]:
    allowed = {l.no for l in lines}
    accepted, rejected = [], []
    for it in items:
        chk = check_sentence(it["text"], it["lines"], letter, drugs, allowed)
        s = PlanSentence(it["text"], [n for n in it["lines"] if n in allowed], "model", chk.reasons)
        (accepted if chk.ok else rejected).append(s)
    return accepted, rejected


def build_plan(letter: Letter, points: list[SafetyPoint], backend=None, language: str = "English", target_grade: int = 6,
               on_section=None, keep_going: bool = False) -> Plan:
    """on_section(section) is called as each section is finished (for live updates on slow phones).
    keep_going=True: a model error in one section keeps the rule sentences for it instead of raising."""
    groups = _group_lines(letter, points)
    drugs = drug_names(points)
    sections: list[PlanSection] = []
    for key, title, _ in PLAN_GROUPS:
        lines = groups[key]
        if not lines:
            continue
        sec = PlanSection(key, title)
        if backend is None:
            sec.sentences = _rules_sentences(lines, points, "rules")
        else:
            try:
                items = _ask_model(backend, title, lines, language, target_grade)
            except Exception:  # noqa: BLE001
                if not keep_going:
                    raise
                items = []
            if not items and keep_going:
                sec.sentences = _rules_sentences(lines, points, "fallback")
                sec.grade = fk_grade(" ".join(s.text for s in sec.sentences))
                sections.append(sec)
                if on_section:
                    on_section(sec)
                continue
            accepted, rejected = _verify_model_output(items, letter, points, lines, drugs)
            grade = fk_grade(" ".join(s.text for s in accepted)) if accepted else 99
            if accepted and grade > target_grade + 2 and language.lower() == "english":
                items2 = _ask_model(backend, title, lines, language, target_grade, previous={"sentences": items})
                acc2, rej2 = _verify_model_output(items2, letter, points, lines, drugs)
                covered1 = {n for s in accepted for n in s.lines}
                covered2 = {n for s in acc2 for n in s.lines}
                if acc2 and covered2 >= covered1 and fk_grade(" ".join(s.text for s in acc2)) < grade:
                    accepted, rejected = acc2, rej2
            sec.sentences = list(accepted)
            sec.rejected = rejected
            # Replace each rejected sentence with the rule-based rewrite of its lines.
            covered = {n for s in sec.sentences for n in s.lines}
            for r in rejected:
                missing = [l for l in lines if l.no in r.lines and l.no not in covered]
                sec.sentences += _rules_sentences(missing, points, "fallback")
                covered.update(l.no for l in missing)
            # Coverage repair: every safety point must appear in the plan.
            for p in points:
                if p.kind == "diagnosis" or p.lines[0] not in {l.no for l in lines}:
                    continue
                if p.lines[0] not in covered:
                    sec.sentences += [PlanSentence(t, p.lines, "repair") for t in template_for_point(p)]
                    covered.add(p.lines[0])
            sec.sentences.sort(key=lambda s: min(s.lines) if s.lines else 0)
        sec.grade = fk_grade(" ".join(s.text for s in sec.sentences))
        sections.append(sec)
        if on_section:
            on_section(sec)
    engine = backend.name if backend is not None else "rules only (no model)"
    return Plan(sections, language, engine)
