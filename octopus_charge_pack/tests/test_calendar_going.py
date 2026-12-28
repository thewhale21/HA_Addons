"""0.10.11: a charge planned again while it's under way stays one event in the calendar."""
import datetime

from src.calendar_sync import MARK, plan, summary

NOW = datetime.datetime(2026, 12, 27, 4, 40, tzinfo=datetime.timezone.utc)


def _d(start, end, kwh="-3.0"):
    return {"start": f"2026-12-27T{start}:00Z", "end": f"2026-12-27T{end}:00Z", "energyAddedKwh": kwh, "type": "SMART"}


def _event(d, uid="1"):
    return {"uid": uid, "start": {"dateTime": d["start"]}, "end": {"dateTime": d["end"]}, "summary": summary(d), "description": MARK}


def test_its_energy_changing_adds_nothing():
    assert plan([_event(_d("04:30", "05:00"))], [_d("04:30", "05:00", "-2.1")], NOW) == ([], [])


def test_only_whats_left_of_it_listed_adds_nothing():
    assert plan([_event(_d("04:00", "05:00"))], [_d("04:35", "05:00", "-1.1")], NOW) == ([], [])


def test_its_end_moving_replaces_it():
    old, new = _event(_d("04:30", "05:00")), _d("04:30", "05:30", "-5")
    assert plan([old], [new], NOW) == ([old], [new])


def test_a_new_one_under_way_is_added_and_others_are_as_before():
    new, later, gone = _d("04:35", "05:00"), _d("06:00", "06:30"), _event(_d("07:00", "07:30"), "2")
    over = _event(_d("03:00", "04:00"), "3")
    assert plan([gone, over], [new, later], NOW) == ([gone], [new, later])
