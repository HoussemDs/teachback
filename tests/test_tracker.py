import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from teachback import tracker as T  # noqa: E402
from teachback.extract import extract_points  # noqa: E402
from teachback.letter import parse_letter  # noqa: E402


def test_dose_times_follow_the_letter_wording():
    assert T.dose_times("twice a day") == ["08:00", "20:00"]
    assert T.dose_times("three times a day") == ["08:00", "14:00", "20:00"]
    assert T.dose_times("once a day at bedtime") == ["22:00"]
    assert T.dose_times("every 8 hours") == ["06:00", "14:00", "22:00"]
    assert T.dose_times("only when needed") == []
    assert T.dose_times("") == []


def test_bedtime_and_morning():
    assert T.dose_times("bedtime") == ["22:00"]
    assert T.dose_times("once a day in the morning") == ["08:00"]


def test_duration_and_follow_up_waits():
    assert T.duration_days("for 7 days") == 7
    assert T.duration_days("for 2 more weeks") == 14
    assert T.duration_days("") is None
    assert T.when_days("in 1 week") == 7
    assert T.when_days("in 2 weeks") == 14
    assert T.when_days("in 3 days") == 3
    assert T.when_days("soon") is None


def test_discharge_date_both_formats_and_fallback():
    default = dt.date(2030, 1, 1)
    assert T.discharge_date("Discharge date: 08/21/2026", default) == dt.date(2026, 8, 21)
    assert T.discharge_date("Discharge date: 2026-03-15", default) == dt.date(2026, 3, 15)
    assert T.discharge_date("Discharge date: 02/31/2026", default) == default
    assert T.discharge_date("no date here", default) == default


def test_parse_day_accepts_both_formats():
    default = dt.date(2026, 12, 19)
    assert T.parse_day("2026-01-05", default) == dt.date(2026, 1, 5)
    assert T.parse_day("01/05/2026", default) == dt.date(2026, 1, 5)
    assert T.parse_day("", default) == default
    assert T.parse_day("tomorrow-ish", default) == default


def test_progress_days_passed_and_left():
    tr = {"meds": [{"days": 10}], "followups": [{"label": "Clinic", "days": 14}], "warnings": []}
    start = dt.date(2026, 1, 1)
    p = T.progress(tr, start, dt.date(2026, 1, 5))
    assert p.total == 14
    assert p.passed == 4
    assert p.left == 10
    assert p.percent == 29
    assert p.markers[0][0] == dt.date(2026, 1, 15)
    assert p.markers[0][2] == 1.0


def test_progress_before_start_and_after_end_is_clamped():
    tr = {"meds": [], "followups": [], "warnings": []}
    start = dt.date(2026, 1, 10)
    early = T.progress(tr, start, dt.date(2026, 1, 1))
    assert early.passed == 0 and early.left == early.total
    late = T.progress(tr, start, dt.date(2026, 3, 1))
    assert late.passed == late.total and late.left == 0 and late.percent == 100
    assert "no end date" in late.note


def test_todays_items_skip_as_needed_stopped_and_finished():
    tr = {
        "meds": [
            {"label": "Amoxicillin 875 mg", "route": "by mouth", "times": ["08:00", "20:00"], "as_needed": False, "days": 5},
            {"label": "Albuterol 2 puffs", "route": "", "times": ["06:00"], "as_needed": True, "days": None},
            {"label": "Warfarin 5 mg", "route": "", "times": [], "as_needed": False, "days": None},
        ],
        "followups": [{"label": "INR test", "days": 3}],
        "warnings": [],
    }
    start = dt.date(2026, 12, 1)
    today = dt.date(2026, 12, 2)
    labels = [label for _, label in T.todays_items(tr, start, today)]
    assert sum("Amoxicillin" in x for x in labels) == 2
    assert not any("Albuterol" in x or "Warfarin" in x for x in labels)
    assert any("INR" in x for x in labels)  # appointment 2 days away is inside the 3-day window
    # finished course: amoxicillin gone after 5 days
    assert not any("Amoxicillin" in x for _, x in T.todays_items(tr, start, dt.date(2026, 12, 7)))


def test_ics_has_alarms_and_escaped_text():
    tr = {
        "meds": [{"label": "Insulin, long acting; 10 units", "route": "", "purpose": "for sugar", "times": ["22:00"], "as_needed": False, "days": None}],
        "followups": [{"label": "Diabetes educator", "days": 7}],
        "warnings": [],
    }
    text = T.ics(tr, dt.date(2026, 8, 21), dt.date(2026, 8, 22))
    assert text.startswith("BEGIN:VCALENDAR")
    assert "\r\n" in text
    assert text.count("BEGIN:VEVENT") == 2
    assert text.count("BEGIN:VALARM") == 2
    assert "RRULE:FREQ=DAILY;COUNT=14" in text
    assert "DTSTART:20260822T220000" in text
    assert "Insulin\\, long acting\\; 10 units" in text
    assert "DTSTART;VALUE=DATE:20260828" in text
    assert text.rstrip().endswith("END:VCALENDAR")


def test_ics_skips_as_needed_and_finished_courses():
    tr = {
        "meds": [
            {"label": "Prednisone", "route": "", "purpose": "", "times": ["09:00"], "as_needed": False, "days": 5},
            {"label": "Albuterol", "route": "", "purpose": "", "times": ["06:00"], "as_needed": True, "days": None},
        ],
        "followups": [{"label": "Old visit", "days": 1}],
        "warnings": [],
    }
    text = T.ics(tr, dt.date(2026, 1, 1), dt.date(2026, 1, 10))
    assert "Prednisone" not in text
    assert "Albuterol" not in text
    assert "Old visit" not in text


def test_build_from_real_sample_letter():
    raw = (ROOT / "samples" / "03_diabetes_insulin.txt").read_text()
    pts = extract_points(parse_letter(raw))
    tr = T.build(pts)
    names = [m["label"] for m in tr["meds"]]
    assert any("Metformin" in n for n in names)
    assert not any("Glipizide" in n for n in names)  # stopped drug is not scheduled
    metformin = next(m for m in tr["meds"] if "Metformin" in m["label"])
    assert metformin["times"] == ["08:00", "20:00"]
    assert [f["days"] for f in tr["followups"]] == [7, 14]
    start = T.discharge_date(raw, dt.date(2030, 1, 1))
    assert start == dt.date(2026, 8, 21)
    p = T.progress(tr, start, start + dt.timedelta(days=3))
    assert p.passed == 3 and p.total == 14


def test_as_needed_wording_gets_no_alarms():
    from teachback.extract import SafetyPoint  # noqa: F401
    class P:  # minimal stand-in for a medication point
        kind = "medication"; id = "m1"; summary = "x"
        data = {"name": "Tylenol", "frequency": "every 6 hours as needed", "dose": "500 mg"}
    assert T.build([P()])["meds"][0]["as_needed"] is True
