"""The phone screen is plain JavaScript; one typo blanks the whole app. Check every script parses."""
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).parent.parent / "android" / "app" / "src" / "main" / "assets" / "ui"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("name", ["i18n.js", "app.js"])
def test_script_parses(name):
    r = subprocess.run(["node", "--check", str(UI / name)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_every_language_has_every_word():
    code = (UI / "i18n.js").read_text() + ";console.log(JSON.stringify(Object.fromEntries(Object.entries(I18N).map(([k,v])=>[k,Object.keys(v).sort()]))))"
    import json
    keys = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    missing = {lang: sorted(set(keys["en"]) - set(k)) for lang, k in keys.items()}
    assert not any(missing.values()), missing


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("text,tag,want", [
    ("Take 5 mg by mouth BID. BP 120/80.", "en-US", "Take 5 milligrams by mouth twice a day. blood pressure 120 over 80."),
    ("Gain 2.5 lbs [1] (Source: line 4)", "en-US", "Gain 2 point 5 pounds"),
    ("Prenez 500 mg, tension 120/80", "fr-CA", "Prenez 500 milligrammes, tension 120 sur 80"),
    ("Tome 10 mg, EF 35%", "es-US", "Tome 10 miligramos, EF 35 por ciento"),
])
def test_speech_text(text, tag, want):
    import json
    code = (UI / "i18n.js").read_text() + f";console.log(JSON.stringify(speechText({json.dumps(text)}, {json.dumps(tag)})))"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == want
