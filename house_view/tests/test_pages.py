"""The dashboards rooms open."""
import asyncio

import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.pages import find, valid_pages


def test_only_pages_of_this_home_assistant(tmp_path):
    good = {"loft": "/lovelace/loft", "hall": "/dash-board/0?kiosk", "den": "/config/areas/area/den"}
    assert valid_pages(good) == good
    for bad in ("", "lovelace/loft", "//evil.example/x", "https://evil.example", "javascript:alert(1)", "/a b", "/<x>", "/" + "a" * 200, None, 3):
        with pytest.raises(ValueError):
            valid_pages({"loft": bad})
    with pytest.raises(ValueError):
        valid_pages({"The loft": "/lovelace"})
    s = AppSettings(str(tmp_path))
    assert s.data["pages"] == {} and s.data["tap"] == "panel"
    s.update({"pages": good, "tap": "page"})
    with pytest.raises(ValueError):
        s.update({"tap": "twice"})
    out = payload({}, AppSettings(str(tmp_path)).data)
    assert out["pages"] == good and out["tap"] == "page"


def test_your_dashboards_and_their_views():
    async def query(q):
        if q["type"] == "lovelace/dashboards/list":
            return [{"url_path": "dash-house", "title": "House"}, {"url_path": "map", "title": "Map"}]
        if q["url_path"] == "map":
            raise RuntimeError("No config found.")
        return {"views": [{"title": "Loft", "path": "loft"}, {"title": "Hall"}, "odd"]} if q["url_path"] else {"strategy": {"type": "original"}}
    assert asyncio.run(find(query)) == [
        {"path": "/lovelace", "name": "Overview", "board": "Overview"},
        {"path": "/dash-house", "name": "House", "board": "House"},
        {"path": "/dash-house/loft", "name": "Loft", "board": "House"},
        {"path": "/dash-house/1", "name": "Hall", "board": "House"},
        {"path": "/map", "name": "Map", "board": "Map"},
    ]
