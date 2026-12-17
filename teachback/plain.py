"""Rule-based plain-language rewriting.

Used in two ways: as the whole engine when no model is available, and as
the verified fallback when a model sentence fails a grounding check. It only
swaps jargon for everyday words and never adds facts, so its output is
grounded by construction.
"""
from __future__ import annotations

import re

from .extract import SafetyPoint

# Longest phrases first so specific terms win over general ones.
GLOSSARY: list[tuple[str, str]] = [
    (r"^patient presented with", "You came to the hospital with"),
    (r"^treated with", "You were treated with"),
    (r"^weight decreased from", "Your weight went down from"),
    (r"home physical therapy exercises", "home exercises from your physical therapist"),
    (r"acute decompensated heart failure", "a heart failure flare-up (fluid built up because the heart is not pumping well)"),
    (r"with reduced ejection fraction", "with a weak heart pump"),
    (r"\(EF (\d+)%\)", r"(pumping score \1%)"),
    (r"dyspnea on exertion", "trouble breathing when active"),
    (r"bilateral lower extremity edema", "swelling in both legs"),
    (r"lower extremity", "leg"),
    (r"orthopnea", "trouble breathing when lying flat"),
    (r"dyspnea", "trouble breathing"),
    (r"edema", "swelling"),
    (r"IV diuresis", "water pills through a drip to remove extra fluid"),
    (r"type 2 diabetes mellitus", "type 2 diabetes"),
    (r"hyperglycemia", "high blood sugar"),
    (r"hypoglycemia", "low blood sugar"),
    (r"HbA1c", "3-month blood sugar average (HbA1c)"),
    (r"uncontrolled", "not well controlled"),
    (r"hypertension", "high blood pressure"),
    (r"right total knee arthroplasty \(TKA\)", "right knee replacement surgery"),
    (r"total knee arthroplasty", "knee replacement surgery"),
    (r"incision", "surgery wound"),
    (r"drainage", "fluid leaking"),
    (r"asthma exacerbation", "asthma flare-up"),
    (r"exacerbation", "flare-up"),
    (r"viral upper respiratory infection", "a cold (virus)"),
    (r"upper respiratory infection", "a cold"),
    (r"community-acquired pneumonia", "a lung infection (pneumonia)"),
    (r"right lower lobe", "in the lower part of the right lung"),
    (r"atrial fibrillation", "an irregular heartbeat (atrial fibrillation)"),
    (r"on anticoagulation", "on a blood thinner"),
    (r"anticoagulation clinic", "blood thinner clinic"),
    (r"\bINR\b", "INR (blood thinner level)"),
    (r"\bBMP\b", "basic blood test"),
    (r"primary care doctor", "family doctor"),
    (r"cardiology clinic", "heart clinic"),
    (r"orthopedic clinic", "bone and joint clinic"),
    (r"staple removal", "taking out the staples"),
    (r"subcutaneously", "as a shot under the skin"),
    (r"\bPO\b", "by mouth"),
    (r"\bPRN\b", "only when needed"),
    (r"\bBID\b|twice daily", "twice a day"),
    (r"\bTID\b", "three times a day"),
    (r"once daily", "once a day"),
    (r"\bNSAIDs\b", "anti-inflammatory pain pills (like ibuprofen or naproxen)"),
    (r"as tolerated", "as much as feels comfortable"),
    (r"after urinating", "after you pee"),
    (r"\blbs\b", "pounds"),
    (r"low sodium diet", "low salt diet"),
    (r"of sodium", "of salt (sodium)"),
    (r"wheezing", "wheezing (whistling breath)"),
    (r"one inhalation", "one puff"),
    (r"physical therapy", "exercise therapy (physical therapy)"),
]

JARGON = [
    "decompensated", "ejection fraction", "dyspnea", "orthopnea", "edema", "diuresis", "mellitus",
    "hyperglycemia", "hypoglycemia", "arthroplasty", "incision", "exacerbation", "anticoagulation",
    "subcutaneously", "nsaids", "bilateral", "extremity", "prn", "bid", "po", "bmp", "inr", "hba1c",
]


def glossary(text: str) -> str:
    out = text
    for pat, rep in GLOSSARY:
        out = re.sub(pat, rep, out, flags=re.I)
    out = re.sub(r"^(new|changed?|continue[ds]?|stopped)\s*:\s*", "", out, flags=re.I)
    return out[0].upper() + out[1:] if out else out


def jargon_count(text: str) -> int:
    t = text.lower()
    return sum(len(re.findall(r"\b" + re.escape(j) + r"\b", t)) for j in JARGON)


def _join(*parts: str) -> str:
    return " ".join(p for p in parts if p).replace(" ,", ",")


def template_for_point(p: SafetyPoint) -> list[str]:
    """Plain sentences for one safety point. Only facts from the source line are used."""
    d = p.data
    if p.kind == "medication":
        name, dose, freq = d["name"], glossary(d["dose"]).lower() if d["dose"][:1].isalpha() else d["dose"], d["frequency"]
        strength = f"of {name} {d['strength']}" if d.get("strength") else ""
        how = _join(dose, strength, d["route"], freq, d["duration"])
        if d["status"] == "new":
            s = [f"Start a new medicine: {name}."]
            if how:
                s.append(f"Take {how}.")
        elif d["status"] == "changed":
            if d["old_name"]:
                s = [f"Stop using your old {d['old_name']}. Use {name} instead."]
                if how:
                    s.append(f"Take {how}.")
            elif d["old_dose"]:
                s = [f"Your {name} dose changed from {d['old_dose']} to {dose}.", f"Take {_join(dose, d['route'], freq)}."]
            else:
                s = [f"Your {name} has changed.", glossary(d["raw"])]
        elif d["status"] == "stopped":
            s = [f"Stop taking {name}. Do not take it anymore."]
        else:
            s = [f"Keep taking {name} as before" + (f": {how}." if how else ".")]
        # Keep any extra safety sentence from the source line (e.g. "Do not take more than 3000 mg").
        extra = [x.strip() for x in re.split(r"(?<=\.)\s+", d["raw"]) if x.strip()][1:]
        s += [glossary(x) for x in extra]
        return s
    if p.kind == "warning":
        who = "911" if d["level"] == "emergency" else f"your {d['who']}"
        clause = glossary(d["symptoms"])
        clause = clause[0].lower() + clause[1:]
        if d["level"] == "emergency":
            return [f"Call {who} right away if {clause}."]
        return [f"Call {who} the same day if {clause}."]
    if p.kind == "diagnosis":
        return [f"Your health problem: {glossary(d['raw'])}"]
    if p.kind == "follow_up":
        return [f"Appointment: {glossary(d['raw']).rstrip('.')}."]
    return [glossary(s.strip()) for s in re.split(r"(?<=\.)\s+", d["raw"]) if s.strip()]
