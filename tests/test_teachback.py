import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from teachback import run  # noqa: E402
from teachback.extract import extract_points  # noqa: E402
from teachback.letter import parse_letter  # noqa: E402
from teachback.llm import OpenAICompatBackend, extract_json  # noqa: E402
from teachback.quiz import _too_close, grade_choice  # noqa: E402
from teachback.verify import check_sentence  # noqa: E402

SAMPLES = sorted((ROOT / "samples").glob("*.txt"))


def load(name):
    return (ROOT / "samples" / name).read_text()


def test_extracts_medication_changes_and_warnings():
    pts = extract_points(parse_letter(load("01_heart_failure.txt")))
    meds = {p.data["name"]: p.data for p in pts if p.kind == "medication"}
    assert meds["Furosemide"]["status"] == "new" and meds["Furosemide"]["dose"] == "40 mg"
    assert meds["Lisinopril"]["status"] == "changed" and meds["Lisinopril"]["old_dose"] == "10 mg"
    assert meds["Ibuprofen"]["status"] == "stopped"
    warn = [p for p in pts if p.kind == "warning"]
    assert len(warn) == 3 and sum(p.data["level"] == "emergency" for p in warn) == 1


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_rules_plan_is_fully_cited_and_covers_every_point(path):
    r = run(path.read_text())
    assert r.metrics["coverage_final_pct"] == 100.0
    assert r.metrics["sentences_with_citation_pct"] == 100.0
    for sec in r.plan.sections:
        for s in sec.sentences:
            assert all(r.letter.get(n) and r.letter.get(n).text.strip() for n in s.lines)
    assert r.metrics["jargon_plan"] <= r.metrics["jargon_letter"]
    assert 4 <= len(r.quiz) <= 6


def test_verifier_blocks_changed_numbers_lost_warnings_and_new_drugs():
    letter = parse_letter(load("01_heart_failure.txt"))
    drugs = ["furosemide", "ibuprofen", "lisinopril"]
    assert check_sentence("Take furosemide 40 mg once a day in the morning.", [17], letter, drugs).ok
    assert check_sentence("Take furosemide 2 times a day.", [17], letter, drugs).ok is False  # source says daily
    assert not check_sentence("Take furosemide 80 mg every morning.", [17], letter, drugs).ok
    assert not check_sentence("You can take ibuprofen for pain.", [21], letter, drugs).ok
    assert not check_sentence("Take lisinopril 20 mg daily.", [17], letter, drugs).ok  # wrong line
    assert not check_sentence("Take warfarin if dizzy.", [35], letter, drugs).ok  # drug from nowhere
    assert not check_sentence("Take your pills.", [999], letter, drugs).ok


def test_mock_model_errors_are_all_caught():
    import mock_llm_server as mock

    srv = mock.serve(0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        backend = OpenAICompatBackend(base_url=f"http://127.0.0.1:{port}/v1", model="mock")
        r = run(load("01_heart_failure.txt"), backend=backend)
    finally:
        srv.shutdown()
    rejected = [s.text for sec in r.plan.sections for s in sec.rejected]
    plan_text = r.plan.text()
    assert "80 mg" not in plan_text and "warfarin" not in plan_text.lower()
    assert "you can take ibuprofen" not in plan_text.lower()
    assert len(rejected) >= 4
    assert r.metrics["coverage_final_pct"] == 100.0


def test_quiz_options_are_distinct_and_answer_present():
    for path in SAMPLES:
        r = run(path.read_text())
        for q in r.quiz:
            assert q.answer in q.options
            wrong = [o for o in q.options if o != q.answer]
            assert not any(_too_close(w, q.answer) for w in wrong), (q.prompt, q.options)
            assert grade_choice(q, q.answer).correct
            assert not grade_choice(q, wrong[0]).correct


def test_fhir_bundle_marks_stopped_drugs():
    r = run(load("02_knee_replacement.txt"))
    res = [e["resource"] for e in r.fhir["entry"]]
    assert len(res) == 6
    assert {x["medicationCodeableConcept"]["text"]: x["status"] for x in res}["Naproxen"] == "stopped"


def test_extract_json_handles_code_fences_and_prose():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"sentences": []} hope it helps') == {"sentences": []}


def test_inline_caps_headers_are_parsed():
    raw = ("DISCHARGE DIAGNOSES:,1.  Hypertension.,DISCHARGE MEDICATIONS: , Lisinopril 10 mg daily.  Zyprexa 5 mg p.o. b.i.d.,"
           "MENTAL STATUS:, Calm after 5 mg dose.,FOLLOWUP: , See the clinic in 2 weeks.")
    pts = extract_points(parse_letter(raw))
    meds = [p.data["name"] for p in pts if p.kind == "medication"]
    assert meds == ["Lisinopril", "Zyprexa"]
    assert any(p.kind == "follow_up" and p.data["when"] == "in 2 weeks" for p in pts)


def test_inline_lowercase_headers_are_parsed():
    raw = ("patient: 60-year-old male\nhospital course: the patient recovered.\n"
           "discharge medications: metformin 500 mg twice daily.\nfollow-up: see the clinic in 3 days.")
    pts = extract_points(parse_letter(raw))
    assert {"medication", "follow_up"} <= {p.kind for p in pts}


def test_markdown_transcript_is_parsed_like_the_letter():
    from teachback.ocr import clean_transcript

    raw = "```\n**DISCHARGE MEDICATIONS:**\n- NEW: Prednisone 40 mg PO once daily for 5 days.\n\n## FOLLOW-UP:\n* See your doctor within 3 days.\n```"
    pts = extract_points(parse_letter(clean_transcript(raw)))
    assert {p.kind for p in pts} == {"medication", "follow_up"}


def test_phone_photo_is_shrunk(tmp_path):
    import io

    Image = pytest.importorskip("PIL.Image")
    from teachback.llm import _photo_as_jpeg

    p = tmp_path / "big.png"
    Image.new("RGBA", (4000, 3000)).save(p)
    assert max(Image.open(io.BytesIO(_photo_as_jpeg(str(p)))).size) == 1800


def test_free_text_rejects_negated_warning_answer():
    from teachback.quiz import Question, grade_free_text
    q = Question("q1", "p1", "warning", "What should you do if you have chest pain?", [], "Call 911", "Call 911 at once.", [1], ["911"])
    assert grade_free_text(q, "I would not call 911").correct is False
    assert grade_free_text(q, "Call 911 right away").correct is True


def test_lost_do_not_is_caught_when_negation_is_misplaced():
    from teachback.verify import _warning_kept
    src = "do not take ibuprofen for pain."
    assert _warning_kept(src, "Take ibuprofen with food, not on an empty stomach.") is False
    assert _warning_kept(src, "Avoid ibuprofen for pain.") is True
    assert _warning_kept(src, "Do not take ibuprofen.") is True
