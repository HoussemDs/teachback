"""Evaluate TeachBack on the sample letters and write eval/results.md.

Usage:
  python eval/evaluate.py                                  # rules only
  python eval/evaluate.py --base-url http://localhost:11434/v1 --model medgemma2-e4b
  python eval/evaluate.py --mock                           # adversarial run with the error-injecting mock model
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from teachback import run  # noqa: E402
from teachback.llm import OpenAICompatBackend  # noqa: E402

COLS = [
    ("safety_points", "Safety points"),
    ("coverage_by_model_pct", "Model coverage %"),
    ("coverage_final_pct", "Final coverage %"),
    ("sentences_with_citation_pct", "Cited sentences %"),
    ("model_sentences_rejected", "Blocked sentences"),
    ("grade_letter", "Grade letter"),
    ("grade_plan", "Grade plan"),
    ("jargon_letter", "Jargon letter"),
    ("jargon_plan", "Jargon plan"),
    ("seconds", "Seconds"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url")
    ap.add_argument("--model", default="medgemma2-e4b")
    ap.add_argument("--language", default="English")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "eval" / "results.md"))
    args = ap.parse_args()

    backend = None
    label = "rules only (no model)"
    if args.mock:
        import mock_llm_server as mock

        srv = mock.serve(0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        backend = OpenAICompatBackend(base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1", model="mock-with-injected-errors")
        label = "mock model that injects wrong doses, dropped warnings, fake citations and invented drugs"
    elif args.base_url:
        backend = OpenAICompatBackend(base_url=args.base_url, model=args.model)
        label = backend.name

    rows, raw = [], {}
    for path in sorted((ROOT / "samples").glob("*.txt")):
        r = run(path.read_text(), backend=backend, language=args.language)
        raw[path.stem] = r.metrics
        rows.append([path.stem] + ["n/a" if r.metrics[k] is None else str(r.metrics[k]) for k, _ in COLS])
        print(path.stem, json.dumps(r.metrics))

    head = "| Letter | " + " | ".join(t for _, t in COLS) + " |"
    sep = "|" + "---|" * (len(COLS) + 1)
    lines = [f"# TeachBack evaluation", "", f"Engine: {label}", f"Run: {time.strftime('%Y-%m-%d %H:%M')}", "", head, sep]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    reasons = sorted({x for m in raw.values() for x in m["reject_reasons"]})
    if reasons:
        lines += ["", "Why sentences were blocked: " + "; ".join(reasons)]
    Path(args.out).write_text("\n".join(lines) + "\n")
    Path(args.out).with_suffix(".json").write_text(json.dumps({"engine": label, "letters": raw}, indent=2))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
