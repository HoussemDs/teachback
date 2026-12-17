#!/usr/bin/env bash
# Run TeachBack with MedGemma 2 E4B through Ollama on this computer.
# Usage: bash scripts/run_local.sh
# Before the first run, read and accept the Health AI Developer Foundations terms
# on huggingface.co/google/medgemma-2-E4B-it.
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL_SRC="hf.co/unsloth/medgemma-2-E4B-it-GGUF:UD-Q4_K_XL"
MODEL_NAME="medgemma2-e4b"

command -v ollama >/dev/null || { echo "Install Ollama first (on Arch based systems: paru -S ollama)"; exit 1; }
pgrep -x ollama >/dev/null || (ollama serve >/tmp/ollama.log 2>&1 &) && sleep 3
ollama list | grep -q "^${MODEL_NAME}" || { ollama pull "$MODEL_SRC" && ollama cp "$MODEL_SRC" "$MODEL_NAME"; }

[ -d .venv ] || python -m venv .venv
.venv/bin/pip install -q -r requirements.txt

export TEACHBACK_BASE_URL=http://localhost:11434/v1
export TEACHBACK_MODEL="$MODEL_NAME"
.venv/bin/python eval/evaluate.py --base-url "$TEACHBACK_BASE_URL" --model "$MODEL_NAME"
.venv/bin/python app.py
