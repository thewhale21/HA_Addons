"""Every name the add-on's code uses exists. (House View 0.19.1 used one that didn't in run(), so it couldn't start.)"""
import builtins
import dis
import importlib
import types
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src"


def missing(code, have):
    for i in dis.get_instructions(code):
        if i.opname in ("LOAD_GLOBAL", "LOAD_NAME") and i.argval not in have:
            yield f"{i.argval} in {code.co_name}"
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            yield from missing(c, have)


@pytest.mark.parametrize("name", sorted(".".join(p.relative_to(SRC).with_suffix("").parts) for p in SRC.rglob("*.py") if p.stem != "__init__"))
def test_every_name_exists(name):
    mod = importlib.import_module(f"src.{name}")
    code = compile((SRC / (name.replace(".", "/") + ".py")).read_text(encoding="utf-8"), name, "exec")
    have = set(vars(mod)) | set(dir(builtins)) | {"__file__", "__name__"}
    assert not [m for c in code.co_consts if isinstance(c, types.CodeType) for m in missing(c, have | {"__module__", "__qualname__", "__firstlineno__"}) if not m.endswith(f" in {c.co_name}") or c.co_flags & 0x2]
