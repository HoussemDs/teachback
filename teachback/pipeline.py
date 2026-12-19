"""One call from letter text to everything TeachBack shows.

`run()` returns a plain dict-friendly result, so the same pipeline can sit
behind the Gradio app, a command line, a REST endpoint, or a phone or voice
follow-up agent.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .extract import SafetyPoint, extract_points
from .fhir import medication_bundle
from .letter import Letter, parse_letter
from .plain import jargon_count
from .plan import Plan, build_plan
from .quiz import Question, make_quiz
from .readability import fk_grade


@dataclass
class Result:
    letter: Letter
    points: list[SafetyPoint]
    plan: Plan
    quiz: list[Question]
    fhir: dict
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "letter_lines": [{"no": l.no, "text": l.text, "section": l.section} for l in self.letter.lines],
            "safety_points": [p.to_dict() for p in self.points],
            "plan": self.plan.to_dict(),
            "quiz": [q.to_dict() for q in self.quiz],
            "fhir": self.fhir,
            "metrics": self.metrics,
        }


def run(letter_text: str, backend=None, language: str = "English", target_grade: int = 6,
        on_section=None, keep_going: bool = False) -> Result:
    t0 = time.time()
    letter = parse_letter(letter_text)
    points = extract_points(letter)
    plan = build_plan(letter, points, backend=backend, language=language, target_grade=target_grade,
                      on_section=on_section, keep_going=keep_going)
    quiz = make_quiz(points, plan)
    metrics = compute_metrics(letter, points, plan)
    metrics["seconds"] = round(time.time() - t0, 1)
    if backend is not None:
        metrics["model_calls"] = getattr(backend, "calls", None)
    return Result(letter, points, plan, quiz, medication_bundle(points), metrics)


def compute_metrics(letter: Letter, points: list[SafetyPoint], plan: Plan) -> dict:
    checklist = [p for p in points if p.kind != "diagnosis"]
    model_lines = plan.cited_lines(("model",))
    all_lines = plan.cited_lines()
    covered_by_model = sum(1 for p in checklist if p.lines[0] in model_lines)
    covered = sum(1 for p in checklist if p.lines[0] in all_lines)
    sents = [s for sec in plan.sections for s in sec.sentences]
    rejected = [r for sec in plan.sections for r in sec.rejected]
    src_text = " ".join(l.text for l in letter.content_lines() if l.section != "HEADER")
    n = len(checklist) or 1
    return {
        "safety_points": len(checklist),
        "high_priority_points": sum(1 for p in checklist if p.priority == "high"),
        "coverage_final_pct": round(100 * covered / n, 1),
        "coverage_by_model_pct": round(100 * covered_by_model / n, 1) if model_lines else None,
        "plan_sentences": len(sents),
        "sentences_with_citation_pct": round(100 * sum(1 for s in sents if s.lines) / (len(sents) or 1), 1),
        "model_sentences_accepted": sum(1 for s in sents if s.origin == "model"),
        "model_sentences_rejected": len(rejected),
        "reject_reasons": sorted({r for s in rejected for r in s.issues}),
        "grade_letter": fk_grade(src_text),
        "grade_plan": fk_grade(plan.text()),
        "jargon_letter": jargon_count(src_text),
        "jargon_plan": jargon_count(plan.text()),
        "engine": plan.engine,
    }
