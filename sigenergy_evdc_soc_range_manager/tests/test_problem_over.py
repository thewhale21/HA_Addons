"""0.74.8: "Couldn't start the charger" goes from Needs attention once it's running, not at the next press."""
import pytest

from tests.test_controller import Presses, _entities, _run, _settings, _states
from src.manager import Manager


def _failing(path):
    m = Manager(str(path), press=Presses().press)
    for t in range(10000, 11000, 60):
        _run(m.step(_states(soc="60", battery="-2"), _entities(), _settings(), now=t))
    return m


def _problem(m):
    last = m.snapshot(11000)["last_action"]
    return bool(last["error"]) and not last.get("resolved")


@pytest.mark.parametrize("then", [{"running": "Discharging", "soc": "99"}, {"running": "Charging"}, {"running": "Idle"}, {"soc": "100"}])
def test_it_goes_once_its_over_and_stays_gone(tmp_path, then):
    m = _failing(tmp_path)
    assert _problem(m)
    _run(m.step(_states(**{"battery": "-2", **then}), _entities(), _settings(), now=11010))
    assert not _problem(m) and m.snapshot(11010)["last_action"]["error"]  # (the history still says)
    assert not _problem(Manager(str(tmp_path)))


def test_gone_too_when_it_was_already_running_at_a_restart(tmp_path):
    _failing(tmp_path)
    m = Manager(str(tmp_path), press=Presses().press)
    assert _problem(m)
    _run(m.step(_states(running="Discharging", soc="99", battery="-2"), _entities(), _settings(), now=11060))
    assert not _problem(m)


def test_it_stays_while_it_still_hasnt_started(tmp_path):
    m = _failing(tmp_path)
    _run(m.step(_states(soc="59", battery="0"), _entities(), _settings(), now=11010))
    assert _problem(m)
