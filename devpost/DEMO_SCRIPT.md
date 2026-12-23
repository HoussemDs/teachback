# Demo video script (2 minutes 50 seconds)

Limit on Devpost: 3 minutes, YouTube or Vimeo, embedding allowed. Record the screen with the app running on MedGemma 2 E4B. Use the heart failure sample.

## 0:00 to 0:20. The problem
Screen: the raw heart failure letter.
Say: "This is a synthetic discharge letter written for this project. Dyspnea, orthopnea, NSAIDs, BMP. In a 2026 study, even AI-simplified letters left more than half of the key points not fully understood. And a model can quietly change a dose. TeachBack fixes both."

## 0:20 to 1:05. The cited care plan
Screen: pick "Heart Failure", engine "Local model server", press "Make my care plan".
Say: "TeachBack runs MedGemma 2 E4B locally. No internet, the letter never leaves this computer."
Show: the red emergency box at the top. Scroll the plan.
Hover a "line 18" chip on the lisinopril sentence, then click it: the letter on the right jumps to line 18.
Say: "Every sentence points to the exact line it came from. Nothing is shown without a source."

## 1:05 to 1:35. The safety checks
Screen: Safety metrics tab.
Say: "Before a sentence is shown, TeachBack checks it. Any number, medicine or 'do not' that does not match the cited line is blocked and replaced. If the model skips a safety point, it is added back."
Optional cut: terminal running `python eval/evaluate.py --mock`. "Here a fake model doubles doses and invents warfarin. Eighteen bad sentences, eighteen blocked."

## 1:35 to 2:20. Teach-back
Screen: Teach-back quiz tab.
Answer the chest pain question correctly. Answer the lisinopril dose question wrong (pick 10 mg). Press "Check my answers".
Say: "The wrong answer gets re-explained with the original line."
Type in the own-words box: "I would wait and see." Press check. Show the re-teach.
Screen: For the nurse tab. "The nurse sees exactly which points this patient still needs to go over, and gets the medication list as FHIR."

## 2:20 to 2:50. Why it matters and what is next
Screen: README architecture diagram or the metrics tab.
Say: "TeachBack uses the teach-back method nurses already trust, a small open medical model that runs offline, and strict grounding so nothing is invented. It already runs offline on a phone. Next: a reader study with real patients, and a follow-up call two days after discharge using the same checklist."
End on the app title.

## Recording tips
- Photo input is one button: open "Read the letter from a photo", add the photo, press "Read photo and explain it".
- The line "No internet, the letter never leaves this computer" is only true if the model runs on this computer. Change it if you record against Kaggle.
- 1080p, browser zoom 110%, hide bookmarks.
- Run the letter once before recording so the model is warm.
- If the model is slow on your laptop, record on the Kaggle notebook's public link, or cut the waiting time.
