"""The editor's sums (src/static/editor.js), and that what it makes is a house the add-on takes."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.appliances import machines
from src.house import SAMPLE, check
from src.links import parts

HERE = Path(__file__).parent
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")


def _node(*args: str) -> str:
    run = subprocess.run(["node", str(HERE / "plan.test.js"), *args], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout


@needs_node
def test_the_sums():
    assert ", 0 failed" in _node()


@needs_node
def test_what_it_makes_is_a_house():
    for house in json.loads(_node("houses")):
        check(house)


@needs_node
def test_it_knows_the_parts_as_the_add_on_does():
    house = json.loads(SAMPLE.read_text(encoding="utf-8"))
    assert set(json.loads(_node("keys"))) == {p["key"] for p in parts(house) if not p["key"].endswith("/blind")} | {re.sub(r"/[a-z]+-\d+$", "", m["key"]) for m in machines(house)}
