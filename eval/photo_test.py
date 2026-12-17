"""End to end photo test: letter image -> MedGemma reads it -> TeachBack explains it.

The five synthetic letters are drawn as slightly rotated JPEG "photos", read back by
the vision model, and compared with the original text.

  python eval/photo_test.py --base-url http://127.0.0.1:11434/v1 --model medgemma2 --out out
"""
from __future__ import annotations

import argparse
import json
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from benchmark import numbers  # noqa: E402
from teachback import run  # noqa: E402
from teachback.extract import drug_names, extract_points  # noqa: E402
from teachback.letter import parse_letter  # noqa: E402
from teachback.llm import OpenAICompatBackend  # noqa: E402
from teachback.ocr import clean_transcript  # noqa: E402


def draw(text: str, path: Path) -> None:
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans"), 22)
    lines = [w for l in text.splitlines() for w in (textwrap.wrap(l, 92) or [""])]
    img = Image.new("RGB", (1300, 80 + 30 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((50, 40 + 30 * i), l, fill=(30, 30, 30), font=font)
    img.rotate(1.5, expand=True, fillcolor=(210, 210, 210)).save(path, quality=80)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    ap.add_argument("--model", default="medgemma2")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    photos = args.out / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    out = ["# Photo test: image -> MedGemma -> care plan", ""]
    rows = {}
    for src in sorted((ROOT / "samples").glob("*.txt")):
        text = src.read_text()
        img = photos / f"{src.stem}.jpg"
        draw(text, img)
        backend = OpenAICompatBackend(base_url=args.base_url, model=args.model)
        t0 = time.time()
        read = clean_transcript(backend.transcribe_image(str(img)))
        t1 = time.time()
        r = run(read, backend=backend)
        want, got = numbers(text), numbers(read)
        drugs = drug_names(extract_points(parse_letter(text)))
        rows[src.stem] = {
            "numbers_correct_pct": round(100 * len(want & got) / (len(want) or 1), 1),
            "numbers_not_in_letter": sorted(got - want),
            "medicines_read": f"{sum(x in read.lower() for x in drugs)}/{len(drugs)}",
            "safety_points": f"{r.metrics['safety_points']} (from text: {run(text).metrics['safety_points']})",
            "seconds_read": round(t1 - t0, 1),
            "seconds_explain": round(time.time() - t1, 1),
        }
        print(src.stem, json.dumps(rows[src.stem]), flush=True)
        out += [f"## {src.stem}", "", "```json", json.dumps(rows[src.stem], indent=2), "```", "",
                "### What MedGemma read", "", "```", read, "```", "", "### What the patient gets", "", "```", r.plan.text(), "```", ""]
    (args.out / "photo_test.json").write_text(json.dumps(rows, indent=2))
    (args.out / "photo_test.md").write_text("\n".join(out))


if __name__ == "__main__":
    main()
