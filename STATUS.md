# Status, 23 December 2026

Where the work stopped and how to pick it up.

## Done
- Public repo, 43 tests passing. Added: spoken-text cleanup and best-voice choice for the phone (not yet built or heard on a phone), a stricter lost-warning check in `verify.py`, negated-answer fix in `quiz.py`, wider as-needed detection in `tracker.py`.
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

## Phone app redesign, 19 December 2026
- The Android app is now a WebView screen (`android/app/src/main/assets/ui/`) with a Kotlin bridge (`Bridge.kt`, `Reminders.kt`). It has large text, big buttons, EN / FR-CA / ES-US, read-aloud (Android TTS), spoken quiz answers, today's doses with ticks, dose alarms with a "Taken" button, a Help button (911, 811, Poison Control), and a Helper download screen with pause, Wi-Fi and free-space checks.
- The model runs on CPU only and loads on demand. The rules plan shows at once, and each section is replaced as the model finishes it (`on_section`, `keep_going` in `plan.py`).
- Debug APK builds locally and runs on a Xiaomi Redmi Note 14 (24117RN76G, MediaTek Helio G99 MT6789, 6 GB RAM, Android 16), installed over Wi-Fi adb.
- Measured on that phone, 19 December 2026, Qwen2.5 1.5B q8 on CPU (4 threads): the small AI test answered in 18 s including model load. Heart failure letter: 220 s, 6 model calls, 13 model sentences accepted, 0 rejected, model coverage 100%. Battery temperature went from 29.6 to 33.1 C; free memory never dropped below 2.2 GB.
- An earlier build loaded the model on the GPU at app start. With the camera open, the phone froze and switched itself off. The model now runs on CPU only, loads on demand, is released after each plan, when the camera opens and when the app leaves the screen, and stops if the phone reports a severe thermal state.
- Without the Helper, the plan and quiz text stay in English (rules templates). The screens, voice, daily summary and reminders are translated.

## Next
1. Download and read the outputs of that run (`kaggle kernels output`).
2. The MedGemma numbers in the docs were measured before the prompt fix. Replace them with the `q4` numbers from this run.
3. Add the charts and dataset numbers to the README and `devpost/STORY.md`, whether or not they flatter TeachBack.
4. Pick the best model under 1.5 GB for the phone. Check the LFM license before shipping LFM3.
5. Build the Android APK: on-device LLM, ML Kit OCR (no Arabic support), built on GitHub Actions, published as a GitHub Release. Not started.
6. Try one real phone photo of a printed letter.
7. Demo video and Devpost. Submit by hand. Deadline 26 December 2026, 5 PM Eastern.

## Open
- Phone voice changes need an APK rebuild (JDK 17 or 21) and a listen on the phone.
- Demo video has no audio and does not name MedGemma; re-cut before upload.
