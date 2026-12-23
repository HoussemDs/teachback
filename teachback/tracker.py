"""Turns the parsed letter into things to do: today's doses, a timeline, reminders.

Everything here is rule-based and works without a model. The model only writes the
plain-language sentences; the schedule comes from the letter's own medication
frequencies, durations and follow-up waits.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from html import escape

DEFAULT_WINDOW_DAYS = 14  # used only when the letter gives no end date
REMINDER_DAYS = 14  # repeating reminders for ongoing medicines (no end date)
MAX_REMINDER_COUNT = 90

_DISCHARGE_ISO = re.compile(r"(?:discharge date|discharged on|date of discharge)\W{0,12}(\d{4})-(\d{1,2})-(\d{1,2})", re.I)
_DISCHARGE_US = re.compile(r"(?:discharge date|discharged on|date of discharge)\W{0,12}(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
_FOR_DAYS = re.compile(r"for (\d+) (?:more )?(day|week|month)s?", re.I)
_IN_WHEN = re.compile(r"in (\d+) (day|week|month)s?", re.I)
_UNIT_DAYS = {"day": 1, "week": 7, "month": 30}


def parse_day(text: str | None, default: dt.date) -> dt.date:
    """Accepts 2026-12-19 or 12/19/2026. Anything else gives the default."""
    t = (text or "").strip()
    if not t:
        return default
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(t, fmt).date()
        except ValueError:
            pass
    return default


def discharge_date(raw: str, default: dt.date) -> dt.date:
    m = _DISCHARGE_ISO.search(raw)
    if m:
        return _safe_date(int(m[1]), int(m[2]), int(m[3]), default)
    m = _DISCHARGE_US.search(raw)
    if m:
        return _safe_date(int(m[3]), int(m[1]), int(m[2]), default)
    return default


def _safe_date(y: int, mo: int, d: int, default: dt.date) -> dt.date:
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return default


def dose_times(phrase: str) -> list[str]:
    """Clock times for a frequency phrase from extract.frequency_phrase. Empty if none is given."""
    p = (phrase or "").lower()
    if "three times" in p:
        return ["08:00", "14:00", "20:00"]
    if "twice" in p:
        return ["08:00", "20:00"]
    m = re.search(r"every (\d+) hours", p)
    if m:
        step = max(1, int(m[1]))
        return [f"{h:02d}:00" for h in range(6, 24, step)]
    if "bedtime" in p:
        return ["22:00"]
    if "morning" in p:
        return ["08:00"]
    if "once a day" in p:
        return ["09:00"]
    return []


def duration_days(text: str) -> int | None:
    m = _FOR_DAYS.search(text or "")
    return int(m[1]) * _UNIT_DAYS[m[2].lower()] if m else None


def when_days(text: str) -> int | None:
    m = _IN_WHEN.search(text or "")
    return int(m[1]) * _UNIT_DAYS[m[2].lower()] if m else None


def build(points) -> dict:
    """Plain dict (JSON-safe) with the schedule, built from SafetyPoint objects."""
    meds, fups, warns = [], [], []
    for p in points:
        d = p.data
        if p.kind == "medication" and d.get("status") != "stopped":
            phrase = d.get("frequency", "")
            label = " ".join(x for x in [d.get("name", ""), d.get("dose", "")] if x).strip()
            meds.append({
                "label": label or p.summary,
                "route": d.get("route", ""),
                "purpose": d.get("purpose", ""),
                "times": dose_times(phrase),
                "as_needed": bool(re.search(r"as needed|only when needed|if needed|when needed|\bprn\b", phrase, re.I)),
                "days": duration_days(d.get("duration", "")),
            })
        elif p.kind == "follow_up":
            fups.append({"label": d.get("what") or p.summary, "days": when_days(d.get("when", ""))})
        elif p.kind == "warning":
            warns.append({"level": d.get("level", "call_doctor"), "text": d.get("symptoms") or p.summary})
    return {"meds": meds, "followups": fups, "warnings": warns}


@dataclass
class Progress:
    start: dt.date
    today: dt.date
    total: int
    passed: int
    left: int
    percent: int
    note: str
    markers: list  # (date, label, fraction along the bar)

    @property
    def end(self) -> dt.date:
        return self.start + dt.timedelta(days=self.total)


def progress(tracker: dict, start: dt.date, today: dt.date) -> Progress:
    spans = [m["days"] for m in tracker["meds"] if m["days"]] + [f["days"] for f in tracker["followups"] if f["days"]]
    note = ""
    if spans:
        total = max(spans)
    else:
        total = DEFAULT_WINDOW_DAYS
        note = f"The letter gives no end date, so this shows {DEFAULT_WINDOW_DAYS} days."
    total = max(total, 1)
    passed = min(max((today - start).days, 0), total)
    markers = []
    for f in tracker["followups"]:
        if f["days"]:
            markers.append((start + dt.timedelta(days=f["days"]), f["label"], min(f["days"], total) / total))
    return Progress(start, today, total, passed, total - passed, round(100 * passed / total), note, markers)


def todays_items(tracker: dict, start: dt.date, today: dt.date) -> list[tuple[str, str]]:
    """(key, label) pairs for today. The key is stable so ticks can be saved."""
    items = []
    days_in = (today - start).days
    if days_in >= 0:
        for m in tracker["meds"]:
            if m["as_needed"] or not m["times"]:
                continue
            if m["days"] is not None and days_in >= m["days"]:
                continue
            extra = f" ({m['route']})" if m["route"] else ""
            for t in m["times"]:
                items.append((f"{today.isoformat()} {t} {m['label']}", f"{t}  Take {m['label']}{extra}"))
    for f in tracker["followups"]:
        if f["days"] is None:
            continue
        when = start + dt.timedelta(days=f["days"])
        if 0 <= (when - today).days <= 3:
            items.append((f"{today.isoformat()} appt {f['label']}", f"Appointment {when:%b %d}: {f['label']}"))
    return sorted(items, key=lambda kv: kv[1])


def timeline_html(p: Progress) -> str:
    dots = "".join(
        f'<div class="tb-mark" title="{escape(d.strftime("%b %d"))}: {escape(label)}" style="left:{frac * 100:.1f}%">'
        f'<span class="tb-dot"></span></div>'
        for d, label, frac in p.markers
    )
    items = "".join(f"<li><b>{escape(d.strftime('%b %d'))}</b> {escape(label)}</li>" for d, label, _ in p.markers)
    today_pos = min(max((p.today - p.start).days, 0), p.total) / p.total * 100
    when = f"<ul class='tb-marks'>{items}</ul>" if items else ""
    return f"""<div class="tb-card">
<div class="tb-h">Your path</div>
<div class="tb-track"><div class="tb-fill" style="width:{p.percent}%"></div>
<div class="tb-now" style="left:{today_pos:.1f}%"><span>today</span></div>{dots}</div>
<div class="tb-axis"><span>{escape(p.start.strftime('%b %d'))}</span><span>{escape(p.end.strftime('%b %d'))}</span></div>
{when}
<p class="tb-status">{escape(p.note)}</p></div>"""


def stats_html(p: Progress, done_today: int, total_today: int) -> str:
    def stat(value, label):
        return f'<div class="tb-stat"><div class="v">{escape(str(value))}</div><div class="l">{escape(label)}</div></div>'

    return '<div class="tb-grid">' + "".join([
        stat(f"{p.passed} of {p.total}", "days passed"),
        stat(p.left, "days left"),
        stat(f"{p.percent}%", "of the plan gone"),
        stat(f"{done_today} / {total_today}", "doses ticked today"),
    ]) + "</div>"


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def ics(tracker: dict, start: dt.date, today: dt.date) -> str:
    """Calendar file. Each dose is a repeating event with an alarm; each appointment has a day-before alarm.

    Phone calendars (iPhone, Android, Google, Outlook) import it and ring at the times.
    Times are floating (no time zone), so they follow the phone's own clock.
    """
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TeachBack//EN", "CALSCALE:GREGORIAN"]
    first = max(start, today)
    stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S")
    for i, m in enumerate(tracker["meds"]):
        if m["as_needed"] or not m["times"]:
            continue
        if m["days"] is None:
            count = REMINDER_DAYS
        else:
            count = (start + dt.timedelta(days=m["days"]) - first).days
        if count <= 0:
            continue
        count = min(count, MAX_REMINDER_COUNT)
        why = f" ({m['purpose']})" if m["purpose"] else ""
        for t in m["times"]:
            out += [
                "BEGIN:VEVENT",
                f"UID:{first:%Y%m%d}-med{i}-{t.replace(':', '')}@teachback",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{first:%Y%m%d}T{t.replace(':', '')}00",
                "DURATION:PT5M",
                f"RRULE:FREQ=DAILY;COUNT={count}",
                f"SUMMARY:{_esc('Take ' + m['label'])}",
                f"DESCRIPTION:{_esc('TeachBack reminder' + why)}",
                "BEGIN:VALARM", "TRIGGER:-PT0M", "ACTION:DISPLAY", f"DESCRIPTION:{_esc('Time to take ' + m['label'])}", "END:VALARM",
                "END:VEVENT",
            ]
    for j, f in enumerate(tracker["followups"]):
        if f["days"] is None:
            continue
        when = start + dt.timedelta(days=f["days"])
        if when < today:
            continue
        out += [
            "BEGIN:VEVENT",
            f"UID:{when:%Y%m%d}-appt{j}@teachback",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{when:%Y%m%d}",
            f"DTEND;VALUE=DATE:{(when + dt.timedelta(days=1)):%Y%m%d}",
            f"SUMMARY:{_esc('Appointment: ' + f['label'])}",
            "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", f"DESCRIPTION:{_esc('Appointment tomorrow: ' + f['label'])}", "END:VALARM",
            "END:VEVENT",
        ]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


# ---------------------------------------------------------------- plain-language help for older adults

# (words in the medicine name, what to do, what NOT to do). General tips only: the pharmacist and the letter decide.
TIPS = [
    (("insulin",), ["Check your blood sugar at the times the letter says.", "Keep fast sugar, like juice or glucose tablets, close by."],
     ["Do not skip meals after your insulin.", "Do not change your dose unless your doctor tells you to."]),
    (("warfarin", "apixaban", "rivaroxaban", "eliquis", "xarelto"), ["Get your blood tests on time.", "Tell every doctor and dentist that you take a blood thinner."],
     ["Do not take aspirin, ibuprofen or naproxen unless your doctor says it is safe.", "Do not take two doses to make up a missed one."]),
    (("furosemide", "hydrochlorothiazide"), ["Weigh yourself every morning and write it down."],
     ["Do not take it late in the evening, or you will be up at night to pass urine."]),
    (("oxycodone", "morphine", "hydrocodone", "tramadol"), ["Take it only for the pain it was prescribed for.", "Follow the bowel plan in the letter so you do not get constipated."],
     ["Do not drive until you know how it affects you.", "Do not drink alcohol or take sleeping pills with it."]),
    (("amoxicillin", "azithromycin", "antibiotic"), ["Finish the whole course, even if you feel better."],
     ["Do not stop early just because you feel better."]),
    (("metformin",), ["Take it with meals to reduce stomach upset."], ["Do not drink large amounts of alcohol."]),
    (("prednisone",), ["Take it with breakfast."], ["Do not stop it suddenly without asking your doctor."]),
    (("albuterol", "fluticasone", "salmeterol", "inhal"), ["Rinse your mouth after using a steroid inhaler."],
     ["Do not use more puffs than the letter says.", "Call your doctor if you need your rescue inhaler more often."]),
    (("atorvastatin", "simvastatin", "statin"), ["Tell your doctor about muscle pain or weakness that does not go away."],
     ["Do not drink large amounts of grapefruit juice."]),
    (("lisinopril", "enalapril", "ramipril"), ["Stand up slowly to avoid dizziness."],
     ["Do not use salt substitutes that contain potassium unless your doctor says so."]),
    (("metoprolol", "atenolol", "carvedilol"), ["Stand up slowly to avoid dizziness."], ["Do not stop it suddenly."]),
    (("amlodipine",), ["Tell your doctor if your ankles swell more over time."], []),
    (("diltiazem",), [], ["Do not drink grapefruit juice with it."]),
]
DEFAULT_TIPS = (["Ask your pharmacist about food, alcohol and other medicines before you take it."], [])


def medicine_tips(label: str) -> tuple[list[str], list[str]]:
    low = (label or "").lower()
    for words, do, dont in TIPS:
        if any(w in low for w in words):
            return do, dont
    return DEFAULT_TIPS


def tips_html(tr: dict) -> str:
    cards = []
    for m in tr["meds"]:
        do, dont = medicine_tips(m["label"])
        do_items = "".join(f"<li>{escape(x)}</li>" for x in do) or "<li>Follow the letter.</li>"
        dont_items = "".join(f"<li>{escape(x)}</li>" for x in dont) or "<li>Nothing special for this one.</li>"
        cards.append(
            f'<div class="tb-card"><div class="tb-h">{escape(m["label"])}</div>'
            f'<p class="tb-do"><b>What to do</b></p><ul class="tb-do">{do_items}</ul>'
            f'<p class="tb-dont"><b>What NOT to do</b></p><ul class="tb-dont">{dont_items}</ul></div>'
        )
    if not cards:
        return ""
    note = '<p class="tb-status">General tips for older adults. Your pharmacist and the letter always come first.</p>'
    return '<div class="tb-h">Medicine guide</div>' + note + "".join(cards)


WHO_TO_CALL = """<div class="tb-card tb-call"><div class="tb-h">Who to call (USA and Canada)</div>
<ul>
<li><b>Emergency, any time:</b> <a href="tel:911">911</a> (chest pain, trouble breathing, confusion, fainting, a fall with injury, a severe bleed)</li>
<li><b>Medicine questions:</b> ask your pharmacist first. The pharmacy number is on your bottle.</li>
<li><b>Poison or wrong dose, USA:</b> <a href="tel:18002221222">1-800-222-1222</a> (Poison Control)</li>
<li><b>Poison, Canada:</b> <a href="tel:18447647669">1-844-764-7669</a> (Poison Centre)</li>
<li><b>Non-emergency health advice, Canada:</b> <a href="tel:811">811</a> (Health Link, most provinces)</li>
</ul></div>"""


def _clock(hhmm: str) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12} {suffix}" if m == 0 else f"{h12}:{m:02d} {suffix}"


_SAY = {
    "en": dict(today="Today is {d}.", day="You are on day {a} of {b}. {c} days are left.", need="Today you need to:",
               at="At {t}, {w}.", none="You have no medicines or appointments to do today.",
               e="call 911", doc="call your doctor", if_="If {x}, {who}.",
               end="If you cannot breathe, have chest pain, or feel very confused, call 911 now.",
               months="January February March April May June July August September October November December",
               days="Monday Tuesday Wednesday Thursday Friday Saturday Sunday", take="Take"),
    "fr": dict(today="Nous sommes le {d}.", day="Vous êtes au jour {a} sur {b}. Il reste {c} jours.", need="Aujourd'hui, vous devez :",
               at="À {t}, {w}.", none="Vous n'avez aucun médicament ni rendez-vous aujourd'hui.",
               e="appelez le 911", doc="appelez votre médecin", if_="Si {x}, {who}.",
               end="Si vous ne pouvez pas respirer, avez une douleur à la poitrine ou êtes très confus, appelez le 911 tout de suite.",
               months="janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
               days="lundi mardi mercredi jeudi vendredi samedi dimanche", take="Prenez"),
    "es": dict(today="Hoy es {d}.", day="Está en el día {a} de {b}. Quedan {c} días.", need="Hoy tiene que:",
               at="A las {t}, {w}.", none="Hoy no tiene medicinas ni citas.",
               e="llame al 911", doc="llame a su médico", if_="Si {x}, {who}.",
               end="Si no puede respirar, tiene dolor de pecho o está muy confundido, llame al 911 ahora.",
               months="enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
               days="lunes martes miércoles jueves viernes sábado domingo", take="Tome"),
}


def _say_date(today: dt.date, lang: str) -> str:
    w = _SAY[lang]
    wd, mo = w["days"].split()[today.weekday()], w["months"].split()[today.month - 1]
    if lang == "en":
        return f"{wd}, {mo} {today.day}"
    return f"{wd} {today.day} {mo}" if lang == "fr" else f"{wd} {today.day} de {mo}"


def spoken_summary(tr: dict, start: dt.date, today: dt.date, lang: str = "en") -> str:
    """Short plain sentences for read-aloud. lang: en, fr or es. Medicine names and warning
    text come from the letter and stay as written."""
    lang = lang if lang in _SAY else "en"
    w = _SAY[lang]
    p = progress(tr, start, today)
    parts = [w["today"].format(d=_say_date(today, lang)), w["day"].format(a=p.passed, b=p.total, c=p.left)]
    items = todays_items(tr, start, today)
    if items:
        parts.append(w["need"])
        for _, label in items:
            when, _, what = label.partition("  ")
            if lang != "en" and what.startswith("Take "):
                what = w["take"] + what[4:]
            if re.match(r"^\d{2}:\d{2}$", when):
                t = _clock(when) if lang == "en" else when.replace(":", " h ") if lang == "fr" else when
                parts.append(w["at"].format(t=t, w=what))
            else:
                parts.append(f"{what}.")
    else:
        parts.append(w["none"])
    for x in tr["warnings"]:
        who = w["e"] if x["level"] == "emergency" else w["doc"]
        parts.append(w["if_"].format(x=x["text"], who=who))
    parts.append(w["end"])
    return " ".join(parts)
