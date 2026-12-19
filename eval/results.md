# TeachBack evaluation

Engine: q4 @ http://127.0.0.1:11434/v1
Run: 2026-12-17 14:07

| Letter | Safety points | Model coverage % | Final coverage % | Cited sentences % | Blocked sentences | Grade letter | Grade plan | Jargon letter | Jargon plan | Seconds |
|---|---|---|---|---|---|---|---|---|---|---|
| 01_heart_failure | 14 | 64.3 | 100.0 | 100.0 | 7 | 5.8 | 2.9 | 14 | 0 | 295.5 |
| 02_knee_replacement | 17 | 100.0 | 100.0 | 100.0 | 2 | 5.5 | 4.9 | 8 | 0 | 16.2 |
| 03_diabetes_insulin | 11 | 100.0 | 100.0 | 100.0 | 0 | 7.0 | 4.3 | 5 | 0 | 16.0 |
| 04_asthma | 8 | 100.0 | 100.0 | 100.0 | 0 | 8.7 | 6.1 | 2 | 0 | 13.0 |
| 05_pneumonia_warfarin | 12 | 100.0 | 100.0 | 100.0 | 0 | 6.9 | 5.0 | 8 | 3 | 14.6 |

Why sentences were blocked: lost a warning word (do not / stop / avoid); number not in source: 17; number not in source: 18; number not in source: 19; number not in source: 20; number not in source: 21
Run on Kaggle, T4 x2, MedGemma 2 E4B UD-Q4_K_XL through Ollama, thinking disabled, after the prompt fix (commit 736c941).
