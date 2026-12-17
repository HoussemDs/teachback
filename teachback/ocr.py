"""Photo of a letter to text.

Order of preference:
1. The connected vision model (MedGemma 2 reads images natively).
2. RapidOCR on CPU, if installed (pip install rapidocr onnxruntime).
"""
from __future__ import annotations


def image_to_text(path: str, backend=None) -> tuple[str, str]:
    if backend is not None:
        try:
            text = backend.transcribe_image(path)
            if text.strip():
                return text, f"Read by {backend.model}"
        except Exception as e:  # noqa: BLE001
            err = str(e)
        else:
            err = "empty answer"
    else:
        err = "no model connected"
    try:
        from rapidocr import RapidOCR  # type: ignore

        engine = RapidOCR()
        out = engine(path)
        lines = list(getattr(out, "txts", None) or [])
        if lines:
            return "\n".join(lines), "Read by RapidOCR on CPU"
    except Exception as e:  # noqa: BLE001
        err += f"; RapidOCR not available ({e.__class__.__name__})"
    return "", f"Could not read the photo: {err}. Paste the letter text instead."
