"""What it did and why (src/activity.py), 2.139.0."""
import logging

from src.activity import KEEP_DAYS, ActivityLog, LogEvents

T0 = 1797300000.0


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def test_events_are_kept_newest_first_and_over_a_restart(tmp_path):
    clock = Clock(T0)
    a = ActivityLog(str(tmp_path), clock)
    a.add("Plugged in", "The start of your slot.", cat=("charging", "schedule", "nonsense"), who="Your schedule")
    clock.t += 60
    e = a.add("Octopus started charging", "Its smart slot 10:01–11:30.", cat=("supplier",), details=[["Slot", "x"], ["Empty", ""]])
    assert e["details"] == [["Slot", "x"]] and e["level"] == "info"
    assert [x["title"] for x in a.recent()] == ["Octopus started charging", "Plugged in"]
    assert a.recent()[1]["cat"] == ["charging", "schedule"]
    assert [x["title"] for x in ActivityLog(str(tmp_path)).recent()] == ["Octopus started charging", "Plugged in"]
    assert [x["title"] for x in a.recent(since=a.events[0]["at"])] == ["Octopus started charging"]


def test_older_than_14_days_go(tmp_path):
    clock = Clock(T0)
    a = ActivityLog(str(tmp_path), clock)
    a.add("Old")
    clock.t += KEEP_DAYS * 86400 + 60
    a.add("New")
    assert [x["title"] for x in a.recent()] == ["New"]


def test_warnings_in_the_log_become_events_once_an_hour_with_secrets_hidden():
    clock = Clock(T0)
    a = ActivityLog(None, clock)
    h = LogEvents(a)
    log = logging.getLogger("src.automation")
    log.addHandler(h)
    try:
        log.warning("Ready time not set: Home Assistant refused the ready time: offline (trying again in 5 min)")
        log.warning("Ready time not set: Home Assistant refused the ready time: offline (trying again in 5 min)")
        log.info("just info")
        logging.getLogger("src.stop_watch").addHandler(h)
        logging.getLogger("src.stop_watch").warning("Supplier stopped the session (its own event)")
        log.error("Couldn't connect to wss://abc:supersecretpassword@ocpp.example/x")
    finally:
        log.removeHandler(h)
        logging.getLogger("src.stop_watch").removeHandler(h)
    ev = a.recent()
    assert len(ev) == 2
    assert ev[1]["title"] == "Ready time not set" and ev[1]["level"] == "warn" and ev[1]["cat"] == ["problems"]
    assert "supersecretpassword" not in ev[0]["why"] + ev[0]["title"]
    clock.t += 3601
    log.addHandler(h)
    try:
        log.warning("Ready time not set: Home Assistant refused the ready time: offline (trying again in 5 min)")
    finally:
        log.removeHandler(h)
    assert len(a.recent()) == 3


def test_secrets_are_hidden():
    from src.activity import hide_secrets
    assert hide_secrets("wss://abc:pa55@host/x") == "wss://abc:***@host/x"
    assert hide_secrets("failed: token=abc123, api_key: xyz") == "failed: token=***, api_key: ***"


def test_log_lines_get_a_short_title():
    """2.139.1: "Home Assistant link lost (502, ...); reconnecting" was titled just "Warning"."""
    from src.activity import log_title
    assert log_title("Ready time not set: Home Assistant refused it") == ("Ready time not set", "Home Assistant refused it")
    t = "Home Assistant link lost (502, message='Invalid response status', url='ws://supervisor/core/websocket'); reconnecting"
    assert log_title(t) == ("Home Assistant link lost", t)
    assert log_title("Home Assistant link lost (Home Assistant closed the connection); reconnecting")[0] == "Home Assistant link lost"
    assert log_title("Short one") == ("Short one", "")
    assert log_title("x" * 200)[0] == "Warning" and log_title("x" * 200, logging.ERROR)[0] == "Error"
