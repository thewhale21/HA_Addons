"""2.143.0: /data's files are written in a background thread (src/jsonfile.py), so a slow
disk never holds up the event loop."""
import json
import threading
import time

import pytest

from src import jsonfile
from src.persistence import Persistence


@pytest.fixture
def background():
    jsonfile.start_background()
    try:
        yield
    finally:
        jsonfile.stop_background()


def _slow_writes(monkeypatch, delay=0.05):
    threads, real = [], jsonfile._write

    def slow(path, *a):
        threads.append(threading.current_thread().name)
        time.sleep(delay)
        return real(path, *a)
    monkeypatch.setattr(jsonfile, "_write", slow)
    return threads


def test_saving_doesnt_wait_for_the_disk(tmp_path, background, monkeypatch):
    threads = _slow_writes(monkeypatch)
    path = str(tmp_path / "a.json")
    start = time.monotonic()
    for n in range(20):
        assert jsonfile.save(path, {"n": n}, "a")
    assert time.monotonic() - start < 0.05  # 20 saves, not 20 disk waits
    assert jsonfile.flush(path)
    assert json.load(open(path)) == {"n": 19}  # the newest wins
    assert len(threads) < 20 and set(threads) == {"jsonfile-writer"}


def test_the_data_is_taken_when_saved(tmp_path, background, monkeypatch):
    _slow_writes(monkeypatch)
    path, data = str(tmp_path / "a.json"), {"items": [1]}
    jsonfile.save(path, {"x": 0}, "a")  # (busy with this one...)
    jsonfile.save(path, data, "a")
    data["items"].append(2)  # ...changed after saving: not what's written
    jsonfile.flush()
    assert json.load(open(path)) == {"items": [1]}


def test_reading_waits_for_a_queued_write(tmp_path, background, monkeypatch):
    _slow_writes(monkeypatch)
    p = Persistence(str(tmp_path))
    p.save_energy_register_wh(1234)
    assert p.load_energy_register_wh() == 1234


def test_shutdown_writes_whats_queued(tmp_path, monkeypatch):
    jsonfile.start_background()
    _slow_writes(monkeypatch, 0.02)
    paths = [str(tmp_path / f"{n}.json") for n in range(5)]
    for n, path in enumerate(paths):
        jsonfile.save(path, {"n": n}, "f")
    jsonfile.stop_background()
    assert [json.load(open(p))["n"] for p in paths] == list(range(5))
    assert jsonfile._writer is None
    jsonfile.save(paths[0], {"n": 9}, "f")  # straight away again
    assert json.load(open(paths[0]))["n"] == 9


def test_sync_and_unsaveable_data(tmp_path, background, monkeypatch):
    threads = _slow_writes(monkeypatch)
    path = str(tmp_path / "a.json")
    jsonfile.save(path, {"n": 1}, "a")
    assert jsonfile.save(path, {"n": 2}, "a", sync=True)
    assert json.load(open(path)) == {"n": 2} and threads[-1] == threading.current_thread().name
    jsonfile.flush()
    assert json.load(open(path)) == {"n": 2}  # the older queued one didn't land after it
    assert not jsonfile.save(path, {"x": object()}, "a")  # not JSON: said straight away
    jsonfile.flush()
    assert json.load(open(path)) == {"n": 2}
