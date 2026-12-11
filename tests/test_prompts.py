import re
from pathlib import Path

from TallTale.prompts import get_registry

PKG = Path(__file__).resolve().parent.parent / "TallTale"


def test_registry_loads_and_versions():
    r = get_registry()
    assert "planner.system" in r.entries
    p = r.render("chips.meaning")
    assert p.version >= 1 and len(p.hash) == 16


def test_no_prompt_text_in_python_code():
    # crude guard: phrases from the prompt file must not appear in Python sources
    for f in PKG.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "You are the story planner" not in text, f
        assert "Children's picture book illustration" not in text, f
