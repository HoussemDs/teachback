"""TeachBack Gradio app.

Run:  python app.py            (rules only, works anywhere)
      TEACHBACK_BASE_URL=http://localhost:11434/v1 TEACHBACK_MODEL=medgemma2-e4b python app.py
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import gradio as gr

from teachback import render
from teachback.llm import OpenAICompatBackend
from teachback.ocr import image_to_text
from teachback.pipeline import run
from teachback.quiz import grade_choice, grade_free_text

ROOT = Path(__file__).parent
SAMPLES = {p.stem.split("_", 1)[1].replace("_", " ").title(): p for p in sorted((ROOT / "samples").glob("*.txt"))}
MAX_Q = 6
ENGINES = ["Rules only (offline, no model)", "Local model server (MedGemma 2 via Ollama or llama.cpp)"]
LANGS = ["English", "Spanish", "French", "German", "Portuguese", "Italian"]
DEFAULT_ENGINE = ENGINES[1] if os.environ.get("TEACHBACK_MODEL") else ENGINES[0]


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


def analyse(letter_text, engine, base_url, model, language, grade):
    if not letter_text.strip():
        raise gr.Error("Paste a discharge letter or pick a sample first.")
    backend = make_backend(engine, base_url, model)
    try:
        result = run(letter_text, backend=backend, language=language, target_grade=int(grade))
    except Exception as ex:  # noqa: BLE001
        if backend is None:
            raise
        gr.Warning(f"Model server failed ({ex.__class__.__name__}). Showing the rules-only plan instead.")
        result = run(letter_text, backend=None, language=language, target_grade=int(grade))

    tmp = Path(tempfile.mkdtemp())
    (tmp / "teachback_result.json").write_text(json.dumps(result.to_dict(), indent=2))
    (tmp / "medications_fhir.json").write_text(json.dumps(result.fhir, indent=2))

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


THEME = gr.themes.Soft(primary_hue="orange", neutral_hue="stone")

INTRO = """<div class="tb-card"><div class="tb-h" style="font-size:1.6rem">TeachBack</div>
<p>Turns a hospital discharge letter into a plain-language care plan where <b>every sentence links to the line it came from</b>,
then checks what the patient actually understood with a short teach-back quiz. Runs offline on a small open medical model.</p>
<div class="tb-banner">Demo only. Sample letters are synthetic. TeachBack explains what the care team wrote; it does not give medical advice.</div></div>"""


def build_ui():
    with gr.Blocks(title="TeachBack") as demo:
        gr.HTML(INTRO)
        quiz_state = gr.State([])
        with gr.Row():
            with gr.Column(scale=2):
                sample = gr.Dropdown(list(SAMPLES), label="Try a synthetic sample letter", value=None)
                letter = gr.Textbox(label="Discharge letter text", lines=14, placeholder="Paste the letter here, or read it from a photo below.")
                with gr.Accordion("Read the letter from a photo", open=False):
                    photo = gr.Image(type="filepath", label="Photo of the letter")
                    photo_btn = gr.Button("Read photo and explain it", variant="primary")
                    photo_note = gr.Markdown()
            with gr.Column(scale=1):
                engine = gr.Radio(ENGINES, value=DEFAULT_ENGINE, label="Engine")
                base_url = gr.Textbox(os.environ.get("TEACHBACK_BASE_URL", "http://localhost:11434/v1"), label="Model server URL (OpenAI compatible)")
                model = gr.Textbox(os.environ.get("TEACHBACK_MODEL", "medgemma2-e4b"), label="Model name")
                ping_btn = gr.Button("Test connection", size="sm")
                ping_out = gr.Markdown()
                language = gr.Dropdown(LANGS, value="English", label="Plan language")
                grade = gr.Slider(4, 8, value=6, step=1, label="Target reading grade")
        go = gr.Button("Make my care plan", variant="primary")

        with gr.Tabs():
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

        sample.change(load_sample, sample, letter)
        photo_btn.click(read_photo, [photo, engine, base_url, model], [letter, photo_note]).then(
            lambda text, *rest: analyse(text, *rest) if text.strip() else [gr.update()] * (9 + MAX_Q),
            [letter, engine, base_url, model, language, grade],
            [plan_out, letter_out, checklist_out, metrics_out, quiz_state, own_q, quiz_out, own_out, files, *radios],
        )
        ping_btn.click(test_connection, [engine, base_url, model], ping_out)
        go.click(
            analyse,
            [letter, engine, base_url, model, language, grade],
            [plan_out, letter_out, checklist_out, metrics_out, quiz_state, own_q, quiz_out, own_out, files, *radios],
        )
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
