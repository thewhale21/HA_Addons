"""The README's prompt for making a house: its example loads, and it only names what can be drawn."""
import json
import re
from pathlib import Path

from src.house import check, floors

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
CARD = (ROOT / "src/static/house-view-card.js").read_text(encoding="utf-8")
PROMPT = README.split("```text\n", 1)[1].split("\n```", 1)[0]


def _example():
    return json.JSONDecoder().raw_decode(PROMPT[PROMPT.index('{"format": 1'):])[0]


def _pieces():
    body = CARD.split("const PIECES = {", 1)[1].split("const furniture", 1)[0]
    return set(re.findall(r"^    ([a-z]+)\(M(?:, o)?\) \{", body, re.M))


def test_the_example_is_a_house():
    assert [len(f["rooms"]) for f in floors(check(_example()))] == [3, 5]


def test_everything_named_can_be_drawn():
    pieces = _pieces()
    line = re.search(r"^- Types: (.+)\.$", PROMPT, re.M).group(1)
    named = re.findall(r"[a-z]+", re.sub(r"\([^)]*\)", "", line))
    site = re.search(r"^- Items for the site: ([^.]+)\.", PROMPT, re.M).group(1)
    named += re.findall(r"[a-z]+", site) + ["units", "wallunits", "tall", "pipe", "lantern", "charger", "stairs", "stairwell"]
    assert len(named) > 40 and not set(named) - pieces
    house = _example()
    assert not {i["t"] for f in house["floors"] for i in f["items"]} - pieces


def test_the_floors_it_offers_exist():
    kinds = set(re.findall(r"(\w+): \[", CARD.split("const FLOORS = {", 1)[1].split("};", 1)[0]))
    offered = re.search(r"floor \(([a-z, ]+)\)", PROMPT).group(1).split(", ")
    assert len(offered) == 10 and not set(offered) - kinds


def test_its_openings_are_on_walls():
    for f in _example()["floors"]:
        edges = [(p, q) for r in f["rooms"] for p, q in zip(r["poly"], r["poly"][1:] + r["poly"][:1])]
        for o in f["openings"]:
            (x, y), h = o["at"], o["w"] / 2
            assert any((p[0] == q[0] == x and min(p[1], q[1]) <= y - h and y + h <= max(p[1], q[1]))
                       or (p[1] == q[1] == y and min(p[0], q[0]) <= x - h and x + h <= max(p[0], q[0])) for p, q in edges), o
