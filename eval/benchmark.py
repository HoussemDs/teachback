"""Benchmark TeachBack on MTSamples, Asclepius and PLABA, and draw charts.

MTSamples and Asclepius are clinical notes: each sampled note goes through
TeachBack and, as a baseline, through the same model with one plain
"rewrite this for the patient" prompt and no checks. PLABA has human-written
plain-language versions, so it compares the raw model's rewrite with a person's.

Only aggregate numbers are written out. No note text is saved.

  python eval/benchmark.py --data DIR --base-url http://127.0.0.1:11434/v1 --model medgemma2 --out out
  python eval/benchmark.py --data DIR --mock --n 3 --out out
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import statistics as st
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from teachback import run  # noqa: E402
from teachback.extract import extract_points  # noqa: E402
from teachback.letter import parse_letter  # noqa: E402
from teachback.llm import OpenAICompatBackend  # noqa: E402
from teachback.readability import fk_grade  # noqa: E402

csv.field_size_limit(10**9)
PROMPT = "Rewrite the following medical text for a patient, in short plain sentences at a 6th grade reading level. Output only the rewrite.\n\n"


def find(data: list[Path], name: str) -> Path:
    hits = [h for d in data for h in sorted(d.rglob(name))]
    if not hits:
        sys.exit(f"{name} not found under {data}")
    return hits[0]


def load_mtsamples(data: list[Path]) -> list[str]:
    with open(find(data, "mtsamples.csv")) as f:
        return [r["transcription"] for r in csv.DictReader(f) if r["medical_specialty"].strip() == "Discharge Summary"]


def load_asclepius(data: list[Path], first: int = 3000) -> list[str]:
    notes: dict[int, list[str]] = {}
    with open(find(data, "note-sections.csv")) as f:
        for r in csv.DictReader(f):
            i = int(r["row_idx"])
            if i < first:
                notes.setdefault(i, []).append(r["element"])
    return ["\n".join(v) for v in notes.values()]


def load_plaba(data: list[Path]) -> list[tuple[str, str]]:
    pairs = {}
    with open(find(data, "test.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            pairs.setdefault(r["input_text"], r["target_text"])
    return list(pairs.items())


def numbers(text: str) -> set[str]:
    text = re.sub(r"^\s*\d{1,2}[.)]\s", "", text, flags=re.M)  # list numbering is not a fact
    return {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)*", text)}


def one_note(text: str, args) -> dict:
    t0 = time.time()
    r = run(text, backend=OpenAICompatBackend(base_url=args.base_url, model=args.model))
    t1 = time.time()
    raw = OpenAICompatBackend(base_url=args.base_url, model=args.model).chat([{"role": "user", "content": PROMPT + text}], max_tokens=700)
    plan = r.plan.text()
    src = numbers(text)
    return {
        "seconds_teachback": t1 - t0,
        "seconds_raw": time.time() - t1,
        "grade_source": fk_grade(text),
        "grade_teachback": fk_grade(plan),
        "grade_raw": fk_grade(raw),
        "new_numbers_teachback": sorted(numbers(plan) - src).__len__(),
        "new_numbers_raw": len(numbers(raw) - src),
        "accepted": r.metrics["model_sentences_accepted"],
        "blocked": r.metrics["model_sentences_rejected"],
        "coverage": r.metrics["coverage_final_pct"],
    }


def one_abstract(pair: tuple[str, str], args) -> dict:
    src, human = pair
    t0 = time.time()
    raw = OpenAICompatBackend(base_url=args.base_url, model=args.model).chat([{"role": "user", "content": PROMPT + src}], max_tokens=700)
    return {"seconds_raw": time.time() - t0, "grade_source": fk_grade(src), "grade_human": fk_grade(human), "grade_raw": fk_grade(raw)}


def pool(fn, items, args) -> tuple[list[dict], int]:
    ok, failed = [], 0
    with ThreadPoolExecutor(args.workers) as ex:
        futures = [ex.submit(fn, x, args) for x in items]
        for i, fut in enumerate(futures, 1):
            try:
                ok.append(fut.result())
            except Exception as e:  # noqa: BLE001
                failed += 1
                print(f"  item {i} failed: {type(e).__name__}", flush=True)
            print(f"  {i}/{len(items)}", flush=True)
    return ok, failed


def med(rows, key):
    return round(st.median(r[key] for r in rows), 1) if rows else None


def charts(res: dict, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    notes = [k for k in ("MTSamples", "Asclepius") if res[k]["n"]]

    def bars(fname, title, ylabel, groups, series):
        fig, ax = plt.subplots(figsize=(8, 4.5))
        w = 0.8 / len(series)
        for j, (label, vals) in enumerate(series.items()):
            b = ax.bar([i + j * w for i in range(len(groups))], vals, w, label=label)
            ax.bar_label(b, fmt="%g", fontsize=8)
        ax.set_xticks([i + w * (len(series) - 1) / 2 for i in range(len(groups))], groups)
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        ax.margins(y=0.2)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / fname, dpi=140)
        plt.close(fig)

    bars("1_parsed.png", "Notes where TeachBack finds at least one safety point (no model)", "% of notes", notes,
         {"parsed": [res[k]["parsed_pct"] for k in notes]})
    if notes:
        bars("2_reading_grade.png", "Reading grade, median (lower is easier)", "Flesch-Kincaid grade", notes,
             {"original": [res[k]["grade_source"] for k in notes], "MedGemma alone": [res[k]["grade_raw"] for k in notes], "TeachBack": [res[k]["grade_teachback"] for k in notes]})
        bars("3_new_numbers.png", "Outputs containing a number that is not in the source note", "% of outputs", notes,
             {"MedGemma alone": [res[k]["pct_new_numbers_raw"] for k in notes], "TeachBack": [res[k]["pct_new_numbers_teachback"] for k in notes]})
        bars("4_seconds.png", "Seconds per note, median", "seconds", notes,
             {"MedGemma alone": [res[k]["seconds_raw"] for k in notes], "TeachBack": [res[k]["seconds_teachback"] for k in notes]})
    p = res["PLABA"]
    if p["n"]:
        bars("5_plaba.png", "PLABA: MedGemma compared with human plain-language versions", "Flesch-Kincaid grade, median", ["PLABA abstracts"],
             {"original": [p["grade_source"]], "human rewrite": [p["grade_human"]], "MedGemma alone": [p["grade_raw"]]})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path, nargs="+")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    ap.add_argument("--model", default="medgemma2")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    if args.mock:
        import mock_llm_server as mock

        srv = mock.serve(0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        args.base_url, args.model, args.workers = f"http://127.0.0.1:{srv.server_address[1]}/v1", "mock", 1

    res: dict = {"model": args.model, "workers": args.workers, "seed": 0}
    for name, docs in (("MTSamples", load_mtsamples(args.data)), ("Asclepius", load_asclepius(args.data))):
        usable = [d for d in docs if any(p.kind != "diagnosis" for p in extract_points(parse_letter(d)))]
        eligible = [d for d in usable if len(d) < 6000]
        sample = random.Random(0).sample(eligible, min(args.n, len(eligible)))
        print(f"{name}: {len(usable)}/{len(docs)} notes have safety points, running {len(sample)}", flush=True)
        rows, failed = pool(one_note, sample, args)
        s = {"notes_scanned": len(docs), "parsed_pct": round(100 * len(usable) / len(docs), 1), "n": len(rows), "failed": failed}
        for k in ("grade_source", "grade_raw", "grade_teachback", "seconds_raw", "seconds_teachback", "coverage"):
            s[k] = med(rows, k)
        for who in ("raw", "teachback"):
            s[f"pct_new_numbers_{who}"] = round(100 * sum(r[f"new_numbers_{who}"] > 0 for r in rows) / len(rows), 1) if rows else None
        s["model_sentences_accepted"] = sum(r["accepted"] for r in rows)
        s["model_sentences_blocked"] = sum(r["blocked"] for r in rows)
        res[name] = s
        (args.out / "benchmark.json").write_text(json.dumps(res, indent=2))

    pairs = load_plaba(args.data)
    sample = random.Random(0).sample(pairs, min(args.n, len(pairs)))
    print(f"PLABA: running {len(sample)}", flush=True)
    rows, failed = pool(one_abstract, sample, args)
    res["PLABA"] = {"n": len(rows), "failed": failed, **{k: med(rows, k) for k in ("grade_source", "grade_human", "grade_raw", "seconds_raw")}}
    (args.out / "benchmark.json").write_text(json.dumps(res, indent=2))
    charts(res, args.out)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
