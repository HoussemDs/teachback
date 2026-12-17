"""Model backends.

TeachBack talks to any OpenAI-compatible chat server, so the same code runs
MedGemma 2 E4B on a laptop (Ollama or llama.cpp's llama-server), MedGemma 2
26B on a Kaggle or Colab GPU (Ollama or vLLM), or any other small open model.
No backend at all is also valid: the pipeline then uses its rule-based path.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
from dataclasses import dataclass

import requests


@dataclass
class OpenAICompatBackend:
    base_url: str = os.environ.get("TEACHBACK_BASE_URL", "http://localhost:11434/v1")
    model: str = os.environ.get("TEACHBACK_MODEL", "medgemma2-e4b")
    api_key: str = os.environ.get("TEACHBACK_API_KEY", "none")
    timeout: float = float(os.environ.get("TEACHBACK_TIMEOUT", "600"))
    temperature: float = 0.2
    calls: int = 0
    seconds: float = 0.0

    @property
    def name(self) -> str:
        return f"{self.model} @ {self.base_url}"

    def chat(self, messages: list[dict], json_mode: bool = False, max_tokens: int = 1200) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens,
        }
        # MedGemma 2 is a thinking model. Left on, it spends all of max_tokens reasoning
        # and never writes the answer. Set TEACHBACK_REASONING="" to leave it unset.
        effort = os.environ.get("TEACHBACK_REASONING", "none")
        if effort:
            payload["reasoning_effort"] = effort
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        t0 = time.time()
        r = requests.post(
            self.base_url.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
            timeout=self.timeout,
        )
        if r.status_code >= 400 and json_mode:
            # Some servers reject response_format; retry once without it.
            payload.pop("response_format", None)
            payload.pop("reasoning_effort", None)
            r = requests.post(self.base_url.rstrip("/") + "/chat/completions", json=payload, timeout=self.timeout,
                              headers={"Authorization": f"Bearer {self.api_key}"})
        r.raise_for_status()
        self.calls += 1
        self.seconds += time.time() - t0
        msg = r.json()["choices"][0]["message"]
        return strip_thinking(msg.get("content") or "")

    def json(self, system: str, user: str, max_tokens: int = 1200) -> dict | None:
        text = self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}], json_mode=True, max_tokens=max_tokens)
        return extract_json(text)

    def transcribe_image(self, image_path: str) -> str:
        b64 = base64.b64encode(_photo_as_jpeg(image_path)).decode()
        ext = "jpeg"
        content = [
            {"type": "text", "text": "Transcribe this hospital discharge letter exactly, line by line, keeping headings, numbers and medicine names. Output only the text."},
            {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{b64}"}},
        ]
        return self.chat([{"role": "user", "content": content}], max_tokens=2000)

    def ping(self) -> tuple[bool, str]:
        try:
            r = requests.get(self.base_url.rstrip("/") + "/models", timeout=5,
                             headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            ids = [m.get("id") for m in r.json().get("data", [])]
            return True, "Connected. Models served: " + ", ".join(ids[:8])
        except Exception as e:  # noqa: BLE001
            return False, f"Could not reach {self.base_url}: {e}"


def _photo_as_jpeg(path: str, max_side: int = 1800) -> bytes:
    """Turn a phone photo upright and shrink it before sending it to the model."""
    import io

    from PIL import Image, ImageOps

    with Image.open(path) as original:
        img = ImageOps.exif_transpose(original).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def strip_thinking(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"<\|channel\|>.*?<\|message\|>", "", text, flags=re.S)
    return text.strip()


def extract_json(text: str) -> dict | None:
    if not text:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None
