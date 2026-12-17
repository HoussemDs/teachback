"""Export the medication list as a FHIR R4 Bundle of MedicationRequest resources.

This lets a clinic system, a reminder app or a phone follow-up agent reuse
the structured list without parsing the letter again.
"""
from __future__ import annotations

import uuid

from .extract import SafetyPoint

STATUS = {"new": "active", "changed": "active", "continue": "active", "stopped": "stopped"}


def medication_bundle(points: list[SafetyPoint], patient_ref: str = "Patient/example") -> dict:
    entries = []
    for p in points:
        if p.kind != "medication":
            continue
        d = p.data
        text = " ".join(x for x in [d["dose"], d["route"], d["frequency"], d["duration"]] if x)
        res = {
            "resourceType": "MedicationRequest",
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, p.id + d["raw"])),
            "status": STATUS.get(d["status"], "unknown"),
            "intent": "order",
            "subject": {"reference": patient_ref},
            "medicationCodeableConcept": {"text": d["name"]},
            "dosageInstruction": [{"text": text or d["raw"]}],
            "note": [{"text": f"Discharge change: {d['status']}. Source line {p.lines[0]}: {d['raw']}"}],
        }
        entries.append({"resource": res})
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}
