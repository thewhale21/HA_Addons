"""0.9.0: sensors that report when the heating's on (e.g. Tado X's Heating for each room), to tell hot water by."""
import asyncio
import datetime
import random
from zoneinfo import ZoneInfo

import pytest

from src.calc_settings import CalcSettings, validate
from src.calculator import Calculator
from src.heat_loss import between_looks, known_share, on_series, update_gap, usual_hot_water

TZ = ZoneInfo("Europe/London")
TODAY = datetime.date(2026, 12, 25)
NOW = datetime.datetime.combine(TODAY, datetime.time(0, 5), TZ).timestamp()
LOSS, EFF = 190, 0.9625  # W/K; the boiler at 37.5 °C flow
ROOMS = ["binary_sensor.hall_heating", "binary_sensor.loft_heating"]


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()


def row(ts, state, **attrs):
    return {"state": str(state), "attributes": attrs, "last_changed": iso(ts), "last_updated": iso(ts)}


def test_every_kind_of_sensor_says_on_or_off():
    assert on_series("binary_sensor.a", [row(1, "off"), row(2, "on"), row(3, "unavailable")]) == [(1, 0.0), (2, 1.0), (3, None)]
    assert on_series("sensor.power", [row(1, 0), row(2, 35), row(3, "unknown")]) == [(1, 0.0), (2, 1.0), (3, None)]
    assert on_series("climate.a", [row(1, "heat", hvac_action="heating"), row(2, "heat", hvac_action="idle")]) == [(1, 1.0), (2, 0.0)]


def test_sensors_only_read_now_and_then_are_noticed():
    slow = [(777 + k * 2700 + (k % 3), float(k % 2)) for k in (0, 1, 3, 4, 8, 9, 13)]
    assert update_gap([slow], 0, 86400) == pytest.approx(2700, abs=10)
    assert update_gap([[(0, 0.0), (6 * 3600, 1.0), (9.4 * 3600, 0.0), (12.7 * 3600, 1.0), (13.9 * 3600, 0.0), (17.2 * 3600, 1.0),
                        (22.6 * 3600, 0.0)]], 0, 86400) is None  # just heating that doesn't go on and off much
    assert update_gap([[(k * 400, float(k % 2)) for k in range(30)]], 0, 86400) is None  # soon enough
    assert update_gap([[(0, 0.0)]], 0, 86400) is None
    assert known_share([[(43200, 0.0)]], 0, 86400) == 0.5


def test_between_looks_the_thermostats_say_when():
    H, looked = 3600.0, [k * 2700.0 for k in range(9)]

    def on(said, live=(), clear=None):
        live = list(live)
        got = between_looks([said], [live], [live if clear is None else clear], looked, 2700, 0, 6 * H)
        return [(a / 60, got[n + 1][0] / 60 if n + 1 < len(got) else None) for n, (a, v) in enumerate(got) if v == 1.0]
    off = (0.0, 0.0)
    # Said on at the look at 90 min, off at the one at 180: nothing else to go by, from the look before to the one that said off
    said = [off, (5400.0, 1.0), (10800.0, 0.0)]
    assert on(said) == [(45, 180)]
    assert on(said, [off, (3600.0, 1.0), (9600.0, 0.0)]) == [(60, 160)]  # the thermostats: at 60, and done at 160
    assert on(said, [off, (3600.0, 1.0)]) == [(60, 180)]  # still wanting heat: until it's said to be off
    assert on([off], [off, (3000.0, 1.0), (4200.0, 0.0)]) == [(50, 70)]  # came and went between two looks
    assert on([off], [off, (3000.0, 1.0), (4200.0, 0.0)], [off]) == []  # (only a flicker about what it's set to)
    assert on([off], [off, (3000.0, 1.0), (9000.0, 0.0)]) == []  # said off right through it: they didn't get any
    assert on([off, (5400.0, 1.0)], [(0.0, 1.0)]) == [(45, None)]  # wanting it all along says nothing about when
    assert between_looks([[(5400.0, None)]], [], [], looked, 2700, 0, 6 * H) == [(0.0, None)]


def test_a_day_it_is_not_known_for_has_the_usual():
    d = {"gas_kwh": 50.0, "dhw_kwh": None, "boiler_heat_kwh": 48.0, "heat_kwh": 58.0, "fit_heat_kwh": 58.0, "complete": True}
    out = usual_hot_water(d, 5)
    assert out["heat_kwh"] == pytest.approx(48 * .9 + 10) == out["fit_heat_kwh"] and out["dhw_from"] == "usual"
    assert usual_hot_water(dict(d, dhw_kwh=10.0, boiler_heat_kwh=38.4, heat_kwh=48.4), 5)["heat_kwh"] == pytest.approx(48 * .9 + 10)
    half = usual_hot_water(dict(d, partial=True, covered=0.5, fit_heat_kwh=116.0), 5)
    assert half["dhw_kwh"] == 2.5 and half["fit_heat_kwh"] == pytest.approx(half["heat_kwh"] * 2)
    assert usual_hot_water(dict(d, gas_kwh=4.0, boiler_heat_kwh=3.8), 5)["dhw_kwh"] == 2.0  # (never over half its gas)


def test_settings(tmp_path):
    s = validate({"heating_on": ["binary_sensor.hall_heating", "sensor.hall_power", "binary_sensor.hall_heating"]})
    assert s["heating_on"] == ["binary_sensor.hall_heating", "sensor.hall_power"]
    for bad in ("binary_sensor.a", ["light.x"], [""], ["binary_sensor"], ["sensor.a%d" % n for n in range(30)]):
        with pytest.raises(ValueError):
            validate({"heating_on": bad})


class Home:
    """Home Assistant's history of a combi's gas: heating in two rooms at different times, and showers that differ a
    lot from day to day (more on the cold ones, when there are guests). `every`: how often the sensors are read."""

    def __init__(self, since=None, every=30, matter=False):
        self.since, self.every, self.matter = since, every, matter

    def _day(self, day):
        rnd, n = random.Random(day.toordinal()), (TODAY - day).days
        outside = 1 + (n * 5) % 11
        midnight = datetime.datetime.combine(day, datetime.time(), TZ).timestamp()
        hall, loft = [(12, 18), (32, 45)], [(14, 20), (40, 46)]
        on = {k for a, b in hall + loft for k in range(a, b)}
        heat = LOSS * (20 - outside) * 24 / 1000
        gas = {k: heat / EFF / len(on) for k in on}
        for k in rnd.sample([k for k in range(20, 32)], 3 if outside < 6 else 1):
            gas[k] = gas.get(k, 0) + rnd.uniform(2, 4)
        return outside, midnight, hall, loft, gas

    async def query(self, payload):
        return {"time_zone": "Europe/London"}

    async def history(self, ids, start, end):
        day = datetime.datetime.fromtimestamp(start + 6 * 3600, TZ).date()
        outside, midnight, hall, loft, gas = self._day(day)
        charges = [{"start": iso(midnight + k * 1800), "consumption": gas.get(k, 0.0)} for k in range(48) if midnight + k * 1800 < end]
        before = midnight - 3600
        out = {"sensor.gas": [row(midnight + 86000, 1, charges=charges)], "sensor.outside": [row(before, outside)],
               "climate.hall": [row(before, "heat", current_temperature=20.0, temperature=16.0)]}  # (never looks to be calling)
        if self.since is None or day >= self.since:
            for name, times in zip(ROOMS, (hall, loft)):
                rows = [row(before, "off")]
                for a, b in times:
                    for k, state in ((a, "on"), (b, "off")):
                        t = midnight + k * 1800
                        seen = -(-(t - 777) // self.every) * self.every + 777  # when it was next read
                        rows.append(row(seen, state))
                out[name] = rows
        if self.matter:  # (up to date, but only the temperature and what it's set to)
            for name, times in zip(("climate.hall", "climate.loft"), (hall, loft)):
                out[name] = [row(before, "heat", current_temperature=19.0, temperature=16.0)]
                for a, b in times:
                    out[name] += [row(midnight + a * 1800 + 20, "heat", current_temperature=19.0, temperature=21.0),
                                  row(midnight + b * 1800 - 1500, "heat", current_temperature=20.8, temperature=21.0),
                                  row(midnight + b * 1800, "heat", current_temperature=21.0, temperature=21.0),
                                  row(midnight + b * 1800 + 900, "heat", current_temperature=20.9, temperature=16.0)]
        return {k: v for k, v in out.items() if k in ids}


def _run(home, tmp_path, **settings):
    tmp_path.mkdir(exist_ok=True)
    s = CalcSettings(str(tmp_path))
    s.update({"floors": [{"name": "Ground", "entity": "climate.hall", "area": 60}], "hot_water": "auto", **settings})
    calc = Calculator(str(tmp_path), s)
    asyncio.new_event_loop().run_until_complete(calc.update(home, {"gas": "sensor.gas", "outside": "sensor.outside"}, today=TODAY, now=NOW))
    return calc


def test_the_heat_loss_is_right_with_the_sensors(tmp_path):
    calc = _run(Home(), tmp_path, heating_on=ROOMS)
    d = calc.days["2026-12-24"]
    assert d["calling_from"] == "sensors" and d["heating_gap_min"] is None and d["heating_h"] == 11.0  # (6 to 10, 16 to 23)
    true = sum(v for k, v in Home()._day(datetime.date(2026, 12, 24))[4].items() if 20 <= k < 32)
    assert d["dhw_kwh"] == pytest.approx(true, abs=0.05)
    assert calc.result["heat_loss_w_k"] == pytest.approx(LOSS, abs=1) and calc.result["r2"] > 0.999
    left_in = _run(Home(), tmp_path / "b", hot_water="none")
    assert left_in.result["heat_loss_w_k"] > LOSS + 15  # (more hot water on cold days looks like heat loss)


def test_sensors_read_every_45_minutes_still_do(tmp_path):
    calc = _run(Home(every=2700), tmp_path, heating_on=ROOMS)
    assert calc.days["2026-12-24"]["heating_gap_min"] == 45
    assert calc.result["heat_loss_w_k"] == pytest.approx(LOSS, abs=6)


def test_with_the_same_thermostats_through_matter_too(tmp_path):
    """Tado's cloud says whether, 45 minutes late; Matter says when: together as good as up to date."""
    floors = [{"name": "Ground", "entity": "climate.hall", "area": 60}, {"name": "Loft", "entity": "climate.loft", "area": 30}]
    cloud = _run(Home(every=2700), tmp_path / "cloud", heating_on=ROOMS)
    both = _run(Home(every=2700, matter=True), tmp_path / "both", heating_on=ROOMS, floors=floors)
    day = datetime.date(2026, 12, 24)
    true = sum(v for k, v in Home()._day(day)[4].items() if 20 <= k < 32)
    d = both.days[day.isoformat()]
    assert d["calling_from"] == "sensors and thermostats" and d["heating_gap_min"] == 45 and d["heating_h"] == pytest.approx(11, abs=0.1)
    assert d["dhw_kwh"] == pytest.approx(true, abs=0.05)
    errors = lambda calc: [abs(x["dhw_kwh"] - sum(v for k, v in Home()._day(datetime.date.fromisoformat(x["date"]))[4].items() if 20 <= k < 32))  # noqa: E731
                           for x in calc.days.values() if x["complete"]]
    assert max(errors(both)) < 0.1 < max(errors(cloud))
    # Matter thermostats added to the list as well, not as a floor: used the same way, not taken at their word
    added = _run(Home(every=2700, matter=True), tmp_path / "added", heating_on=[*ROOMS, "climate.loft"])
    assert added.days[day.isoformat()]["dhw_kwh"] == pytest.approx(true, abs=0.05)


def test_days_before_the_sensors_have_the_usual_hot_water(tmp_path):
    calc = _run(Home(since=datetime.date(2026, 12, 20)), tmp_path, heating_on=ROOMS)
    by = {d["date"]: d["dhw_from"] for d in calc.day_list()}
    assert by["2026-12-24"] == "heating off" and by["2026-12-17"] == "usual"
    assert calc.days["2026-12-17"]["dhw_from"] != "usual"  # (kept as it was read)
    assert calc.result["heat_loss_w_k"] == pytest.approx(LOSS, abs=25)
    few = _run(Home(since=datetime.date(2026, 12, 23)), tmp_path / "few", heating_on=ROOMS)
    assert "usual" not in {d["dhw_from"] for d in few.day_list()}


def test_what_is_on_now():
    import types

    from src.__main__ import heating_now
    st = lambda state, name, **a: {"state": state, "attributes": {"friendly_name": name, **a}}  # noqa: E731
    states = {"binary_sensor.hall_heating": st("off", "Hall Heating"),
              "climate.hall": st("heat", "Hall", current_temperature=18.0, temperature=21.0),
              "climate.loft": st("heat", "Loft", current_temperature=21.0, temperature=16.0)}
    now = lambda: heating_now(types.SimpleNamespace(states=states), ["binary_sensor.hall_heating"], ["climate.hall", "climate.loft", "sensor.x"])  # noqa: E731
    assert now() == {"on": False, "by": [], "wants": ["Hall"]}
    states["binary_sensor.hall_heating"]["state"] = "on"
    assert now()["on"] and now()["by"] == ["Hall Heating"]
    states["binary_sensor.hall_heating"]["state"] = "unavailable"
    assert now()["on"] is None
    assert heating_now(types.SimpleNamespace(states=states), []) is None


def test_a_quiet_day_goes_by_how_often_it_updated_before(tmp_path):
    calc = _run(Home(every=2700, matter=True), tmp_path, heating_on=ROOMS)
    e = {"floors": [], "heating": ROOMS[:1]}
    rows = {ROOMS[0]: [row(0, "off"), row(40_000, "on"), row(60_000, "off")]}
    assert calc._heating(rows, e, 0, 86400)[3] == 45 * 60
    calc.days = {}
    assert calc._heating(rows, e, 0, 86400)[2:] == ("sensors", None)
