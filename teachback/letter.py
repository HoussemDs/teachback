"""Parse a discharge letter into numbered lines and sections.

Every later step (extraction, plain-language plan, quiz) refers back to
these line numbers, which is what makes each output sentence traceable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_DOSE_RE = re.compile(r"\d+(\.\d+)?\s*(mg|mcg|g|units?|ml|puffs?)\b", re.I)


@dataclass
class Line:
    no: int  # 1-based line number as shown to the user
    text: str
    section: str  # normalised section name, e.g. "MEDICATIONS"
    is_header: bool = False


@dataclass
class Letter:
    raw: str
    lines: list[Line] = field(default_factory=list)

    def get(self, no: int) -> Line | None:
        if 1 <= no <= len(self.lines):
            return self.lines[no - 1]
        return None

    def content_lines(self) -> list[Line]:
        return [l for l in self.lines if l.text.strip() and not l.is_header]

    def sections(self) -> dict[str, list[Line]]:
        out: dict[str, list[Line]] = {}
        for l in self.content_lines():
            out.setdefault(l.section, []).append(l)
        return out

    def quote(self, nos: list[int]) -> str:
        return " ".join(self.lines[n - 1].text.strip() for n in nos if self.get(n))


# Map many real-world header spellings onto a few canonical sections.
SECTION_ALIASES = [
    ("MEDICATIONS", r"medication|medicine|prescription|drugs?\b|meds\b"),
    ("WARNING_SIGNS", r"seek help|when to call|return precaution|warning|red flag|emergency|call your doctor|when to get help|danger"),
    ("FOLLOW_UP", r"follow[- ]?up|appointment|next visit|clinic visit"),
    ("DIAGNOSIS", r"diagnos|problem|reason for admission|condition"),
    ("COURSE", r"hospital course|history|summary of stay|course"),
    ("SELF_CARE", r"diet|activity|wound|instruction|care|blood sugar|lifestyle|exercise|hypoglyc|low blood sugar|self"),
]


def canonical_section(header: str) -> str:
    h = header.lower()
    for name, pat in SECTION_ALIASES:
        if re.search(pat, h):
            return name
    return "OTHER"


def _looks_like_header(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 60 or _DOSE_RE.search(t):
        return False
    if t.endswith(":") and len(t.split()) <= 6:
        return True
    letters = [c for c in t if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(t.split()) <= 7 and ":" not in t[:-1]:
        return True
    return False


# Exported notes often have headers inline: "DISCHARGE MEDICATIONS: , Seroquel ..."
# (MTSamples) or "follow-up: the patient will ..." (Asclepius). Put each header and
# each sentence on its own line so the line-based parser can read them.
_CAPS_HEADER_RE = re.compile(r"(?:^|(?<=[,.\n]))[ \t]*([A-Z][A-Z0-9 /&()'-]{2,60}):[ \t]*,?")
_LOWER_HEADER_RE = re.compile(r"^([a-z][a-z /&()'-]{2,50}):[ \t]+(?=\S)", re.M)
_SENTENCE_RE = re.compile(r"(?<=[.!?])[ \t]+(?=[A-Z0-9])|(?<=\.),(?=\S)")


def needs_normalising(raw: str) -> bool:
    inline_caps = len(re.findall(r":[ \t]*,", raw))
    return inline_caps >= 2 or len(_LOWER_HEADER_RE.findall(raw)) >= 2


def normalise(raw: str) -> str:
    text = _CAPS_HEADER_RE.sub(lambda m: f"\n{m.group(1).strip()}:\n", raw)
    text = _LOWER_HEADER_RE.sub(lambda m: f"{m.group(1).strip().upper()}:\n", text)
    out = []
    for line in text.splitlines():
        for part in _SENTENCE_RE.split(line):
            # re-join list numbers ("1.") that the sentence split cut off
            if out and re.fullmatch(r"\s*\d{1,2}\.", out[-1]):
                out[-1] = part.strip()
            elif part.strip(" ,"):
                out.append(part.strip(" ,"))
    return "\n".join(out)


def parse_letter(raw: str) -> Letter:
    dense = needs_normalising(raw)
    if dense:
        raw = normalise(raw)
    letter = Letter(raw=raw)
    section = "HEADER"
    for i, text in enumerate(raw.splitlines(), start=1):
        text = text.rstrip()
        is_header = _looks_like_header(text)
        if is_header and "discharge" in text.lower() and not text.strip().endswith(":"):
            # Document titles like "DISCHARGE SUMMARY - INTERNAL MEDICINE" are not sections.
            letter.lines.append(Line(no=i, text=text, section=section, is_header=True))
            continue
        if is_header:
            canon = canonical_section(text)
            # A title such as "DISCHARGE SUMMARY" does not start a real section.
            # In exported notes an unknown header (MENTAL STATUS, LABS) ends the previous section.
            section = canon if canon != "OTHER" or dense else section
        letter.lines.append(Line(no=i, text=text, section=section, is_header=is_header))
    return letter
