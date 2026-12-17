"""Deterministic extraction of safety points from a parsed letter.

This layer needs no model. It finds the facts a patient must not get wrong:
medication changes, warning signs, follow-up appointments and self-care
rules, each tied to the line numbers it came from. The checklist it builds
is what the plain-language plan is measured against and what the quiz asks.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .letter import Letter, Line

DOSE_RE = re.compile(
    r"(\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?\s*(?:mg|mcg|g|units?|ml|puffs?)\b|\d+/\d+\b|(?:one|two|1|2) (?:inhalations?|puffs?|tablets?|capsules?))",
    re.I,
)
STATUS_PREFIX = re.compile(r"^\s*(new|changed?|continue[ds]?|stopped|stop|held|hold|discontinued)\s*:\s*", re.I)


@dataclass
class SafetyPoint:
    id: str
    kind: str  # medication | warning | follow_up | self_care | diagnosis
    priority: str  # high | medium | low
    lines: list[int]
    summary: str
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- medications

def _status(prefix: str | None, text: str) -> str:
    p = (prefix or "").lower()
    t = text.lower()
    if p.startswith("new") or re.search(r"\b(start|begin|new)\b", t) and not p:
        return "new"
    if p.startswith("change") or re.search(r"\b(increased|decreased|reduced|replaced|changed)\b", t):
        return "changed"
    if p.startswith(("stop", "held", "hold", "discontinued")) or re.search(r"^\s*(stop|discontinue)", t):
        return "stopped"
    if p.startswith("continue"):
        return "continue"
    return "continue"


def frequency_phrase(text: str) -> str:
    t = text.lower()
    parts = []
    m = re.search(r"every (\d+) hours", t)
    if re.search(r"\b(three times (a|per) day|three times daily|tid)\b", t):
        parts.append("three times a day")
    elif re.search(r"\b(twice (a|per) day|twice daily|two times (a|per) day|bid)\b", t):
        parts.append("twice a day")
    elif m:
        parts.append(f"every {m.group(1)} hours")
    elif re.search(r"\b(at bedtime|qhs|at night)\b", t):
        parts.append("once a day at bedtime")
    elif re.search(r"\b(once daily|once a day|daily|every day|qd)\b", t):
        parts.append("once a day" + (" in the morning" if "morning" in t else ""))
    if re.search(r"\b(as needed|prn|if needed)\b", t):
        parts.append("only when needed")
    return ", ".join(parts)


def _route(text: str) -> str:
    t = text.lower()
    if re.search(r"\bpo\b|by mouth|orally", t):
        return "by mouth"
    if "subcutaneous" in t:
        return "as a shot under the skin"
    if re.search(r"inhal|puff", t):
        return "with your inhaler"
    return ""


def _duration(text: str) -> str:
    m = re.search(r"for (\d+) (more )?(days?|weeks?)", text, re.I)
    return f"for {m.group(1)} {m.group(2) or ''}{m.group(3)}".replace("  ", " ") if m else ""


def _purpose(text: str) -> str:
    m = re.search(r"\b(to prevent [^.]+|for (?:severe |mild )?(?:pain|wheezing|nausea|sleep)[^.]*)", text, re.I)
    return m.group(1).strip() if m else ""


def parse_medication(line: Line) -> dict | None:
    text = line.text.strip()
    m = STATUS_PREFIX.match(text)
    prefix = m.group(1) if m else None
    body = text[m.end():] if m else text
    if not body:
        return None
    status = _status(prefix, body)
    old_name = ""
    rep = re.search(r"^(.*?)\s+replaced by\s+([A-Za-z][\w-]*(?: [A-Za-z][\w-]*)?)", body, re.I)
    if rep:
        old_name, name = rep.group(1).strip(), rep.group(2).strip()
        name = re.sub(r"\s+\d.*$", "", name)
    else:
        name_m = re.match(r"([A-Za-z][A-Za-z\-]*(?: [a-z][a-z\-]*)?)", body)
        if not name_m:
            return None
        name = name_m.group(1)
        # keep a second word only when it is part of the drug name ("Insulin glargine", "Metoprolol succinate")
        words = name.split()
        if len(words) == 2 and re.match(r"(increased|decreased|replaced|inhaler|tablet|pill)", words[1], re.I):
            name = words[0]
    old_dose = new_dose = strength = ""
    ch = re.search(r"from ([\d./]+\s*\w+) to ([\d./]+\s*\w+)", body, re.I)
    if ch:
        old_dose, new_dose = ch.group(1), ch.group(2)
    else:
        count = re.search(r"\b(?:one|two|1|2) (?:inhalations?|puffs?|tablets?|capsules?)\b", body, re.I)
        d = DOSE_RE.search(body)
        new_dose = count.group(0) if count else (d.group(1) if d else "")
        strength = d.group(1) if (count and d and d.group(1) != count.group(0)) else ""
    return {
        "name": name.strip().rstrip("."),
        "old_name": old_name,
        "status": status,
        "dose": new_dose,
        "old_dose": old_dose,
        "strength": strength,
        "frequency": frequency_phrase(body),
        "route": _route(body),
        "duration": _duration(body),
        "purpose": _purpose(body),
        "raw": text,
    }


def _is_med_line(line: Line) -> bool:
    t = line.text
    if STATUS_PREFIX.match(t):
        return True
    return line.section == "MEDICATIONS" and bool(DOSE_RE.search(t))


# ---------------------------------------------------------------- warnings

WARN_RE = re.compile(r"call 911|emergency (room|department)|go to the (er|emergency)|call your (doctor|surgeon|nurse|clinic)|seek (medical|immediate)", re.I)


def parse_warning(line: Line) -> dict | None:
    t = line.text.strip()
    if not (WARN_RE.search(t) or line.section == "WARNING_SIGNS"):
        return None
    tl = t.lower()
    level = "emergency" if re.search(r"911|emergency", tl) else "call_doctor"
    who = "surgeon" if "surgeon" in tl else "doctor"
    m = re.search(r"\bif (.+?)\.?$", t, re.I)
    symptoms = m.group(1) if m else t
    return {"level": level, "who": who, "symptoms": symptoms.strip().rstrip("."), "raw": t}


# ---------------------------------------------------------------- follow-ups

WHEN_RE = re.compile(r"\b(in|within) (\d+) (days?|weeks?|months?)\b", re.I)


def parse_follow_up(line: Line) -> dict | None:
    t = line.text.strip()
    if line.section != "FOLLOW_UP" and not (re.search(r"follow[- ]?up|appointment", t, re.I) and WHEN_RE.search(t)):
        return None
    m = WHEN_RE.search(t)
    when = f"{m.group(1).lower()} {m.group(2)} {m.group(3)}" if m else ""
    what = t[: m.start()].strip().rstrip(",") if m else t.rstrip(".")
    return {"what": what, "when": when, "raw": t}


# ---------------------------------------------------------------- main entry

def extract_points(letter: Letter) -> list[SafetyPoint]:
    points: list[SafetyPoint] = []
    counters: dict[str, int] = {}

    def add(kind: str, priority: str, line: Line, summary: str, data: dict) -> None:
        counters[kind] = counters.get(kind, 0) + 1
        points.append(SafetyPoint(f"{kind}-{counters[kind]}", kind, priority, [line.no], summary, data))

    for line in letter.content_lines():
        if line.section == "HEADER":
            continue
        if _is_med_line(line):
            med = parse_medication(line)
            if med:
                prio = "medium" if med["status"] == "continue" else "high"
                add("medication", prio, line, f"{med['status'].upper()}: {med['name']} {med['dose']} {med['frequency']}".strip(), med)
                continue
        w = parse_warning(line)
        if w:
            add("warning", "high", line, f"{w['level']}: {w['symptoms']}", w)
            continue
        f = parse_follow_up(line)
        if f:
            add("follow_up", "medium", line, f"{f['what']} {f['when']}".strip(), f)
            continue
        if line.section == "SELF_CARE":
            tl = line.text.lower()
            prio = "high" if re.search(r"\b(do not|don't|never|avoid|if your|below|above|more than|less than|limit)\b", tl) else "medium"
            add("self_care", prio, line, line.text.strip(), {"raw": line.text.strip()})
        elif line.section == "DIAGNOSIS":
            add("diagnosis", "low", line, line.text.strip(), {"raw": line.text.strip()})
    return points


def drug_names(points: list[SafetyPoint]) -> list[str]:
    names = []
    for p in points:
        if p.kind == "medication":
            for key in ("name", "old_name"):
                n = p.data.get(key)
                if n:
                    names.append(n.split()[0].lower())
    return sorted(set(names))
