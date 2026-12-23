"""The dashboard a room opens, for its other sensors: a path in this Home Assistant (e.g. /lovelace/loft).

Kept free of I/O (find() is handed the link's query) so it can be tested on its own.
"""
from __future__ import annotations

import re

MAX_PATH = 200
# A path here only: not another site ("//..." or "https:..."), nor a script
_PATH = re.compile(r"/(?!/)[A-Za-z0-9_\-./?=&%~+:,]*")


def valid_pages(value) -> dict:
    """{room id: path}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 200:
        raise ValueError("pages must be an object: {room: path}")
    for room, path in value.items():
        if not re.fullmatch(r"[a-z0-9_]{1,40}", str(room)):
            raise ValueError(f"Unknown room: {room}")
        if not isinstance(path, str) or len(path) > MAX_PATH or not _PATH.fullmatch(path):
            raise ValueError("A dashboard is a path in Home Assistant, e.g. /lovelace/loft")
    return dict(value)


async def find(query) -> list[dict]:
    """Every dashboard and the views in it: [{"path", "name", "board"}]. One that can't be read (made
    by Home Assistant itself, or in a file with a mistake) is listed without its views."""
    boards = [{"url_path": None, "title": "Overview"}]
    boards += [b for b in await query({"type": "lovelace/dashboards/list"}) or [] if b.get("url_path")]
    out = []
    for b in boards:
        base, title = b["url_path"] or "lovelace", b.get("title") or b["url_path"]
        out.append({"path": f"/{base}", "name": title, "board": title})
        try:
            views = (await query({"type": "lovelace/config", "url_path": b["url_path"]}) or {}).get("views") or []
        except Exception:
            continue
        for i, v in enumerate(views):
            if isinstance(v, dict):
                path = str(v.get("path") or i)
                out.append({"path": f"/{base}/{path}", "name": str(v.get("title") or path), "board": title})
    return [p for p in out if _PATH.fullmatch(p["path"])]
