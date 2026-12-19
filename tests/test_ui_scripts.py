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
