"""Bridge between the Android screen (WebView) and the unchanged TeachBack Python package.

Every function returns a JSON string. The page draws it.
"""
import datetime as dt
import hashlib
import json
import re
import time

from teachback import tracker
from teachback.ocr import clean_transcript
from teachback.pipeline import run
from teachback.quiz import Question, grade_free_text

_SYS_JSON = " Answer with one JSON object only, no other text."
LANGS = {"en": "English", "fr": "French (Canada)", "es": "Spanish"}


def extract_json(text):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


class AndroidBackend:
    """Duck-types OpenAICompatBackend; calls the on-device model through the Kotlin Llm object."""

    def __init__(self):
        from java import jclass
        self._llm = jclass("app.teachback.Llm")
        self.model = "Qwen2.5 1.5B (on this phone)"
        self.name = self.model
        self.calls = 0
        self.seconds = 0.0
        self.errors = []   # shown on the screen, so a failing model is never silent
        self.unreadable = 0
        self.last_raw = ""

    def json(self, system, user, max_tokens=1200):
        t0 = time.time()
        try:
            text = str(self._llm.generate(system + _SYS_JSON, user))
        except Exception as e:  # noqa: BLE001
            self.errors.append(f"{type(e).__name__}: {e}"[:300])
            raise
        finally:
            self.calls += 1
            self.seconds += time.time() - t0
        self.last_raw = text[:600]
        data = extract_json(text)
        if data is None:
            self.unreadable += 1
        return data


def _section(sec):
    return {
        "key": sec.key,
        "title": sec.title,
        "sentences": [{"text": s.text, "lines": s.lines, "origin": s.origin} for s in sec.sentences],
    }


def _meds(points):
    out = []
    for p in points:
        if p.kind != "medication":
            continue
        d = p.data
        out.append({
            "name": d.get("name", ""),
            "dose": d.get("dose", ""),
            "old_dose": d.get("old_dose", ""),
            "frequency": d.get("frequency", ""),
            "route": d.get("route", ""),
            "duration": d.get("duration", ""),
            "purpose": d.get("purpose", ""),
            "status": d.get("status", "continue"),
            "summary": p.summary,
            "lines": p.lines,
        })
    return out


def _result(r, text, lang):
    tr = tracker.build(r.points)
    start = tracker.discharge_date(text, dt.date.today())
    today = dt.date.today()
    p = tracker.progress(tr, start, today)
    tips = []
    for m in tr["meds"]:
        do, dont = tracker.medicine_tips(m["label"])
        tips.append({"label": m["label"], "do": do, "dont": dont})
    return {
        "id": hashlib.sha1(text.encode("utf-8")).hexdigest()[:12],
        "lang": lang,
        "letter": [{"no": l.no, "text": l.text, "header": l.is_header} for l in r.letter.lines],
        "sections": [_section(s) for s in r.plan.sections],
        "meds": _meds(r.points),
        "warnings": tr["warnings"],
        "followups": tr["followups"],
        "tracker": tr,
        "start": start.isoformat(),
        "progress": {"total": p.total, "passed": p.passed, "left": p.left, "percent": p.percent},
        "today": [{"key": k, "label": lab} for k, lab in tracker.todays_items(tr, start, today)],
        "spoken_today": tracker.spoken_summary(tr, start, today, lang),
        "tips": tips,
        "quiz": [q.to_dict() for q in r.quiz],
        "metrics": r.metrics,
        "fhir": r.fhir,
        "engine": r.plan.engine,
    }


def clean(text):
    """Photo text from ML Kit, tidied (OCR digit fixes in doses)."""
    return clean_transcript(text or "")


def analyze(text, use_model=False, lang="en", listener=None):
    """Rules plan when use_model is False (under a second). With the model, listener.section(json)
    is called as each section is finished, so the screen can update card by card."""
    lang = lang if lang in LANGS else "en"
    backend = AndroidBackend() if use_model else None

    def on_section(sec):
        if listener is not None:
            listener.section(json.dumps(_section(sec)))

    r = run(text, backend=backend, language=LANGS[lang], on_section=on_section if backend else None,
            keep_going=True)
    if backend is not None:
        r.metrics["model_seconds"] = round(backend.seconds, 1)
        r.metrics["model_errors"] = backend.errors[:3]
        r.metrics["model_unreadable_answers"] = backend.unreadable
        r.metrics["model_last_answer"] = backend.last_raw
    return json.dumps(_result(r, text, lang))


def today(tracker_json, start_iso, lang="en", day_iso=None):
    """Today's items and the read-aloud text for any day (the screen calls this each morning)."""
    tr = json.loads(tracker_json)
    start = tracker.parse_day(start_iso, dt.date.today())
    day = tracker.parse_day(day_iso, dt.date.today()) if day_iso else dt.date.today()
    p = tracker.progress(tr, start, day)
    return json.dumps({
        "today": [{"key": k, "label": lab} for k, lab in tracker.todays_items(tr, start, day)],
        "spoken_today": tracker.spoken_summary(tr, start, day, lang),
        "progress": {"total": p.total, "passed": p.passed, "left": p.left, "percent": p.percent},
    })


def reminders(tracker_json, start_iso):
    """Every future dose time as [epoch_ms, label]. Same rules as the calendar file."""
    tr = json.loads(tracker_json)
    start = tracker.parse_day(start_iso, dt.date.today())
    now = dt.datetime.now()
    out = []
    for m in tr["meds"]:
        if m["as_needed"] or not m["times"]:
            continue
        first = max(start, now.date())
        end = start + dt.timedelta(days=m["days"]) if m["days"] is not None else first + dt.timedelta(days=tracker.REMINDER_DAYS)
        for d in range((end - first).days):
            day = first + dt.timedelta(days=d)
            for t in m["times"]:
                h, mi = (int(x) for x in t.split(":"))
                when = dt.datetime.combine(day, dt.time(h, mi))
                if when > now:
                    out.append([int(when.timestamp() * 1000), m["label"], f"{day.isoformat()} {t} {m['label']}"])
    out.sort()
    return json.dumps(out[: tracker.MAX_REMINDER_COUNT])


def ics(tracker_json, start_iso):
    tr = json.loads(tracker_json)
    start = tracker.parse_day(start_iso, dt.date.today())
    return tracker.ics(tr, start, dt.date.today())


def grade_words(question_json, answer, use_model=False):
    q = Question(**json.loads(question_json))
    g = grade_free_text(q, answer, AndroidBackend() if use_model else None)
    return json.dumps({"correct": g.correct, "feedback": g.feedback})
