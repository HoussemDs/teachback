"""Grounding checks for model-written sentences.

A plain-language sentence is accepted only if it cites real lines of the
letter and does not introduce anything those lines do not support:
  - every number in the sentence appears in the cited lines,
  - every medicine named in the sentence appears in the cited lines,
  - a warning word in the source ("do not", "stop", "avoid") is not lost.
Rejected sentences are replaced by the rule-based rewrite of the same lines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .letter import Letter

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
NEG_SRC = re.compile(r"\b(do not|don't|not|stop|stopped|avoid|never|no)\b", re.I)
NEG_OUT = re.compile(r"\b(not|don't|do not|stop|avoid|never|no|without|instead)\b|n't\b|\bne\b|\bnicht\b|\bkein|\bnunca\b|\bno\b|\bpas\b|\barr[eê]t|\bjamais\b|\b[ée]vite[zr]?\b|\bevit[ea]r?\b|\bdej[ea]r? de\b|\bsin\b|\bsans\b", re.I)

# Common drug-name endings, to catch a medicine the model brings in from nowhere.
DRUG_LIKE = re.compile(
    r"\b[a-z]{3,}(?:pril|sartan|olol|statin|farin|xaban|gatran|cillin|mycin|cycline|floxacin|prazole|azole|tidine|"
    r"gliptin|gliflozin|glutide|formin|izide|profen|codone|morphine|nisone|olone|sonide|terol|tropium|semide|thiazide|"
    r"dipine|zepam|zolam|oxetine|traline|triptan|tiapine|pidem|parin|olast|vudine|navir)\b",
    re.I,
)

WORD_NUMBERS = {
    "once": "1", "one": "1", "twice": "2", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "half": "0.5",
    "bid": "2", "tid": "3", "qid": "4", "daily": "1", "week": "7",
}


def numbers_in(text: str) -> set[str]:
    nums = {n.replace(",", ".").rstrip("0").rstrip(".") if "." in n or "," in n else n for n in NUM_RE.findall(text)}
    return nums


def allowed_numbers(source: str) -> set[str]:
    nums = numbers_in(source)
    low = source.lower()
    for word, num in WORD_NUMBERS.items():
        if re.search(r"\b" + word + r"\b", low):
            nums.add(num)
    if re.search(r"911|emergency", low):
        nums.add("911")
    # "every 4 hours" -> allow "4" already; "3000 mg in 24 hours" -> 24 is present
    return nums


@dataclass
class Check:
    ok: bool
    reasons: list[str] = field(default_factory=list)


_SKIP = {"taking", "take", "using", "your", "this", "that", "with", "until", "from", "unless", "have", "drink", "eating", "doing"}


def _warning_kept(low_src: str, text: str) -> bool:
    """The negation must sit just before the thing it forbids, not anywhere in the sentence."""
    targets: set[str] = set()
    for m in re.finditer(r"\b(?:do not|don't|stop|avoid|never)\b\W+((?:\w+\W+){0,3})", low_src):
        targets |= {w for w in re.findall(r"[a-z]{4,}", m.group(1)) if w not in _SKIP}
    present = [t for t in targets if re.search(r"\b" + re.escape(t[:5]), text, re.I)]
    if not present:
        return bool(NEG_OUT.search(text))
    return all(re.search(r"(?:" + NEG_OUT.pattern + r")(?:\W+\w+){0,5}?\W+" + re.escape(t[:5]), text, re.I) for t in present)


def check_sentence(text: str, cited: list[int], letter: Letter, drug_names: list[str], allowed_lines: set[int] | None = None) -> Check:
    reasons = []
    valid = [n for n in cited if letter.get(n) and letter.get(n).text.strip()]
    if allowed_lines is not None:
        valid = [n for n in valid if n in allowed_lines]
    if not valid:
        return Check(False, ["no valid citation"])
    source = letter.quote(valid)
    extra_nums = numbers_in(text) - allowed_numbers(source)
    if extra_nums:
        reasons.append(f"number not in source: {', '.join(sorted(extra_nums))}")
    low_text, low_src = text.lower(), source.lower()
    for d in drug_names:
        if re.search(r"\b" + re.escape(d) + r"\b", low_text) and d not in low_src:
            reasons.append(f"medicine not in cited line: {d}")
    for m in DRUG_LIKE.finditer(low_text):
        if m.group(0) not in low_src:
            reasons.append(f"medicine not in cited line: {m.group(0)}")
    if NEG_SRC.search(source) and re.search(r"\b(do not|don't|stop|avoid|never)\b", low_src) and not _warning_kept(low_src, text):
        reasons.append("lost a warning word (do not / stop / avoid)")
    if len(text.split()) < 2:
        reasons.append("too short")
    reasons = list(dict.fromkeys(reasons))
    return Check(not reasons, reasons)
