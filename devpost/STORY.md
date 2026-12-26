# TeachBack: Discharge Letters Patients Understand

Paste these sections into the Devpost project page.

## Inspiration

Discharge letters are written for doctors, but patients are the ones who have to follow them at home. A missed "stop taking ibuprofen" or an unknown warning sign is how people end up back in hospital.

AI can rewrite the letter in plain words, and that helps. A 2026 randomized crossover study with 48 standardized patients (Holderried et al., JMIR) found GPT-4 patient letters raised the share of key information people could fully report from 38.5% to 45.7%, and medication understanding from 50.8% to 66.9%. That still leaves more than half of the key points not fully understood, and it adds a new risk: a model can quietly change a dose.

Nurses already have a proven method for this gap, called teach-back: ask the patient to explain the plan in their own words and re-teach what they got wrong. We wanted to bring that method into the moment the letter is handed over, without sending the letter to the cloud.

## What it does

TeachBack reads a discharge letter (pasted, or from a photo) and gives three things:

1. **A cited plain-language care plan.** Every sentence links to the line of the letter it came from. Hover to see the original wording, click to jump to it.
2. **A teach-back quiz** of up to six questions built from the letter's safety points: what to do if a warning sign appears, which medicine was stopped, the new dose, when the next appointment is. One question is answered in the patient's own words.
3. **A nurse review list** with the points this patient got wrong, plus the medication list as a FHIR R4 bundle.

Emergency warning signs are pinned to the top of the plan.

**On Android, for older patients in Canada and the USA:** take a photo of the letter and the phone reads it and makes the plan on the device. The simpler AI wording needs a one-time 1.6 GB download and a phone with about 6 GB of memory; after that the letter stays on the phone. Large text and buttons, one task per screen, screens in English, French (Canada) and Spanish (US). French and Spanish plans are written by the on-device model (not yet evaluated), and the quiz is in English for now. Every card has a Listen button, and the teach-back answer can be spoken (Android speech recognition, offline only if the phone has the language pack; typing also works). A Today screen lists the doses due today, reads the day out loud and sets a reminder for each dose with a "Taken" button. A red Help button is always on screen with 911, Poison Control and, for Canada, the 811 health line.

The downloadable APK is the 19 December build; the latest safety and voice changes are in the source code.

## How we built it

- **Parsing and safety checklist (no model):** the letter is split into numbered lines and sections. Rules pull out every medication with its change status (new, changed, stopped, continue), dose and frequency, every warning sign with its urgency, every follow-up and home-care rule.
- **Plain language with MedGemma 2 E4B:** Google's new 4B medical model, running locally through Ollama or llama.cpp. For each section it returns JSON sentences, each with the line numbers it is based on.
- **Grounding checks:** each model sentence is accepted only if its cited lines exist in that section, every number written in digits appears in those lines, medicine names from the letter or with common drug endings appear in those lines, and a "do not", "stop" or "avoid" instruction is not lost. Blocked sentences are replaced with a rule-based rewrite of the same line, and any safety point the model skipped is added back. These checks do not catch everything: units (mg against mcg), numbers spelled as words, some drug names and changed words (sodium rewritten as salt) can slip through.
- **Quiz:** generated from the checklist, not from free model output, so every correct answer traces to a line. The own-words answer is judged by the model with a keyword fallback.
- **Front end:** Gradio, with a warm, readable layout for patients and families.
- **Model-swappable backend:** any OpenAI-compatible server works, so the same code runs MedGemma 2 E4B on a laptop CPU or a free Kaggle GPU, or no model at all.
- **Android app:** the same Python package runs on the phone through Chaquopy. The screen is a local web page with a Kotlin bridge for the camera (ML Kit text recognition), text-to-speech, speech recognition, alarms and the model. Qwen2.5 1.5B runs on the phone through LiteRT-LM. The rules plan shows at once, and each card is replaced as the model's version of that section passes the checks.

## Challenges we ran into

- **Small models make small, dangerous mistakes.** A changed dose reads perfectly fluently. We wrote a mock model that deliberately doubles doses, flips "do not" into "you can", cites lines that do not exist and invents drugs, and used it as a test harness until every one of those was blocked.
- **Letters are messy.** Headers come in many spellings ("When to seek help", "Return precautions", "Red flags"), and titles like "Emergency Department Discharge" look like sections. The parser maps them onto a few canonical sections.
- **Quiz distractors that are secretly right.** "In 1 week" and "in 7 days" are the same answer, and "once a day" is not wrong if the answer is "once a day in the morning". We added checks so no wrong option overlaps the right one.
- **A phone is not a small laptop.** Our first build loaded the model on the GPU as soon as the app opened. With the camera open on top, the test phone froze and shut down. The model now runs on the CPU, loads only when a plan needs it, gives its memory back after each plan and when the camera opens, and stops if the phone gets hot.
- **One typo blanks a whole app.** A doubled comma in the translation file left the phone with an empty screen. A test now parses every screen script, and any script error shows on screen instead of a blank page.
- **Reading level is not just short words.** We track a reading grade and a count of medical jargon words, and retry a section once if it stays too hard.

## Accomplishments that we're proud of

- 100% of plan sentences carry a source line, and 100% of the rule-extracted safety checklist reaches the plan, on all five synthetic test letters (the rules were written on those same letters).
- In the adversarial test, all 18 injected bad sentences were blocked before reaching the patient.
- Medical jargon words dropped from 37 to 3 across the five letters in rules-only mode.
- With MedGemma 2 E4B (Q4, Ollama, Kaggle T4 x2) on the five test letters: the model's own sentences covered every safety point on 4 of 5 letters and 64.3% on the hardest one; 9 of 102 model sentences were blocked by the grounding checks and replaced; median plan reading grade 4.9 (letters 6.9); median 16 seconds per letter on those GPUs (296 seconds for the heart failure letter).
- We compared five small models with the same checks. Qwen2.5 1.5B covered 98.8% of safety points on its own with no blocked sentence; Gemma 3 1B had 33 of 43 sentences blocked. On these five synthetic letters the checks rejected nothing from Qwen2.5 1.5B; they are a backstop, not proof of safety.
- On public data (MedGemma 2 E4B, 30 items each): MTSamples clinical notes go from grade 10.1 to 3.8 and Asclepius notes from 12.5 to 5.1. The same model with no checks put a number that is not in the source in 10% of items (3 of 30 per set); TeachBack added none, which is by design since the same check gates and scores. No clinician has reviewed the output. It reads a bit higher than the unchecked model (3.8 against 3.0) because it keeps doses and warnings, and it is about 4 times slower.
- On a real mid-range phone (Redmi Note 14, 6 GB RAM), fully offline: the heart failure letter in about 4 minutes, 13 model sentences, none blocked, 100% of safety points covered, medical jargon words 14 to 1, and the phone stayed under 35 C.
- The same five letters as images: MedGemma 2 read back every number and all 22 medicines (clean synthetic images).

## What we learned

Grounding is a product feature, not a research detail. A plain sentence with a visible source line is something a nurse can trust in seconds.

## What's next for TeachBack

- A small reader study: the same quiz after reading the original letter and after reading the TeachBack plan.
- A faster phone version: 4 minutes per letter is too long. Fewer, shorter model calls come first.
- Translate the rules-based sentences and the quiz into French and Spanish. Today the quiz is English only, and a French or Spanish plan needs the model.
- A follow-up call two days after discharge that reuses the same checklist and quiz.
