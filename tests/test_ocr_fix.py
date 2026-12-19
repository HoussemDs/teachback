import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from teachback.ocr import clean_transcript  # noqa: E402


def test_letter_read_as_digit_before_dose_unit_is_fixed():
    assert clean_transcript("CONTINUE: Warfarin S mg PO daily.") == "CONTINUE: Warfarin 5 mg PO daily."
    assert clean_transcript("Take lO units at bedtime") == "Take 10 units at bedtime"


def test_ordinary_words_are_not_changed():
    assert clean_transcript("Do not stop, Sit still.") == "Do not stop, Sit still."
    assert clean_transcript("Metformin 1000 mg PO twice daily") == "Metformin 1000 mg PO twice daily"
