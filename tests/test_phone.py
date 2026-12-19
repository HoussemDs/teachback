"""Changes made for the phone app: live section updates, Spanish warnings, spoken summary in FR/ES."""
import datetime as dt
from pathlib import Path

from teachback import tracker
from teachback.pipeline import run
from teachback.verify import NEG_OUT

LETTER = (Path(__file__).parent.parent / "samples" / "01_heart_failure.txt").read_text()


class Boom:
    name = "broken model"
    calls = 0

    def json(self, system, user, max_tokens=1200):
        raise TimeoutError("too slow")


def test_on_section_called_per_section():
    seen = []
    r = run(LETTER, on_section=lambda s: seen.append(s.key))
    assert seen == [s.key for s in r.plan.sections]
    seen = []
    r = run(LETTER, backend=Boom(), on_section=lambda s: seen.append(s.key), keep_going=True)
    assert seen == [s.key for s in r.plan.sections]


def test_keep_going_falls_back_to_rules():
    r = run(LETTER, backend=Boom(), keep_going=True)
    assert r.metrics["coverage_final_pct"] == 100.0
    assert all(s.origin == "fallback" for sec in r.plan.sections for s in sec.sentences)


def test_model_error_still_raises_by_default():
    try:
        run(LETTER, backend=Boom())
    except TimeoutError:
        return
    raise AssertionError("expected the error to reach the caller")


def test_spanish_and_french_warnings_are_kept():
    for s in ["Evite el ibuprofeno.", "Deje de tomar ibuprofeno.", "No tome ibuprofeno.",
              "Évitez l'ibuprofène.", "Ne prenez jamais d'ibuprofène."]:
        assert NEG_OUT.search(s), s


def test_spoken_summary_languages():
    r = run(LETTER)
    tr = tracker.build(r.points)
    start = dt.date(2026, 12, 1)
    day = dt.date(2026, 12, 3)
    en = tracker.spoken_summary(tr, start, day)
    fr = tracker.spoken_summary(tr, start, day, "fr")
    es = tracker.spoken_summary(tr, start, day, "es")
    assert en.startswith("Today is Thursday, December 3.")
    assert fr.startswith("Nous sommes le jeudi 3 décembre.") and "911" in fr
    assert es.startswith("Hoy es jueves 3 de diciembre.") and "911" in es
    assert tracker.spoken_summary(tr, start, day, "de") == en
