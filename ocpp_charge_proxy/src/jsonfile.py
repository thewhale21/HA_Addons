"""Reading and writing the add-on's JSON files in /data, safely.

Writes are atomic: the data goes to a temp file, flushed to disk, then renamed
over the file in one step, so a power cut mid-write leaves the old file or the
new one, never half of one. With `backup`, the previous good version is kept
as "<file>.bak" (a corrupt file never overwrites a good backup), and reading
falls back to it if the file is missing or unreadable.

In the add-on (start_background()), saving queues the data and a background
thread writes it, so a slow disk (an SD card) never stalls the event loop;
reading a file waits for its queued write first, and shutdown writes the rest.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import threading
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


def load(path: Optional[str], what: str, use: Callable[[dict], Any], backup: bool = True) -> bool:
    """Read `path` (else its backup) and hand the contents (a dict) to `use`. If the
    file is unreadable, isn't a dict or `use` raises, the backup is tried. Returns
    whether one was used. `what` names it in the log, e.g. "Automation settings"."""
    if not path:
        return False
    flush(path)  # (a write of it still queued: read what was last saved)
    for candidate in (path, path + ".bak") if backup else (path,):
        try:
            with open(candidate, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            use(data)
        except FileNotFoundError:
            continue
        except Exception as err:
            logger.warning("%s %s are unreadable (%s)", what, candidate, err)
            continue
        if candidate != path:
            logger.warning("%s: using the backup %s (the main file is missing or unreadable)", what, candidate)
        return True
    return False


def _valid(path: str) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            return isinstance(json.load(f), dict)
    except (OSError, ValueError, UnicodeDecodeError):
        return False


def _fsync_dir(folder: str) -> None:
    """Make the renames durable too (best effort; not supported everywhere)."""
    try:
        fd = os.open(folder or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def save(path: Optional[str], data: dict, what: str, backup: bool = True, quiet: bool = False,
         sync: bool = False, **dump) -> bool:
    """Write `data` to `path` atomically (see the module docstring). Returns whether it
    was written (in the background: whether it could be turned into JSON); a failure is
    logged (at debug level with `quiet`), never raised. `dump`: json.dump's options,
    e.g. indent=1 or default=str. Once start_background() has run (the add-on), the
    writing (and waiting for the disk) happens in a background thread, so it never holds
    up the event loop; the newest data for a file wins. `sync`: write it now regardless."""
    if not path:
        return False
    try:
        text = json.dumps(data, **dump)  # now, so later changes to `data` aren't what's written
    except Exception:
        (logger.debug if quiet else logger.warning)("Could not save %s (%s)", what, path, exc_info=True)
        return False
    writer = _writer
    if writer is not None and not sync and writer.put(path, text, what, backup, quiet):
        return True
    if writer is not None:
        writer.wait_for(path)  # (an older version still queued mustn't land after this one)
    return _write(path, text, what, backup, quiet)


def _write(path: str, text: str, what: str, backup: bool, quiet: bool) -> bool:
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if backup and _valid(path):
            os.replace(path, path + ".bak")
        os.replace(tmp, path)
        _fsync_dir(os.path.dirname(path))
        return True
    except Exception:
        (logger.debug if quiet else logger.warning)("Could not save %s (%s)", what, path, exc_info=True)
        return False


class _Writer:
    """One background thread writing the queued files, newest data per file."""

    def __init__(self):
        self._cond = threading.Condition()
        self._pending: dict = {}  # path -> (text, what, backup, quiet), in the order queued
        self._busy: Optional[str] = None  # the path being written
        self._stopping = False
        self._thread = threading.Thread(target=self._run, name="jsonfile-writer", daemon=True)
        self._thread.start()

    def put(self, path: str, text: str, what: str, backup: bool, quiet: bool) -> bool:
        with self._cond:
            if self._stopping:
                return False
            self._pending.pop(path, None)  # (to the back of the queue, with the newest data)
            self._pending[path] = (text, what, backup, quiet)
            self._cond.notify_all()
            return True

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._pending and not self._stopping:
                    self._cond.wait()
                if not self._pending:
                    return  # stopping, all written
                path = next(iter(self._pending))
                job = self._pending.pop(path)
                self._busy = path
            try:
                _write(path, *job)
            finally:
                with self._cond:
                    self._busy = None
                    self._cond.notify_all()

    def wait_for(self, path: Optional[str] = None, timeout: float = 10.0) -> bool:
        """Until `path` (None: every file) is written. Returns whether it was in time."""
        if threading.current_thread() is self._thread:
            return True
        with self._cond:
            return self._cond.wait_for(
                lambda: (not self._pending and self._busy is None) if path is None
                else (path not in self._pending and self._busy != path), timeout)

    def stop(self, timeout: float = 10.0) -> None:
        with self._cond:
            self._stopping = True
            self._cond.notify_all()
        self._thread.join(timeout)


_writer: Optional[_Writer] = None


def start_background() -> None:
    """From now on save() writes in a background thread (the add-on calls this at start)."""
    global _writer
    if _writer is None:
        _writer = _Writer()
        atexit.register(stop_background)


def flush(path: Optional[str] = None, timeout: float = 10.0) -> bool:
    """Wait until the queued writes (or just `path`'s) are on disk."""
    writer = _writer
    return True if writer is None else writer.wait_for(path, timeout)


def stop_background(timeout: float = 10.0) -> None:
    """Write whatever's queued, then go back to writing straight away (at shutdown)."""
    global _writer
    writer, _writer = _writer, None
    if writer is not None:
        writer.stop(timeout)
