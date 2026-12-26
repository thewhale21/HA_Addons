"""Supplier stops (src/stop_watch.py): a record of each RemoteStop, watched when the supplier's own
plan was still charging (seen with Octopus on 1 and 2 Dec 2026: its 10:00-12:00 plan split at 11:00,
it stopped the session then and didn't start the next part)."""
import datetime
import logging

from src.stop_watch import StopWatch, slots_text

UTC = datetime.timezone.utc
T0 = datetime.datetime(2026, 12, 2, 11, 0, 25, tzinfo=UTC).timestamp()


def iso(h, m=0):
    return datetime.datetime(2026, 12, 2, h, m, tzinfo=UTC).isoformat()


def snap(slots, plugged=True, state="Finishing", unplug=(12, 0)):
    return {"charger": {"state": state, "plugged_in": plugged},
            "schedule": {"plugged_in_since": iso(10) if plugged else None, "next_unplug": iso(*unplug) if unplug else None,
                         "ready_time": {"unplug": iso(12)}},
            "supplier": {"entity_id": "binary_sensor.x_intelligent_dispatching", "state": "on", "slots": slots}}


SPLIT = [{"start": iso(10, 1), "end": iso(11), "charge_kwh": -1.35, "source": "SMART"},
         {"start": iso(11), "end": iso(11, 30), "charge_kwh": -0.69, "source": "SMART"},
         {"start": iso(11, 30), "end": iso(12), "charge_kwh": -0.65, "source": "SMART"}]


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def test_a_stop_mid_plan_is_a_warning_watched_and_kept(tmp_path, caplog):
    clock = Clock(T0)
    state = {"snap": snap(SPLIT)}
    sw = StopWatch(str(tmp_path), clock=clock, snapshot=lambda: state["snap"])
    with caplog.at_level(logging.INFO):
        ev = sw.supplier_stopped({"started": iso(10, 1), "energy_kwh": 1.351})
    assert ev["kind"] == "mid-plan" and ev["session"]["minutes"] == 59.4
    assert ev["supplier"]["slots"] == SPLIT and ev["schedule"]["next_unplug"] == iso(12)
    warn = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warn and "still charging until" in warn[0].getMessage()
    # 5 and 15 minutes on, still nothing: a warning each, kept with it
    caplog.clear()
    clock.t = T0 + 5 * 60
    with caplog.at_level(logging.INFO):
        sw.tick()
        sw.tick()
    assert sum("Still no session 5 min" in r.getMessage() for r in caplog.records) == 1
    clock.t = T0 + 16 * 60
    sw.tick()
    assert [f.get("minutes") for f in ev["followups"]] == [5, 15]
    # Its plan ends at 12:00 without a new session: how it ended
    state["snap"] = snap([], unplug=(12, 0))
    clock.t = datetime.datetime(2026, 12, 2, 12, 0, 30, tzinfo=UTC).timestamp()
    sw.tick()
    assert ev["outcome"].startswith("no new session; the supplier's plan ended") and sw.info()["watching"] is None
    # Kept over a restart
    again = StopWatch(str(tmp_path))
    assert again.stops[-1]["kind"] == "mid-plan" and again.stops[-1]["outcome"] == ev["outcome"]


def test_a_new_session_ends_the_watch():
    clock = Clock(T0)
    sw = StopWatch(None, clock=clock, snapshot=lambda: snap(SPLIT))
    ev = sw.supplier_stopped({})
    clock.t = T0 + 90
    sw.supplier_started()
    assert ev["outcome"] == "started again after 1.5 min" and sw.info()["watching"] is None


def test_a_stop_at_the_end_of_the_plan_or_the_schedule_isnt_a_warning(caplog):
    clock = Clock(datetime.datetime(2026, 12, 2, 12, 0, 20, tzinfo=UTC).timestamp())
    sw = StopWatch(None, clock=clock, snapshot=lambda: snap(SPLIT))  # (all of it over by 12:00)
    with caplog.at_level(logging.INFO):
        assert sw.supplier_stopped({})["kind"] == "stop"
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    # The plan runs on, but the schedule unplugs as it stops
    clock.t = T0
    assert StopWatch(None, clock=clock, snapshot=lambda: snap(SPLIT, unplug=(11, 0))).supplier_stopped({})["kind"] == "stop"


def test_a_stop_just_before_the_end_is_just_the_end():
    """2.146.0: Octopus stopped at 06:27:27 with its plan and the schedule to 06:30, and the ready time was moved."""
    at = lambda h, m, s=0: Clock(datetime.datetime(2026, 12, 2, h, m, s, tzinfo=UTC).timestamp())  # noqa: E731
    half = [{"start": iso(6), "end": iso(6, 30), "charge_kwh": -0.69, "source": "SMART"}]
    kind = lambda clock, slots, unplug: StopWatch(None, clock=clock, snapshot=lambda: snap(slots, unplug=unplug)).supplier_stopped({})["kind"]  # noqa: E731
    assert kind(at(6, 27, 27), half, (6, 30)) == "stop"
    assert kind(at(6, 27, 27), half, (9, 0)) == "stop"  # (its plan's over, whenever the unplug is)
    assert kind(at(6, 24), half, (6, 30)) == "mid-plan"  # 6 minutes lost
    # Just before one slot ends with the next to follow: there's an hour of its plan left
    assert kind(at(10, 57, 30), SPLIT, (12, 0)) == "mid-plan"
    assert kind(at(10, 57, 30), SPLIT, (11, 0)) == "stop"
    assert kind(at(10, 57, 30), [SPLIT[0], SPLIT[2]], (12, 0)) == "stop"  # (the rest is half an hour away: not lost)


def test_plan_changes_are_logged_while_plugged_in(caplog):
    clock = Clock(T0 - 3600)
    state = {"snap": snap([{"start": iso(10, 1), "end": iso(12), "charge_kwh": -2.69, "source": "SMART"}], state="Charging")}
    sw = StopWatch(None, clock=clock, snapshot=lambda: state["snap"])
    sw.tick()
    state["snap"]["supplier"]["slots"][0]["charge_kwh"] = -2.5  # (only the kWh: not a change)
    sw.tick()
    assert sw.plan_changes == []
    state["snap"] = snap(SPLIT, state="Charging")
    with caplog.at_level(logging.INFO):
        sw.tick()
    assert len(sw.plan_changes) == 1 and "Supplier plan changed" in caplog.records[-1].getMessage()
    state["snap"] = snap(SPLIT, plugged=False)
    sw.tick()
    assert len(sw.plan_changes) == 1


def test_slots_text():
    assert slots_text([]) == "none"
    assert "0.69 kWh SMART" in slots_text(SPLIT)
