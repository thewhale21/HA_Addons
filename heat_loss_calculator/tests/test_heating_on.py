"""0.9.0: sensors that report when the heating's on (e.g. Tado X's Heating for each room), to tell hot water by."""
import asyncio
import datetime
import random
from zoneinfo import ZoneInfo

import pytest

from src.calc_settings import CalcSettings, validate
from src.calculator import Calculator
from src.heat_loss import earlier, known_share, on_series, update_gap, usual_hot_water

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
    assert earlier([(0, 0.0), (5000, 1.0), (9000, 0.0), (9500, 1.0)], 2700) == [(0, 0.0), (2300, 1.0), (9000, 0.0), (9000, 1.0)]
    assert known_share([[(43200, 0.0)]], 0, 86400) == 0.5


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

    def __init__(self, since=None, every=30):
        self.since, self.every = since, every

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
        return {k: [r for r in v if True] for k, v in out.items() if k in ids}


def _run(home, tmp_path, **settings):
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


def test_days_before_the_sensors_have_the_usual_hot_water(tmp_path):
    calc = _run(Home(since=datetime.date(2026, 12, 20)), tmp_path, heating_on=ROOMS)
    by = {d["date"]: d["dhw_from"] for d in calc.day_list()}
    assert by["2026-12-24"] == "heating off" and by["2026-12-17"] == "usual"
    assert calc.days["2026-12-17"]["dhw_from"] != "usual"  # (kept as it was read)
    assert calc.result["heat_loss_w_k"] == pytest.approx(LOSS, abs=25)
    few = _run(Home(since=datetime.date(2026, 12, 23)), tmp_path / "few", heating_on=ROOMS)
    assert "usual" not in {d["dhw_from"] for d in few.day_list()}
