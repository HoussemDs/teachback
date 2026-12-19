"""Photo of a letter to text.

Order of preference:
1. The connected vision model (MedGemma 2 reads images natively).
2. RapidOCR on CPU, if installed (pip install rapidocr onnxruntime).
"""
from __future__ import annotations

import re
from functools import lru_cache


def clean_transcript(text: str) -> str:
    """Vision models answer in markdown; the letter parser wants plain lines."""
    out = []
    for line in text.splitlines():
        if line.strip().startswith("```"):
            continue
        line = re.sub(r"^\s*(?:#{1,6}\s+|[-*\u2022]\s+)", "", line)
        line = line.replace("**", "").replace("__", "").rstrip()
        out.append(_fix_dose_digits(line))
    return "\n".join(out).strip()


_DOSE_UNIT = r"(?=\s*(?:mg|mcg|µg|ug|g|ml|units?|tablets?|capsules?|puffs?|inhalations?)\b)"
_LETTER_FOR_DIGIT = {"S": "5", "s": "5", "O": "0", "o": "0", "l": "1", "I": "1", "Z": "2", "B": "8"}


def _fix_dose_digits(line: str) -> str:
    """OCR often reads '5 mg' as 'S mg' and '10' as 'lO'. Only digits before a dose unit are changed."""
    def fix(m: re.Match) -> str:
        return "".join(_LETTER_FOR_DIGIT.get(c, c) for c in m.group(0))

    return re.sub(r"(?<![A-Za-z])[SsOolIZB]{1,3}" + _DOSE_UNIT, fix, line)


def image_to_text(path: str, backend=None) -> tuple[str, str]:
    if backend is not None:
        try:
            text = clean_transcript(backend.transcribe_image(path))
            if text.strip():
                return text, f"Read by {backend.model}"
        except Exception as e:  # noqa: BLE001
            err = str(e)
        else:
            err = "empty answer"
    else:
        err = "no model connected"
    try:
        from rapidocr import RapidOCR  # type: ignore

        out = _cpu_engine()(path)
        lines = list(getattr(out, "txts", None) or [])
        if lines:
            return clean_transcript("\n".join(lines)), "Read by RapidOCR on CPU"
    except Exception as e:  # noqa: BLE001
        err += f"; RapidOCR not available ({e.__class__.__name__})"
    return "", f"Could not read the photo: {err}. Paste the letter text instead."


@lru_cache(maxsize=1)
def _cpu_engine():
    from rapidocr import RapidOCR  # type: ignore

    return RapidOCR()
