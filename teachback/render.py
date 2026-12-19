"""HTML views for the Gradio app. Warm beige theme, no external assets."""
from __future__ import annotations

import html

from .pipeline import Result
from .readability import label

CSS = """
:root, .gradio-container { --tb-bg:#f4ede1; --tb-card:#fbf7f0; --tb-ink:#3a2e25; --tb-soft:#7a6a5a;
  --tb-line:#e3d7c4; --tb-accent:#b4563a; --tb-olive:#5f6f33; --tb-amber:#b7832a; --tb-rose:#a8443a; }
.gradio-container { background: var(--tb-bg) !important; color: var(--tb-ink); font-family: 'Source Sans 3', 'Segoe UI', sans-serif; }
.tb-card { background: var(--tb-card); border: 1px solid var(--tb-line); border-radius: 22px; padding: 16px 18px; margin-bottom: 12px; box-shadow: 0 2px 10px rgba(92,66,40,.06); }
.gradio-container button, .gradio-container input, .gradio-container textarea, .gradio-container .block, .gradio-container .gr-box { border-radius: 16px !important; }
.gradio-container button { min-height: 44px; font-weight: 600; }
.tb-how { font-size:.92rem; line-height:1.5; color: var(--tb-ink); }
.tb-how li { margin: 4px 0; }
.tb-status { font-size:.9rem; color: var(--tb-soft); margin: 4px 2px; }
.tb-h { font-family: Georgia, 'Iowan Old Style', serif; color: var(--tb-ink); margin: 6px 0 10px; font-size: 1.15rem; }
.tb-plan p { margin: 6px 0; line-height: 1.55; font-size: 1.02rem; }
.tb-cite { display:inline-block; margin-left:6px; padding:0 7px; border-radius:9px; font-size:.75rem; font-weight:600;
  background:#efe2cf; color: var(--tb-accent) !important; text-decoration:none !important; border:1px solid #e0cbb0; }
.tb-cite:hover { background: var(--tb-accent); color:#fff8ef !important; }
.tb-tag { font-size:.7rem; margin-left:6px; padding:1px 6px; border-radius:8px; border:1px solid var(--tb-line); color: var(--tb-soft); }
.tb-tag.fallback { border-color:#d9b98a; color: var(--tb-amber); }
.tb-tag.repair { border-color:#d7a59c; color: var(--tb-rose); }
.tb-letter { font-family: 'JetBrains Mono', 'Fira Code', monospace; font-size:.86rem; max-height: 640px; overflow:auto; }
.tb-letter div { padding: 2px 6px; border-left: 3px solid transparent; white-space: pre-wrap; }
.tb-letter div:target { background: #f6dfc6; border-left-color: var(--tb-accent); }
.tb-letter .no { color: var(--tb-soft); display:inline-block; width: 2.6em; user-select:none; }
.tb-letter .k-medication { border-left-color:#d9b98a; } .tb-letter .k-warning { border-left-color:#d7a59c; }
.tb-letter .k-follow_up { border-left-color:#b8c48f; } .tb-letter .k-self_care { border-left-color:#e3d7c4; }
.tb-letter .hdr { font-weight:700; color: var(--tb-ink); }
.tb-grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap:10px; }
.tb-stat { background: var(--tb-card); border:1px solid var(--tb-line); border-radius:18px; padding:12px; }
.tb-stat .v { font-size:1.6rem; font-family: Georgia, serif; color: var(--tb-accent); }
.tb-stat .l { font-size:.8rem; color: var(--tb-soft); }
table.tb-t { width:100%; border-collapse: collapse; font-size:.9rem; }
table.tb-t td, table.tb-t th { border-bottom:1px solid var(--tb-line); padding:6px 8px; text-align:left; vertical-align: top; }
.pill { padding:1px 8px; border-radius:9px; font-size:.75rem; font-weight:600; }
.pill.high { background:#f3d6cf; color: var(--tb-rose); } .pill.medium { background:#f1e4c9; color: var(--tb-amber); }
.pill.low { background:#e6ead6; color: var(--tb-olive); } .pill.ok { background:#e2e8cf; color: var(--tb-olive); }
.pill.no { background:#f3d6cf; color: var(--tb-rose); }
.tb-banner { background:#f1e4c9; border:1px solid #e0cbb0; border-radius:18px; padding:10px 14px; color: var(--tb-ink); font-size:.92rem; }
.tb-emerg { background:#f3d6cf; border:1px solid #dfb1a6; border-radius:18px; padding:10px 14px; margin-bottom:10px; }
.tb-track { position: relative; height: 14px; margin: 44px 8px 10px; background: var(--tb-line); border-radius: 99px; }
.tb-fill { height: 100%; background: linear-gradient(90deg, var(--tb-olive), var(--tb-amber)); border-radius: 99px; transition: width .6s ease; }
.tb-now { position: absolute; top: -40px; bottom: -6px; width: 0; }
.tb-now span { position: absolute; left: 0; transform: translateX(-50%); background: var(--tb-ink); color: #fff8ef; padding: 2px 10px; border-radius: 99px; font-size: .75rem; white-space: nowrap; }
.tb-now::after { content: ""; position: absolute; left: 0; top: 22px; bottom: 0; border-left: 2px dashed var(--tb-ink); }
.tb-mark { position: absolute; top: -5px; transform: translateX(-50%); }
.tb-dot { display: block; width: 20px; height: 20px; border-radius: 50%; background: var(--tb-card); border: 3px solid var(--tb-accent); }
.tb-axis { display: flex; justify-content: space-between; font-size: .8rem; color: var(--tb-soft); margin: 0 8px; }
.tb-marks { font-size: .9rem; margin: 10px 0 4px; padding-left: 18px; }
.tb-marks li { margin: 3px 0; }
.tb-hidden { display: none !important; }
.tb-do, .tb-do b { color: var(--tb-olive); }
.tb-dont, .tb-dont b { color: var(--tb-rose); }
.tb-call a { font-weight: 700; font-size: 1.05em; color: var(--tb-accent) !important; }
.tb-call li, .tb-do li, .tb-dont li { margin: 4px 0; font-size: 1rem; }
body.tb-large, body.tb-large .gradio-container { font-size: 21px !important; }
body.tb-large .tb-card li, body.tb-large .tb-card p { font-size: 1.1em; }
body.tb-large button { min-height: 56px !important; font-size: 1.05em; }
@media (max-width: 720px) {
  .tb-card { padding: 14px 14px; border-radius: 18px; }
  .tb-grid { grid-template-columns: 1fr 1fr; gap: 8px; }
  .tb-stat .v { font-size: 1.3rem; }
  .tb-letter { max-height: 50vh; font-size: .8rem; }
  .tb-h { font-size: 1.05rem; }
  .tb-plan p { font-size: .98rem; }
  table.tb-t { font-size: .82rem; }
  .gradio-container { padding-left: 8px !important; padding-right: 8px !important; }
}
"""

ORIGIN_TAG = {
    "model": "",
    "rules": "",
    "fallback": '<span class="tb-tag fallback" title="The model sentence failed a safety check, so a checked rule-based rewrite is shown instead">checked rewrite</span>',
    "repair": '<span class="tb-tag repair" title="The model left out this safety point, so TeachBack added it back">added for safety</span>',
}
KIND_LABEL = {"medication": "Medicine", "warning": "Warning sign", "follow_up": "Appointment", "self_care": "Home care", "diagnosis": "Diagnosis"}


def e(x) -> str:
    return html.escape(str(x))


def plan_html(r: Result) -> str:
    emerg = [p for p in r.points if p.kind == "warning" and p.data.get("level") == "emergency"]
    out = ['<div class="tb-plan">']
    if emerg:
        items = "; ".join(e(p.data["symptoms"]) for p in emerg)
        out.append(f'<div class="tb-emerg"><b>Call 911 right away if:</b> {items}.</div>')
    for sec in r.plan.sections:
        out.append(f'<div class="tb-card"><div class="tb-h">{e(sec.title)}</div>')
        for s in sec.sentences:
            cites = "".join(
                f'<a class="tb-cite" href="#tb-L{n}" title="Line {n}: {e(r.letter.get(n).text.strip())}">line {n}</a>' for n in s.lines
            )
            out.append(f"<p>{e(s.text)}{cites}{ORIGIN_TAG.get(s.origin, '')}</p>")
        out.append("</div>")
    out.append("</div>")
    return "".join(out)


def letter_html(r: Result) -> str:
    kinds = {p.lines[0]: p.kind for p in r.points}
    rows = []
    for l in r.letter.lines:
        cls = "hdr" if l.is_header else f"k-{kinds.get(l.no, '')}"
        rows.append(f'<div id="tb-L{l.no}" class="{cls}"><span class="no">{l.no}</span>{e(l.text) or "&nbsp;"}</div>')
    return '<div class="tb-card tb-letter">' + "".join(rows) + "</div>"


def checklist_html(r: Result) -> str:
    cited = {}
    for sec in r.plan.sections:
        for s in sec.sentences:
            for n in s.lines:
                cited.setdefault(n, s.origin)
    rows = []
    order = {"high": 0, "medium": 1, "low": 2}
    for p in sorted(r.points, key=lambda p: (order[p.priority], p.lines[0])):
        if p.kind == "diagnosis":
            continue
        origin = cited.get(p.lines[0])
        how = {"model": "model sentence", "rules": "rule rewrite", "fallback": "checked rewrite", "repair": "added for safety"}.get(origin, "missing")
        state = "ok" if origin else "no"
        rows.append(
            f'<tr><td><span class="pill {p.priority}">{p.priority}</span></td><td>{KIND_LABEL[p.kind]}</td>'
            f"<td>{e(p.summary)}</td><td><a class='tb-cite' href='#tb-L{p.lines[0]}'>line {p.lines[0]}</a></td>"
            f'<td><span class="pill {state}">{how}</span></td></tr>'
        )
    return ('<div class="tb-card"><div class="tb-h">Safety checklist</div><table class="tb-t"><tr><th>Priority</th><th>Type</th>'
            "<th>What the patient must know</th><th>Source</th><th>In the plan as</th></tr>" + "".join(rows) + "</table></div>")


def metrics_html(r: Result) -> str:
    m = r.metrics
    cov_model = "n/a" if m["coverage_by_model_pct"] is None else f'{m["coverage_by_model_pct"]}%'
    stats = [
        (f'{m["coverage_final_pct"]}%', f'safety points covered ({m["safety_points"]} found, {m["high_priority_points"]} high priority)'),
        (cov_model, "covered by the model on its own, before repair"),
        (f'{m["sentences_with_citation_pct"]}%', "plan sentences with a source line"),
        (str(m["model_sentences_rejected"]), "model sentences blocked by grounding checks"),
        (f'{m["jargon_letter"]} to {m["jargon_plan"]}', "medical jargon words, letter to plan"),
        (f'{m["grade_letter"]} to {m["grade_plan"]}', f'reading grade, letter to plan ({label(m["grade_plan"])})'),
    ]
    cards = "".join(f'<div class="tb-stat"><div class="v">{e(v)}</div><div class="l">{e(l)}</div></div>' for v, l in stats)
    reasons = ""
    if m["reject_reasons"]:
        reasons = '<p style="margin-top:10px"><b>Why sentences were blocked:</b> ' + e("; ".join(m["reject_reasons"])) + "</p>"
    return (f'<div class="tb-card"><div class="tb-grid">{cards}</div>{reasons}'
            f'<p style="color:var(--tb-soft);font-size:.85rem;margin-top:8px">Engine: {e(m["engine"])}. Time: {m["seconds"]} s.</p></div>')


def quiz_results_html(questions, grades) -> str:
    rows = []
    for q, g in zip(questions, grades):
        state = "ok" if g.correct else "no"
        word = "understood" if g.correct else "review"
        rows.append(
            f'<div class="tb-card"><span class="pill {state}">{word}</span> <b>{e(q.prompt)}</b>'
            f"<p>{e(g.feedback)}</p><p style='color:var(--tb-soft);font-size:.85rem'>From your letter, line "
            + ", ".join(str(n) for n in q.lines) + "</p></div>"
        )
    return "".join(rows)


def nurse_html(questions, grades) -> str:
    missed = [(q, g) for q, g in zip(questions, grades) if not g.correct]
    total = len(grades)
    ok = total - len(missed)
    if not missed:
        body = "<p>All points answered correctly. No follow-up needed from the quiz.</p>"
    else:
        body = "<ul>" + "".join(f"<li><b>{e(q.prompt)}</b> Answer given: {e(g.given or 'no answer')}. Source line {q.lines[0]}.</li>" for q, g in missed) + "</ul>"
    return (f'<div class="tb-card"><div class="tb-h">For the nurse: {ok} of {total} points understood</div>{body}'
            '<p style="color:var(--tb-soft);font-size:.85rem">Go over the points above with the patient using teach-back before discharge.</p></div>')
