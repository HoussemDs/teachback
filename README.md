# TeachBack

**Discharge letters patients understand, and proof that they did.**

TeachBack turns a hospital discharge letter into a plain-language care plan where every sentence links to the exact line of the letter it came from. Then it runs a short teach-back quiz to find what the patient did not understand, before they leave the ward. It runs offline on a small open medical model (MedGemma 2 E4B), so the letter never leaves the device.

GenHacks 2026, Healthcare and Environmental track.

## The problem

Patients go home with a letter written for doctors. They miss medication changes, they do not know which symptoms mean "call 911", and they come back.

Simplifying the letter with AI helps, but it is not enough. In a 2026 randomized crossover study with 48 standardized patients (Holderried et al., JMIR 2026, e81243), GPT-4 patient letters raised the share of key information people could fully report from 38.5% to 45.7%, and medication understanding from 50.8% to 66.9%. More than half of the key points were still not fully understood.

Two gaps remain:
1. **Trust.** A language model can change a dose or drop a "do not". In a discharge letter that is a safety event.
2. **Understanding.** A simpler letter is still just a letter. Nobody checks what the patient actually took in.

## What TeachBack does

1. **Reads the letter** (pasted text, or a photo read by the vision model or by on-device OCR) and numbers every line.
2. **Builds a safety checklist** without any model: every medication change (new, changed, stopped, continue), every warning sign with its urgency, every follow-up appointment and home-care rule, each tied to its source line.
3. **Writes the plain-language plan** with MedGemma 2. Every sentence must cite the line numbers it came from.
4. **Checks every model sentence before showing it.** A sentence is blocked if it:
   - cites a line that does not exist or belongs to another section,
   - contains a number that is not in the cited lines (a changed dose),
   - names a medicine that is not in the cited lines,
   - loses a "do not", "stop" or "avoid" from the source.

   A blocked sentence is replaced by a rule-based rewrite of the same line. If the model skips a safety point, TeachBack adds it back. Coverage of the checklist is 100% by construction, and the app shows how much the model covered on its own.
5. **Runs a teach-back quiz** built from the checklist, not invented by the model: "What should you do if you have chest pain?", "Your letter talks about ibuprofen. What should you do with it now?", "What is your new dose of lisinopril?". Wrong answers get the plain explanation and the original line. One question is answered in the patient's own words and judged by the model, which is the real teach-back method nurses use.
6. **Hands the nurse a short list** of the points this patient got wrong, plus the medication list as a FHIR R4 bundle that other systems can import.

Hover any "line 17" chip in the plan to see the original sentence; click it to jump to that line in the letter.

## Architecture

```mermaid
flowchart LR
    A[Letter text or photo] --> B[Parse and number lines]
    B --> C[Safety checklist<br/>rules, no model]
    B --> D[MedGemma 2 E4B<br/>plain sentences with line citations]
    C --> E[Grounding checks<br/>numbers, drug names, warnings, citations]
    D --> E
    E --> F[Cited care plan<br/>blocked sentences replaced, missing points added]
    C --> G[Teach-back quiz]
    F --> G
    G --> H[Nurse review list]
    C --> I[FHIR MedicationRequest bundle]
```

The model sits behind any OpenAI-compatible server (Ollama, llama.cpp's llama-server, vLLM), so the same code runs MedGemma 2 E4B on a laptop or phone-class CPU, the 26B MoE on a free Kaggle GPU, or no model at all (rules-only mode, which still gives a cited plan and the quiz).

| Module | Job |
|---|---|
| `teachback/letter.py` | Number lines, find sections under many header spellings |
| `teachback/extract.py` | Medications with change status, dose, frequency; warning signs with urgency; follow-ups |
| `teachback/plan.py` | Model prompt per section, verification, fallback and coverage repair |
| `teachback/verify.py` | The grounding checks |
| `teachback/quiz.py` | Quiz from the checklist, grading, own-words grading |
| `teachback/fhir.py` | FHIR R4 MedicationRequest bundle |
| `teachback/pipeline.py` | One `run()` call returns everything as a dict, reusable by other front ends |
| `app.py` | Gradio interface |

## Results

All numbers below come from `python eval/evaluate.py` on the five synthetic letters in `samples/`.

**Rules-only engine (no model):** 62 safety points across 5 letters, 100% covered, 100% of plan sentences cited, medical jargon words cut from 37 to 3.

**Adversarial test:** a mock model (`tests/mock_llm_server.py`) answers like a careless small model: it doubles a dose, flips "do not take ibuprofen" into "you can take ibuprofen", cites a line that does not exist and invents "take warfarin 10 mg". Every one of these sentences was blocked (18 across the 5 letters) and none reached the plan. See `eval/results_mock_adversarial.md`.

**MedGemma 2 E4B** (UD-Q4_K_XL, Ollama, Kaggle T4 x2, thinking disabled): 100% of safety points covered by the model's own sentences, 3 of 111 model sentences blocked by the grounding checks, median reading grade 6.9 to 4.3, median 17 seconds per letter. See `eval/results.md`.

**Photos:** the five letters drawn as slightly rotated images and read by MedGemma 2: every number in each letter was read back and all 22 medicines were found. These are clean synthetic images, not real phone photos. Reproduce with `python eval/photo_test.py --out out` against a running model server.

**Public datasets:** `eval/benchmark.py` and `notebooks/teachback_benchmark.ipynb` run TeachBack on MTSamples discharge summaries and Asclepius synthetic notes, and compare rewrites on PLABA, with charts.

## Run it

Requirements: Python 3.10+.

```bash
git clone https://github.com/HoussemDs/teachback && cd teachback
python -m venv .venv && source .venv/bin/activate      # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
python app.py                                           # rules-only mode at http://127.0.0.1:7860
```

### With MedGemma 2 E4B on your own computer (CPU is fine, about 5 GB RAM)

MedGemma 2 is released under Google's Health AI Developer Foundations terms. Read and accept them on the model page (huggingface.co/google/medgemma-2-E4B-it) before downloading.

Option A, Ollama:
```bash
ollama pull hf.co/unsloth/medgemma-2-E4B-it-GGUF:UD-Q4_K_XL
ollama cp hf.co/unsloth/medgemma-2-E4B-it-GGUF:UD-Q4_K_XL medgemma2-e4b
TEACHBACK_BASE_URL=http://localhost:11434/v1 TEACHBACK_MODEL=medgemma2-e4b python app.py
```

Option B, llama.cpp:
```bash
llama-server -hf unsloth/medgemma-2-E4B-it-GGUF:UD-Q4_K_XL --port 8080 -c 8192 --jinja
TEACHBACK_BASE_URL=http://localhost:8080/v1 TEACHBACK_MODEL=medgemma2-e4b python app.py
```

In the app, pick "Local model server" as the engine and press "Test connection".

### On a free Kaggle or Colab GPU

Open `notebooks/teachback_kaggle_gpu.ipynb`. It installs Ollama, pulls MedGemma 2 E4B and runs the evaluation. Set `RUN_APP = True` to also start the app with a public Gradio link.

### Tests

```bash
pip install pytest
pytest -q
```

## Safety and scope

- TeachBack explains what the care team wrote. It does not diagnose, change treatment or give new advice.
- Every sentence shown to a patient is either a verified model sentence or a rule-based rewrite of a cited line.
- Emergency warning signs are pinned to the top of the plan.
- The quiz feeds a nurse review list. The nurse stays in charge.
- All sample letters are synthetic and written for this project. No real patient data was used.
- MedGemma is not cleared for clinical use. This is a research prototype.

## Built with

Python, Gradio, MedGemma 2 E4B (Google, HAI-DEF terms), Gemma 4 architecture, llama.cpp and Ollama for local inference, the OpenAI-compatible chat API, FHIR R4, RapidOCR (optional), pytest. AI coding assistance: Claude (Anthropic) helped write and test the code, as the GenHacks rules ask entrants to disclose.

## What is next

- Run the 5-question quiz with real readers, original letter versus TeachBack plan, and report the change.
- Android build with MedGemma 2 E4B through LiteRT-LM, fully offline.
- Read-aloud and voice answers for patients who cannot read the letter.
- The same pipeline can drive a follow-up phone call after discharge: the checklist and quiz are already structured data.

## License

Code: MIT. MedGemma 2 weights: Health AI Developer Foundations terms of use.
