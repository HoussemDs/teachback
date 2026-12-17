# Status, 17 December 2026

Where the work stopped and how to pick it up.

## Done
- Public repo, 15 tests passing.
- MedGemma 2 E4B works on Kaggle T4 x2. It is a thinking model: thinking must be off (`reasoning_effort: none`, set in `teachback/llm.py`) or it returns nothing and the app falls back to rules.
- Photo to text to care plan, one button in the app. Tested on the 5 letters as synthetic images.
- Parser reads notes with inline headers (MTSamples, Asclepius).
- Real results in `eval/results.md`, `README.md`, `devpost/STORY.md`.
- Removed the furosemide example from the model prompt (Gemma 3 1B was copying it into every letter).

## Running when the laptop was closed
Private Kaggle notebook `teachback-models-and-benchmark`, T4 x2, 90 minute cap. It does not need the laptop. It runs:
1. The 5 letters on MedGemma 2 E4B, LFM3 1.7B, Qwen2.5 1.5B, OpenMed Qwen3 1.7B Clinical, Gemma 3 1B (all Q4), with the fixed prompt. Outputs `results_<model>.md` and `.json`.
2. The benchmark on MTSamples, Asclepius and PLABA with MedGemma, 30 items each. Outputs `benchmark.json` and `1_*.png` to `5_*.png`.

Results have not been read yet. A model that fails to load in Ollama prints "failed" in the log and the run continues.

## Next
1. Download and read the outputs of that run (`kaggle kernels output`).
2. The MedGemma numbers in the docs were measured before the prompt fix. Replace them with the `q4` numbers from this run.
3. Add the charts and dataset numbers to the README and `devpost/STORY.md`, whether or not they flatter TeachBack.
4. Pick the best model under 1.5 GB for the phone. Check the LFM license before shipping LFM3.
5. Build the Android APK: on-device LLM, ML Kit OCR (no Arabic support), built on GitHub Actions, published as a GitHub Release. Not started.
6. Try one real phone photo of a printed letter.
7. Demo video and Devpost. Submit by hand. Deadline 26 December 2026, 5 PM Eastern.

## Open
- `README.md` (architecture paragraph) and `devpost/STORY.md` (model-swappable backend) say it runs the 26B MoE on a free Kaggle GPU. That was never run here.
- CPU and phone speed have not been measured.
