import pytest

from TallTale.brief import BriefError, load_brief, parse_brief
from TallTale.config import ROOT


def test_template_brief_is_valid():
    b = load_brief(ROOT / "templates" / "brief.yaml")
    assert b.number_of_endings == 3
    assert b.max_free_text_length == 60
    assert b.language == "en"


def test_incomplete_brief_gives_readable_error():
    with pytest.raises(BriefError) as e:
        parse_brief({"lesson": "Share."})
    msg = str(e.value)
    assert "Missing" in msg and "universe" in msg and "art style" in msg


@pytest.mark.parametrize("n", [1, 6])
def test_endings_bounds(n):
    data = load_brief(ROOT / "templates" / "brief.yaml").model_dump()
    data["number_of_endings"] = n
    with pytest.raises(BriefError):
        parse_brief(data)


def test_missing_file():
    with pytest.raises(BriefError):
        load_brief("does-not-exist.yaml")
