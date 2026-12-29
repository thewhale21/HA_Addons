"""0.74.7: at 100% the charger can't start a charge or a discharge, so it isn't pressed over and over."""
import logging

from tests.test_controller import Presses, _entities, _run, _settings, _states
from src.manager import Manager

START = "button.sigen_inverter_dc_charger_start_charging"


def _steps(m, times, st, **states):
    return [_run(m.step(_states(**states), _entities(), st, now=t)) for t in times]


def test_not_started_at_100_until_the_soc_drops(tmp_path, caplog):
    p = Presses()
    m, st = Manager(str(tmp_path), press=p.press, notify=p.notify), _settings(notify_service="notify.phone")
    with caplog.at_level(logging.WARNING):
        out = _steps(m, range(10000, 30000, 60), st, soc="100", battery="-2")
    assert p.pressed == [] and p.notes == [] and not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert out[-1].rule == "car_full" and out[-1].status == "Car full" and "once that drops" in out[-1].reason
    assert _steps(m, [30060], st, soc="99", battery="-2")[0].rule == "house_needs_power" and p.pressed == [START]


def test_tried_once_an_hour_quietly_when_the_soc_isnt_reported_any_more(tmp_path, caplog):
    p = Presses()
    m, st = Manager(str(tmp_path), press=p.press, notify=p.notify), _settings(notify_service="notify.phone")
    _steps(m, [10000], st, soc="100", battery="-2")
    with caplog.at_level(logging.WARNING):
        out = _steps(m, range(10060, 10000 + 5 * 3600, 60), st, soc="unavailable", battery="-2")
    assert p.pressed == [START] * 4 and p.notes == [] and not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert out[-1].rule == "car_full" and "min" in out[-1].reason


def test_running_at_100_carries_on_and_the_house_quiet_says_so(tmp_path):
    p = Presses()
    m, st = Manager(str(tmp_path), press=p.press), _settings()
    assert _steps(m, [10000], st, running="Discharging", soc="100", battery="-2")[0].rule == "running"
    assert _steps(m, [10060], st, running="Occupied", soc="100", battery="-2")[0].rule == "car_full"  # (no countdown)
    assert _steps(m, [20000], st, soc="100")[0].rule == "car_full" and p.pressed == []


def test_100_from_before_it_was_plugged_in_doesnt_count(tmp_path):
    """It's been driven since: started, to find out."""
    p = Presses()
    m, st = Manager(str(tmp_path), press=p.press), _settings()
    _steps(m, [10000], st, soc="100", battery="-2")
    _steps(m, [20000], st, running="Idle", soc="unavailable", battery="-2")
    out = _steps(m, [30000, 30300], st, soc="unavailable", battery="-2")
    assert "start" in [x.action for x in out] or p.pressed == [START]


def test_other_failures_still_warn(tmp_path, caplog):
    p = Presses()
    m, st = Manager(str(tmp_path), press=p.press), _settings()
    with caplog.at_level(logging.WARNING):
        _steps(m, range(10000, 11000, 60), st, soc="60", battery="-2")
    assert len(p.pressed) >= 3 and "hasn't responded" in caplog.text


def test_the_page_can_read_the_state_at_100(tmp_path):
    """An infinite wait isn't JSON: the page had nothing to show."""
    import json

    m = Manager(str(tmp_path), press=Presses().press)
    _steps(m, [10000], _settings(), soc="100", battery="-2")
    assert json.loads(json.dumps(m.snapshot(10000), allow_nan=False))["status"] == "Car full"
