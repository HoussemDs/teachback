# TeachBack: Discharge Letters Patients Understand

Paste these sections into the Devpost project page. Replace anything in [brackets] after your own MedGemma run.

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

## How we built it

- **Parsing and safety checklist (no model):** the letter is split into numbered lines and sections. Rules pull out every medication with its change status (new, changed, stopped, continue), dose and frequency, every warning sign with its urgency, every follow-up and home-care rule.
- **Plain language with MedGemma 2 E4B:** Google's new 4B medical model, running locally through Ollama or llama.cpp. For each section it returns JSON sentences, each with the line numbers it is based on.
- **Grounding checks:** each model sentence is accepted only if its cited lines exist in that section, every number in it appears in those lines, every medicine it names appears in those lines, and no "do not", "stop" or "avoid" was lost. Blocked sentences are replaced with a rule-based rewrite of the same line, and any safety point the model skipped is added back.
- **Quiz:** generated from the checklist, not from free model output, so every correct answer traces to a line. The own-words answer is judged by the model with a keyword fallback.
- **Front end:** Gradio, with a warm, readable layout for patients and families.
- **Model-swappable backend:** any OpenAI-compatible server works, so the same code runs on a laptop CPU, a free Kaggle GPU with the 26B MoE, or with no model at all.

## Challenges we ran into

- **Small models make small, dangerous mistakes.** A changed dose reads perfectly fluently. We wrote a mock model that deliberately doubles doses, flips "do not" into "you can", cites lines that do not exist and invents drugs, and used it as a test harness until every one of those was blocked.
- **Letters are messy.** Headers come in many spellings ("When to seek help", "Return precautions", "Red flags"), and titles like "Emergency Department Discharge" look like sections. The parser maps them onto a few canonical sections.
- **Quiz distractors that are secretly right.** "In 1 week" and "in 7 days" are the same answer, and "once a day" is not wrong if the answer is "once a day in the morning". We added checks so no wrong option overlaps the right one.
- **Reading level is not just short words.** We track a reading grade and a count of medical jargon words, and retry a section once if it stays too hard.

## Accomplishments that we're proud of

- 100% of plan sentences carry a source line, and 100% of the safety checklist reaches the plan, on all five test letters.
- In the adversarial test, all 18 injected bad sentences were blocked before reaching the patient.
- Medical jargon words dropped from 37 to 3 across the five letters in rules-only mode.
- With MedGemma 2 E4B (Q4, Ollama, Kaggle T4 x2) on the five test letters: 100% of safety points covered by the model's own sentences, 3 of 111 model sentences blocked by the grounding checks, median reading grade 6.9 to 4.3, median 17 seconds per letter.
- The same five letters as images: MedGemma 2 read back every number and all 22 medicines (clean synthetic images).

## What we learned

Grounding is a product feature, not a research detail. A plain sentence with a visible source line is something a nurse can trust in seconds. We also learned that a smaller model plus strict checks beats a bigger model with no checks for this job.

## What's next for TeachBack

- A small reader study: the same quiz after reading the original letter and after reading the TeachBack plan.
- An Android build with MedGemma 2 E4B on LiteRT-LM, fully offline at the bedside.
- Read-aloud and spoken answers for patients with low literacy or poor eyesight.
- A follow-up call two days after discharge that reuses the same checklist and quiz.
