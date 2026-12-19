"""TeachBack Gradio app.

Run:  python app.py            (rules only, works anywhere)
      TEACHBACK_BASE_URL=http://localhost:11434/v1 TEACHBACK_MODEL=medgemma2-e4b python app.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from pathlib import Path

import gradio as gr
import requests

from teachback import render, tracker
from teachback.llm import OpenAICompatBackend
from teachback.ocr import image_to_text
from teachback.pipeline import run
from teachback.quiz import grade_choice, grade_free_text

ROOT = Path(__file__).parent
SAMPLES = {p.stem.split("_", 1)[1].replace("_", " ").title(): p for p in sorted((ROOT / "samples").glob("*.txt"))}
MAX_Q = 6
ENGINES = ["Simple (no AI)", "AI on this computer (MedGemma)"]
DEFAULT_URL = os.environ.get("TEACHBACK_BASE_URL", "http://localhost:11434/v1")
DEFAULT_MODEL = os.environ.get("TEACHBACK_MODEL", "medgemma2-e4b")
LANGS = ["English", "Spanish", "French", "German", "Portuguese", "Italian"]


def ai_status(base_url=DEFAULT_URL, model=DEFAULT_MODEL):
    """(ready, sentence) for the AI on this computer. Quick check, never raises."""
    try:
        r = requests.get(base_url.rstrip("/") + "/models", timeout=2)
        r.raise_for_status()
        names = [m.get("id", "") for m in r.json().get("data", [])]
    except Exception:  # noqa: BLE001
        return False, "AI is not running. Start Ollama, or use Simple mode, which needs no AI."
    if model in names or f"{model}:latest" in names:
        return True, f"AI is ready ({model})."
    return False, f"The AI server is running, but the model '{model}' is not installed. Use Simple mode, or install MedGemma (see README)."


def default_engine():
    return ENGINES[1] if ai_status()[0] else ENGINES[0]


def make_backend(engine, base_url, model):
    if engine == ENGINES[0]:
        return None
    return OpenAICompatBackend(base_url=base_url.strip(), model=model.strip())


def load_sample(name):
    return SAMPLES[name].read_text() if name in SAMPLES else ""


def read_photo(path, engine, base_url, model):
    if not path:
        return gr.update(), "Add a photo first."
    text, note = image_to_text(path, make_backend(engine, base_url, model))
    if text:
        note += ". Check every dose and date against the paper letter; a photo can be misread."
    return text, note


def test_connection(engine, base_url, model):
    if engine == ENGINES[0]:
        return "Rules-only mode needs no model."
    ok, msg = OpenAICompatBackend(base_url=base_url.strip(), model=model.strip()).ping()
    return msg


def explain_failure(ex, backend) -> str:
    """Says what went wrong in words a person can act on."""
    if isinstance(ex, requests.HTTPError) and ex.response is not None and ex.response.status_code == 404:
        _, msg = backend.ping()
        return f"The model server has no model called '{backend.model}'. {msg}. Type one of those names in Model name, or install MedGemma (see README)"
    if isinstance(ex, requests.Timeout):
        return "The model took longer than the time limit"
    if isinstance(ex, requests.ConnectionError):
        return f"Cannot reach the model server at {backend.base_url}. Start Ollama or llama-server"
    return f"Model server failed ({ex.__class__.__name__}: {ex})"


def analyse(letter_text, engine, base_url, model, language, grade):
    if not letter_text.strip():
        raise gr.Error("Paste a discharge letter or pick a sample first.")
    backend = make_backend(engine, base_url, model)
    try:
        result = run(letter_text, backend=backend, language=language, target_grade=int(grade))
    except Exception as ex:  # noqa: BLE001
        if backend is None:
            raise
        gr.Warning(f"{explain_failure(ex, backend)}. Showing the rules-only plan instead.")
        result = run(letter_text, backend=None, language=language, target_grade=int(grade))

    tmp = Path(tempfile.mkdtemp())
    (tmp / "teachback_result.json").write_text(json.dumps(result.to_dict(), indent=2))
    (tmp / "medications_fhir.json").write_text(json.dumps(result.fhir, indent=2))

    tr = tracker.build(result.points)
    start = tracker.discharge_date(letter_text, dt.date.today()).isoformat()
    radios = []
    for i in range(MAX_Q):
        if i < len(result.quiz):
            q = result.quiz[i]
            radios.append(gr.update(visible=True, label=f"{i + 1}. {q.prompt}", choices=q.options, value=None))
        else:
            radios.append(gr.update(visible=False, choices=[], value=None))
    first = result.quiz[0].prompt if result.quiz else "No quiz questions for this letter."
    return [
        render.plan_html(result),
        render.letter_html(result),
        render.checklist_html(result),
        render.metrics_html(result),
        [q.to_dict() for q in result.quiz],
        f"In your own words: {first}",
        "",
        "",
        [str(tmp / "teachback_result.json"), str(tmp / "medications_fhir.json")],
        *radios,
        tr,
        start,
    ]


def check_answers(quiz_state, *answers):
    from teachback.quiz import Question

    qs = [Question(**q) for q in (quiz_state or [])]
    if not qs:
        return "Make a care plan first.", ""
    grades = [grade_choice(q, a) for q, a in zip(qs, answers)]
    return render.quiz_results_html(qs, grades), render.nurse_html(qs, grades)


def check_own_words(quiz_state, answer, engine, base_url, model):
    from teachback.quiz import Question

    if not quiz_state:
        return "Make a care plan first."
    q = Question(**quiz_state[0])
    g = grade_free_text(q, answer, make_backend(engine, base_url, model))
    state = "ok" if g.correct else "no"
    return f'<div class="tb-card"><span class="pill {state}">{"understood" if g.correct else "review"}</span><p>{render.e(g.feedback)}</p></div>'


def _dates(start_text, today_text):
    today = tracker.parse_day(today_text, dt.date.today())
    return tracker.parse_day(start_text, today), today


def _help_html(tr):
    if not tr or not tr["warnings"]:
        return ""
    cards = []
    for w in tr["warnings"]:
        emergency = w["level"] == "emergency"
        who = "Call 911" if emergency else "Call your doctor"
        cards.append(f'<div class="{"tb-emerg" if emergency else "tb-card"}"><b>{who}</b> if {render.e(w["text"])}</div>')
    return '<div class="tb-h">When to get help</div>' + "".join(cards)


def build_today(tr, start_text, today_text, done):
    if not tr:
        return gr.update(choices=[], value=[]), "", "", None, "", "", ""
    start, today = _dates(start_text, today_text)
    p = tracker.progress(tr, start, today)
    items = tracker.todays_items(tr, start, today)
    keys = {k for k, _ in items}
    checked = [k for k in (done or []) if k in keys]
    path = Path(tempfile.mkdtemp()) / "teachback_reminders.ics"
    path.write_text(tracker.ics(tr, start, today), encoding="utf-8")
    return (
        gr.update(choices=[(label, key) for key, label in items], value=checked),
        tracker.stats_html(p, len(checked), len(items)),
        tracker.timeline_html(p),
        str(path),
        _help_html(tr),
        tracker.tips_html(tr),
        tracker.spoken_summary(tr, start, today),
    )


def save_done(ticked, tr, start_text, today_text, done):
    start, today = _dates(start_text, today_text)
    ticked = list(ticked or [])
    kept = [k for k in (done or []) if not k.startswith(today.isoformat() + " ")]
    if not tr:
        return kept + ticked, ""
    p = tracker.progress(tr, start, today)
    total = len(tracker.todays_items(tr, start, today))
    return kept + ticked, tracker.stats_html(p, len(ticked), total)


HOW_IT_WORKS = """<div class="tb-card"><div class="tb-h">How TeachBack works, step by step</div>
<ol class="tb-how">
<li><b>Reads the letter with rules.</b> Finds medicines, doses, how often, how long, follow-up waits and warning signs. Each one keeps its line number.</li>
<li><b>The model writes the plain sentences.</b> MedGemma 2 E4B (4-bit) rewrites each point at the reading grade you choose, and must point to the line it came from.</li>
<li><b>A checker tests every sentence.</b> Changed numbers, lost warnings and new medicine names are blocked. The rule-based sentence is used instead and marked "checked rewrite".</li>
<li><b>Missing safety points come back.</b> If the model leaves out a warning, TeachBack adds it back and marks it "added for safety".</li>
<li><b>The schedule is not AI.</b> Dose times, days passed, days left and reminders come from the letter's own frequencies, durations and follow-up waits. Nothing is guessed: a medicine with no stated timing gets no reminder.</li>
<li><b>The quiz checks understanding.</b> Multiple-choice answers are graded by rule. A typed explanation is matched on key words, and the model may also judge it when connected.</li>
</ol>
<p><b>Limits:</b> synthetic demo letters only. Check every dose against the paper letter. TeachBack does not give medical advice.</p></div>"""

THEME = gr.themes.Soft(primary_hue="orange", neutral_hue="stone")

INTRO = """<div class="tb-card"><div class="tb-h" style="font-size:1.6rem">TeachBack</div>
<p>Turns a hospital discharge letter into a plain-language care plan where <b>every sentence links to the line it came from</b>,
then checks what the patient actually understood with a short teach-back quiz. Runs offline on a small open medical model.</p>
<div class="tb-banner">Demo only. Sample letters are synthetic. TeachBack explains what the care team wrote; it does not give medical advice.</div></div>
<div class="tb-card tb-how"><div class="tb-h">How the model runs fast</div>
<ul>
<li><b>Small model, 4-bit quantised:</b> MedGemma 2 E4B in Q4_K_XL GGUF format (about 1.5 GB on disk), served by Ollama or llama.cpp.</li>
<li><b>Thinking turned off</b> (<code>reasoning_effort: none</code>). With thinking on, the model used its whole token budget reasoning and returned nothing.</li>
<li><b>Measured:</b> median 17 seconds per letter on a Kaggle T4 GPU. Laptop and phone speed are not measured yet.</li>
<li><b>No answer in 90 seconds?</b> The app shows the rules-only plan with a warning. Press Stop at any time.</li>
</ul></div>"""


def build_ui():
    with gr.Blocks(title="TeachBack") as demo:
        gr.HTML(INTRO)
        quiz_state = gr.State([])
        tracker_state = gr.State(None)
        done_store = gr.BrowserState([], storage_key="teachback_done_v1")
        with gr.Row():
            with gr.Column(scale=2):
                sample = gr.Dropdown(list(SAMPLES), label="Try a synthetic sample letter", value=None)
                letter = gr.Textbox(label="Discharge letter text", lines=14, placeholder="Paste the letter here, or read it from a photo below.")
                with gr.Accordion("Read the letter from a photo", open=False):
                    photo = gr.Image(type="filepath", label="Photo of the letter")
                    photo_btn = gr.Button("Read photo and explain it", variant="primary")
                    photo_note = gr.Markdown()
            with gr.Column(scale=1):
                engine = gr.Radio(ENGINES, value=default_engine(), label="How should the plan be written?")
                ai_line = gr.Markdown(ai_status()[1])
                with gr.Accordion("Advanced: change the AI server (most people never need this)", open=False):
                    base_url = gr.Textbox(DEFAULT_URL, label="AI server address (Ollama or llama.cpp, OpenAI compatible)")
                    model = gr.Textbox(DEFAULT_MODEL, label="AI model name")
                    ping_btn = gr.Button("Check the AI server", size="sm")
                    ping_out = gr.Markdown()
                language = gr.Dropdown(LANGS, value="English", label="Plan language")
                grade = gr.Slider(4, 8, value=6, step=1, label="Target reading grade")
        with gr.Row():
            go = gr.Button("Make my care plan", variant="primary")
            regen = gr.Button("Regenerate")
            stop = gr.Button("Stop", variant="stop")
        status = gr.Markdown(elem_classes="tb-status")

        with gr.Tabs():
            with gr.Tab("Today"):
                with gr.Row():
                    start_in = gr.Textbox(label="Day 1 of the plan (discharge date, YYYY-MM-DD)", value="")
                    today_in = gr.Textbox(label="Today (leave blank for today's date)", value="", placeholder="YYYY-MM-DD")
                with gr.Row():
                    speak_btn = gr.Button("Read today aloud", variant="primary")
                    quiet_btn = gr.Button("Stop reading")
                    large = gr.Checkbox(label="Large text", value=False)
                speech_box = gr.Textbox(visible=True, elem_classes="tb-hidden", interactive=False)
                help_out = gr.HTML()
                gr.HTML(tracker.WHO_TO_CALL)
                stats_out = gr.HTML()
                timeline_out = gr.HTML()
                todo = gr.CheckboxGroup(label="Tick each dose when you have taken it", choices=[])
                ics_file = gr.File(label="Reminders for your phone calendar (.ics). Open it once to add every dose alarm.", interactive=False)
                tips_out = gr.HTML()
                gr.Markdown("Ticks are saved in this browser. The phone calendar file rings even when this app is closed.")
            with gr.Tab("Care plan"):
                with gr.Row():
                    plan_out = gr.HTML()
                    letter_out = gr.HTML()
            with gr.Tab("Teach-back quiz"):
                radios = [gr.Radio(visible=False, choices=[], label="") for _ in range(MAX_Q)]
                check_btn = gr.Button("Check my answers", variant="primary")
                quiz_out = gr.HTML()
                own_q = gr.Markdown()
                own_a = gr.Textbox(label="Your answer", lines=2)
                own_btn = gr.Button("Check my explanation")
                own_out = gr.HTML()
            with gr.Tab("For the nurse"):
                nurse_out = gr.HTML("<p>Answer the quiz to see which points need review.</p>")
                checklist_out = gr.HTML()
                files = gr.File(label="Downloads: full result and FHIR medication list", file_count="multiple")
            with gr.Tab("Safety metrics"):
                metrics_out = gr.HTML()
            with gr.Tab("How it works"):
                gr.HTML(HOW_IT_WORKS)

        sample.change(load_sample, sample, letter)
        PLAN_OUT = [plan_out, letter_out, checklist_out, metrics_out, quiz_state, own_q, quiz_out, own_out, files, *radios, tracker_state, start_in]
        TODAY_IN = [tracker_state, start_in, today_in, done_store]
        TODAY_OUT = [todo, stats_out, timeline_out, ics_file, help_out, tips_out, speech_box]
        photo_btn.click(read_photo, [photo, engine, base_url, model], [letter, photo_note]).then(
            lambda text, *rest: analyse(text, *rest) if text.strip() else [gr.update()] * len(PLAN_OUT),
            [letter, engine, base_url, model, language, grade],
            PLAN_OUT,
        ).then(build_today, TODAY_IN, TODAY_OUT)
        ping_btn.click(test_connection, [engine, base_url, model], ping_out)
        demo.load(lambda: ai_status()[1], None, ai_line)
        plan_io = dict(
            fn=analyse,
            inputs=[letter, engine, base_url, model, language, grade],
            outputs=PLAN_OUT,
        )
        go_ev = go.click(**plan_io)
        go_ev.then(build_today, TODAY_IN, TODAY_OUT)
        regen_ev = regen.click(**plan_io)
        regen_ev.then(build_today, TODAY_IN, TODAY_OUT)
        stop.click(
            lambda: "Stopped. Press Make my care plan or Regenerate to try again.",
            None,
            status,
            cancels=[go_ev, regen_ev],
        )
        speak_btn.click(None, [speech_box], None, js="(t) => { window.speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t || 'Make a care plan first.'); u.rate = 0.9; u.lang = 'en-US'; window.speechSynthesis.speak(u); }")
        quiet_btn.click(None, None, None, js="() => { window.speechSynthesis.cancel(); }")
        large.change(None, [large], None, js="(v) => { document.body.classList.toggle('tb-large', v); }")
        start_in.change(build_today, TODAY_IN, TODAY_OUT)
        today_in.change(build_today, TODAY_IN, TODAY_OUT)
        todo.input(save_done, [todo, tracker_state, start_in, today_in, done_store], [done_store, stats_out])
        check_btn.click(check_answers, [quiz_state, *radios], [quiz_out, nurse_out])
        own_btn.click(check_own_words, [quiz_state, own_a, engine, base_url, model], own_out)
    return demo


if __name__ == "__main__":
    build_ui().queue().launch(
        server_name=os.environ.get("HOST", "127.0.0.1"),
        server_port=int(os.environ.get("PORT", 7860)),
        share=os.environ.get("TEACHBACK_SHARE") == "1",
        css=render.CSS,
        theme=THEME,
    )
