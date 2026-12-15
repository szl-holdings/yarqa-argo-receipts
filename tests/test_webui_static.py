"""Front-end integrity: every asset index.html references exists, ids the scripts need are present,
and the guided-start copy stays inside the bounded-claims scope."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "webui" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")


def test_index_assets_exist():
    refs = set(re.findall(r'(?:src|href)="/static/([^"]+)"', INDEX))
    assert refs, "no static references found"
    missing = [r for r in refs if not (STATIC / r).is_file()]
    assert not missing, missing


def test_ids_used_by_scripts_exist():
    ids = set(re.findall(r'id="([^"]+)"', INDEX))
    for js in ["holo.js", "live.js", "compare.js", "guide.js"]:
        src = (STATIC / js).read_text(encoding="utf-8")
        used = set(re.findall(r'\$\("([A-Za-z0-9_-]+)"\)', src))
        dynamic = {"vpending", "tpending", "hashchip"}  # created at runtime by holo.js
        assert not (used - ids - dynamic), (js, sorted(used - ids - dynamic))


def test_guide_copy_stays_bounded():
    text = (STATIC / "guide.js").read_text(encoding="utf-8").lower()
    for banned in ["nvidia", "blackwell", "inception", "defense", "defence", "production-ready", "clinically validated", "validated model"]:
        assert banned not in text, banned
    for required in ["not production", "not a held-out benchmark", "no gpu claim"]:
        assert required in text, required
