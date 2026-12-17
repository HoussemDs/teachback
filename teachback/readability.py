"""Reading-level checks (Flesch-Kincaid grade), no external dependency."""
from __future__ import annotations

import re

_VOWELS = re.compile(r"[aeiouy]+")


def syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(_VOWELS.findall(w)))


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p for p in parts if re.search(r"[A-Za-z]", p)]


def fk_grade(text: str) -> float:
    sents = _sentences(text)
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", text)
    if not sents or not words:
        return 0.0
    syl = sum(syllables(w) for w in words)
    grade = 0.39 * (len(words) / len(sents)) + 11.8 * (syl / len(words)) - 15.59
    return round(max(grade, 0.0), 1)


def label(grade: float) -> str:
    if grade <= 6:
        return "easy (grade 6 or below)"
    if grade <= 8:
        return "fairly easy (grade 7 to 8)"
    if grade <= 12:
        return "hard (high school)"
    return "very hard (college level)"
