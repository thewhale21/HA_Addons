"""The state pushed to open web pages (/api/events), worked out once for all of them.

Each open page used to have its own loop: every second it copied the whole shared
state and compared it with what it last sent, so two tabs and a phone meant three
copies a second, and three live power refreshes every 10 s. Now one loop (running
only while a page is open) does that, turns a change into JSON once, and every
open page sends that same text.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Callable, Optional


class EventHub:
    """snapshot(): the state to send (refreshing live power first); significant(data):
    the part whose change is sent at once (the rest at least every live_s)."""

    def __init__(self, snapshot: Callable[[], dict], significant: Callable[[dict], dict],
                 check_s: float = 1.0, live_s: float = 10.0):
        self._snapshot, self._significant = snapshot, significant
        self.check_s, self.live_s = check_s, live_s
        self.version = 0  # one more for each new payload
        self.payload: Optional[bytes] = None  # the newest "data: ...\n\n"
        self.clients = 0
        self.snapshots = 0  # how many it's worked out (for the tests)
        self._changed = asyncio.Event()  # set (and replaced) when there's a new payload
        self._stop = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._last_sig = None
        self._last_sent = 0.0

    def _publish(self, data: dict) -> None:
        text = json.dumps(data, default=str, separators=(",", ":"))
        self.payload = f"data: {text}\n\n".encode()
        self._last_sig = self._significant(data)
        self._last_sent = time.monotonic()
        self.version += 1
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    def _tick(self) -> None:
        data = self._snapshot()
        self.snapshots += 1
        if self._significant(data) != self._last_sig or time.monotonic() - self._last_sent >= self.live_s:
            self._publish(data)

    async def _run(self) -> None:
        while self.clients > 0 and not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), self.check_s)
            except asyncio.TimeoutError:
                pass
            if self.clients > 0 and not self._stop.is_set():
                self._tick()

    def join(self) -> bytes:
        """A page opened: its first event, fresh (shared with any page opening in the same
        moment), and the loop running."""
        self.clients += 1
        if self.payload is None or time.monotonic() - self._last_sent >= self.check_s:
            data = self._snapshot()
            self.snapshots += 1
            self._publish(data)
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())
        return self.payload

    def leave(self) -> None:
        self.clients = max(0, self.clients - 1)

    async def next(self, seen: int) -> Optional[bytes]:
        """The payload after version `seen` (waiting for it); None once stopping."""
        while self.version <= seen:
            if self._stop.is_set():
                return None
            waits = {asyncio.ensure_future(self._changed.wait()), asyncio.ensure_future(self._stop.wait())}
            try:
                await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for w in waits:
                    w.cancel()
        return None if self._stop.is_set() else self.payload

    def stop(self) -> None:
        """Shutting down: open streams end."""
        self._stop.set()
        self._changed.set()
