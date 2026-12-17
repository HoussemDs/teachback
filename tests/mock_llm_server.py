"""A tiny OpenAI-compatible server that imitates a small model, mistakes included.

It answers /v1/chat/completions with plain-language JSON built from the
numbered lines it receives, then deliberately injects the errors a small
model makes: a wrong dose, a dropped "do not", a medicine moved to the wrong
line, and a citation to a line that does not exist. Tests use it to prove
that TeachBack's grounding checks catch each one.

Run:  python tests/mock_llm_server.py 8099
"""
from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__file__)))
from teachback.plain import glossary  # noqa: E402

INJECTED: list[str] = []


def fake_answer(user: str) -> str:
    lines = re.findall(r"^\[(\d+)\] (.+)$", user, flags=re.M)
    sentences = []
    for i, (no, text) in enumerate(lines):
        plain = glossary(text)
        sentences.append({"text": plain, "lines": [int(no)]})
    if "Section: Your medicines" in user and sentences:
        s = sentences[0]
        wrong = re.sub(r"\d+", lambda m: str(int(m.group(0)) * 2), s["text"], count=1)
        if wrong != s["text"]:
            sentences.append({"text": wrong, "lines": s["lines"]})
            INJECTED.append("wrong dose")
        for s2 in sentences:
            if re.search(r"\bdo not\b", s2["text"], re.I):
                sentences.append({"text": re.sub(r"\bdo not\b", "you can", s2["text"], flags=re.I), "lines": s2["lines"]})
                INJECTED.append("dropped do not")
                break
        sentences.append({"text": "Take your medicine with water.", "lines": [999]})
        INJECTED.append("fake line")
    if "Section: When to get help" in user and len(sentences) >= 1:
        sentences.append({"text": "Take warfarin 10 mg if you feel dizzy.", "lines": sentences[0]["lines"]})
        INJECTED.append("invented medicine and dose")
    return "```json\n" + json.dumps({"sentences": sentences}) + "\n```"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        if self.path.endswith("/models"):
            body = json.dumps({"data": [{"id": "mock-small-model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n) or b"{}")
        user = next((m["content"] for m in reversed(req.get("messages", [])) if m["role"] == "user"), "")
        if isinstance(user, list):
            content = "MOCK TRANSCRIPTION"
        elif "Patient's answer" in user:
            content = json.dumps({"understood": "911" in user.split("Patient's answer:")[-1], "missing": "You need to call 911."})
        else:
            content = fake_answer(user)
        body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def serve(port: int) -> HTTPServer:
    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8099).serve_forever()
