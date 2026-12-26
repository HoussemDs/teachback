# TeachBack

**Discharge letters patients understand, and proof that they did.**

TeachBack turns a hospital discharge letter into a plain-language care plan where every sentence links to the exact line of the letter it came from. Then it runs a short teach-back quiz to find what the patient did not understand, before they leave the ward. It runs offline on small open models: MedGemma 2 E4B on a computer, Qwen2.5 1.5B inside the Android app. The letter never leaves the device once the 1.6 GB model is downloaded. Spoken quiz answers use Android's own speech recognizer, which is offline only if the phone has the language pack installed; you can type the answer instead.

The Android app is built for older patients in Canada and the USA: large text and buttons, English, French (Canada) and Spanish (US), read-aloud on every card, spoken answers, today's doses with reminders, and a one-tap Help button for 911, 811 and Poison Control.

GenHacks 2026, Healthcare and Environmental track.

**Why this is different:** every care-plan sentence cites a line of the letter, automated checks block changed numbers, unsupported medicine names and lost "do not" warnings (with the limits listed under Safety and scope), a quiz finds what the patient still misses, and it runs offline on a mid-range phone.

**Results at a glance** (details and limits below):
- On public clinical notes the same model with no checks put a number that is not in the source in 10% of items (3 of 30); TeachBack added none. That 0% is by design, since the same check gates and scores.
- Source letters read at grade 10.1 and 12.5; TeachBack plans read at grade 3.8 and 5.1.
- A mock model that doubles doses and invents warfarin: 18 of 18 bad sentences blocked (a unit test, not a miss rate).
- One mid-range phone, one letter, fully offline: 220 to 230 seconds, 13 model sentences accepted, none rejected.
- No clinician has reviewed the output yet.

## Try it on Android

<img src="docs/qr_apk.png" width="180" alt="QR code: download the TeachBack APK"> &nbsp;&nbsp; <a href="https://youtu.be/9VP4QVFeJss"><img src="https://img.youtube.com/vi/9VP4QVFeJss/hqdefault.jpg" width="240" alt="Watch the TeachBack demo video"></a>

**[Watch the demo video](https://youtu.be/9VP4QVFeJss)**

Scan with a 64-bit (arm64) Android phone (Android 8 or newer), or open [TeachBack.apk](https://github.com/HoussemDs/teachback/releases/latest/download/TeachBack.apk). Allow "install unknown apps" when asked. The app works at once without the AI. For simpler words and French or Spanish plans, open **More** and download the AI (1.6 GB, once, Wi-Fi recommended, about 6 GB of RAM needed). After that it runs fully offline. The downloadable APK is the 19 December build; newer safety and voice changes are in the source.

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

   A blocked sentence is replaced by a rule-based rewrite of the same line. If the model skips a safety point, TeachBack adds it back. 100% of the rule-extracted checklist lines end up cited in the plan (the extractor was written on the same five synthetic letters), and the app shows how much the model covered on its own.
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

The model sits behind any OpenAI-compatible server (Ollama, llama.cpp's llama-server, vLLM), so the same code runs MedGemma 2 E4B on a laptop CPU or a free Kaggle GPU, any other small model, or no model at all (rules-only mode, which still gives a cited plan and the quiz).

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
| `android/` | Android app: the same Python package through Chaquopy, a WebView screen (`assets/ui`), Kotlin bridge for voice, camera (ML Kit OCR), reminders and the on-device model (LiteRT-LM) |

### The phone app

The Android app runs the same `teachback` package. The rules plan shows in under a second; the on-device model then rewrites one section at a time and each card updates as its section passes the grounding checks. The model loads only when a plan asks for it, runs on the CPU, frees its memory after each plan, when the camera opens and when the app leaves the screen, and stops if the phone reports a severe thermal state. An earlier build ran the model on the GPU at app start: with the camera open, the test phone froze and shut down. That is why it is CPU only.

## Results

The rules-only, adversarial and MedGemma numbers below come from `python eval/evaluate.py` on the five synthetic letters in `samples/`. The model comparison, phone, photo and public-dataset results are described in their own paragraphs.

**Rules-only engine (no model):** 62 safety points across 5 letters, 100% covered, 100% of plan sentences cited, medical jargon words cut from 37 to 3.

**Adversarial test:** a mock model (`tests/mock_llm_server.py`) answers like a careless small model: it doubles a dose, flips "do not take ibuprofen" into "you can take ibuprofen", cites a line that does not exist and invents "take warfarin 10 mg". Every one of these sentences was blocked (18 across the 5 letters) and none reached the plan. See `eval/results_mock_adversarial.md`.

**MedGemma 2 E4B** (UD-Q4_K_XL, Ollama, Kaggle T4 x2, thinking disabled, after the prompt fix): the model's own sentences covered 100% of safety points on 4 of 5 letters and 64.3% on the heart failure letter; 9 of 102 model sentences were blocked by the grounding checks; median reading grade of the plan 4.9 (letters 6.9); median 16 seconds per letter, but 296 seconds for the heart failure letter. Final coverage stays 100% on every letter because blocked or missing points are filled from the rules. See `eval/results.md`.

**Small models for the phone**, same five letters, same checks, Kaggle T4, Q4 through Ollama (`eval/kaggle_out/`):

| Model | Safety points covered by the model (mean %) | Model sentences blocked | Median plan grade | Median seconds per letter |
|---|---|---|---|---|
| MedGemma 2 E4B | 92.9 | 9 of 102 | 4.9 | 16.0 |
| Qwen2.5 1.5B | 98.8 | 0 of 55 | 5.5 | 3.5 |
| LFM3 1.7B | 63.2 | 12 of 60 | 6.0 | 5.0 |
| OpenMed Qwen3 1.7B Clinical | 36.1 | 1 of 26 | 5.2 | 4.2 |
| Gemma 3 1B | 11.8 | 33 of 43 | 5.5 | 11.7 |

Qwen2.5 1.5B was the only model under 2 GB with no blocked sentence, so the Android app uses it (Apache 2.0, LiteRT-LM q8 file, 1.6 GB). Gemma 3 1B letters where the model produced nothing usable count as 0.

**On a real phone** (Xiaomi Redmi Note 14, MediaTek Helio G99, 6 GB RAM, Android 16, Qwen2.5 1.5B q8 on CPU, 4 threads, 19 December 2026): heart failure letter in 220 to 230 seconds, 6 model calls, 13 model sentences accepted, 0 blocked, 100% of safety points covered by the model, plan grade 4.5 (letter 5.8), medical jargon words 14 to 1. Battery temperature stayed under 35 C (it started at 29.6 C); free memory never went under 2.2 GB. One phone and one letter: treat these as a first measurement, not a benchmark.

**Photos:** the five letters drawn as slightly rotated images and read by MedGemma 2: every number in each letter was read back and all 22 medicines were found. These are clean synthetic images, not real phone photos. Reproduce with `python eval/photo_test.py --out out` against a running model server.

**Public datasets** (MedGemma 2 E4B Q4, Kaggle T4 x2, 30 items each, seed 0, no failed item; `eval/benchmark.py`). Reading grade is Flesch-Kincaid. "Raw" is the same model asked to simplify with no checks.

| Set | Notes scanned, parsed | Source grade | Raw model grade | TeachBack grade | New numbers, raw | New numbers, TeachBack | Model sentences accepted, blocked | Seconds, raw / TeachBack |
|---|---|---|---|---|---|---|---|---|
| MTSamples | 108, 65.7% | 10.1 | 3.0 | 3.8 | 10% | 0% | 838, 122 | 12 / 56 |
| Asclepius | 3000, 61.9% | 12.5 | 3.4 | 5.1 | 10% | 0% | 618, 91 | 8 / 31 |

Plain reading: the raw model writes simpler text but put a number that is not in the letter in 3 of 30 items on each set (10%, no confidence interval). TeachBack's 0% is by design: the same numeric check that gates sentences also scores them, so it shows the filter runs, not independent faithfulness. Only notes the parser could split were used. Flesch-Kincaid rewards short sentences, so the raw model's lower grade is not evidence it is easier to understand. TeachBack reads a little higher (grade 3.8 and 5.1 against 3.0 and 3.4) because it keeps the doses, dates and warnings, and it never added a number. It is also about 4 times slower, because each sentence is checked and sections are retried. On PLABA (30 items) the source reads at grade 16.4 and the human plain-language rewrite at 13.9; the raw model got 3.9. Charts: `docs/charts/`.

![Reading grade](docs/charts/2_reading_grade.png)
![New numbers](docs/charts/3_new_numbers.png)

## Run it

Requirements: Python 3.10+.

```bash
git clone https://github.com/HoussemDs/teachback && cd teachback
python -m venv .venv && source .venv/bin/activate      # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
python app.py                                           # rules-only mode at http://127.0.0.1:7860
```

### With MedGemma 2 E4B on your own computer

Speed was measured on a Kaggle T4 GPU. On one laptop CPU, a single run on the heart failure letter took about 7 minutes; RAM use was not measured.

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

### Build the Android app

The app needs JDK 17 and the Android SDK (API 35). Gradle copies `teachback/*.py` and `samples/*.txt` into the app before each build.
```bash
cd android
./gradlew assembleDebug    # or a local Gradle 8.14: gradle assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

### On a free Kaggle or Colab GPU

Open `notebooks/teachback_kaggle_gpu.ipynb`. It installs Ollama, pulls MedGemma 2 E4B and runs the evaluation. Set `RUN_APP = True` to also start the app with a public Gradio link.

### Tests

```bash
pip install pytest
pytest -q
```

## Safety and scope

- TeachBack explains what the care team wrote. It does not diagnose, change treatment or give new advice.
- Every care-plan sentence passes the automated checks above, or is a rule-based rewrite of a cited line. One exception: when the model judges the own-words quiz answer, its short note on what was missed is shown without these checks. Automated checks are not clinical review.
- Known limits, not measured: (1) no clinician reviewed any accepted model sentence; (2) the rule extractor was developed on the same five synthetic letters it is scored on, with no held-out letters; (3) the checks do not compare units (mg against mcg), do not check numbers spelled as words, can miss a new drug name without a common ending (for example aspirin), only guard "do not", "stop", "avoid" and "never", and can miss a changed word (in one laptop run "2 g of sodium" became "2 grams of salt"); (4) the adversarial test is 18 sentences from a mock written by the authors, so it is a unit test, not a miss rate; (5) photo tests used clean synthetic images, and an OCR misread is cited faithfully and passes the checks, so check doses against the paper letter; (6) the phone result is one phone and one letter.
- Emergency warning signs are pinned to the top of the plan.
- The quiz feeds a nurse review list. The nurse stays in charge.
- All sample letters are synthetic and written for this project. No real patient data was used.
- MedGemma is not cleared for clinical use. This is a research prototype.

## Built with

Python, Gradio, MedGemma 2 E4B (Google, HAI-DEF terms), llama.cpp and Ollama for local inference, the OpenAI-compatible chat API, FHIR R4, RapidOCR (optional), pytest. Android: Kotlin, Chaquopy (Python on Android), LiteRT-LM with Qwen2.5 1.5B Instruct (Apache 2.0), Google ML Kit text recognition, Android TextToSpeech and speech recognition. Demo video narration: synthetic speech from Piper text-to-speech with the LJSpeech voice. AI coding assistance: Claude (Anthropic) helped write and test the code, as the GenHacks rules ask entrants to disclose.

## What is next

- Run the 5-question quiz with real readers, original letter versus TeachBack plan, and report the change.
- Make the phone faster: about 4 minutes per letter on a mid-range phone is too long. Fewer, shorter model calls are the first step.
- Translate the rules-based sentences and the quiz into French and Spanish. Today the quiz is English only, and a French or Spanish plan needs the model.
- Test with a real photo of a printed letter, and with older adults.
- The same pipeline can drive a follow-up phone call after discharge: the checklist and quiz are already structured data.

## License

Code: MIT. MedGemma 2 weights: Health AI Developer Foundations terms of use. Qwen2.5 1.5B Instruct weights: Apache 2.0 (downloaded by the app from huggingface.co/litert-community, not bundled).
