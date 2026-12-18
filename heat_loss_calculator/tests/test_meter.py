"""0.8.0: gas meter readings taken by hand (src/meter.py), the sunshine in the fit, and the ± from
the days' worth there are (src/heat_loss.py)."""
import datetime
import math
import random
from zoneinfo import ZoneInfo

import pytest

from src import meter
from src.heat_loss import efficiency, fit, fit_points, results, summarise_day, unusual_days

TZ = ZoneInfo("Europe/London")
START = datetime.date(2026, 11, 2)
W_K = 180.0  # the made-up home's heat loss
FLOW = 50.0
GAINS = 6.0  # kWh a day of free heat (people, appliances)


def _ts(day, h, m=0):
    return datetime.datetime.combine(day, datetime.time(h, m), TZ).timestamp()


def _house(days=21, seed=3):
    """A made-up home heated 06:00 to 22:30 to 20 °C (16 °C setback), outside a different
    temperature each day with a swing over the day: each half hour's true gas, and the days as
    the add-on reads them with gas from meter readings (temperatures, thermostats calling)."""
    rnd = random.Random(seed)
    true_gas, summaries, debt = {}, {}, [0.0]
    for n in range(days):
        day = START + datetime.timedelta(days=n)
        base = rnd.uniform(-1, 12)
        outside, inside, calling = [], [], []
        for k in range(48):
            t = _ts(day, 0) + k * 1800
            out_t = base + 3 * math.sin((k / 48 - 0.35) * 2 * math.pi)
            on = 12 <= k < 45
            in_t = 20.0 if on else 17.0
            outside.append((t, out_t))
            inside.append((t, in_t))
            calling.append((t, 1.0 if on else 0.0))
        # each half hour's loss (less the free heat), made up while the thermostats call: the
        # night's setback is paid back by the morning's warm-up (the house's stored heat)
        for k in range(48):
            loss = W_K * (inside[k][1] - outside[k][1]) * 0.5 / 1000 - GAINS / 48
            debt[0] += loss
            if calling[k][1]:
                true_gas[_ts(day, 0) + k * 1800] = max(0.0, debt[0]) / efficiency(FLOW)
                debt[0] = 0.0
            else:
                true_gas[_ts(day, 0) + k * 1800] = 0.0
        climate = [{"state": "heat", "attributes": {"current_temperature": inside[k][1], "temperature": 20.0 if calling[k][1] else 16.0,
                                                    "hvac_action": "heating" if calling[k][1] else "idle"},
                    "last_updated": datetime.datetime.fromtimestamp(inside[k][0], datetime.timezone.utc).isoformat()} for k in range(48)]
        from src.heat_loss import heating_series
        summaries[day.isoformat()] = summarise_day(day, TZ, gas=[], outside=outside, floors=[(inside, 80, "House")],
                                                   flow_fixed=FLOW, gas_source="manual", calling=[heating_series(climate)])
    return true_gas, summaries


def _readings(true_gas, times, unit="m3", cv=39.5):
    """The meter at each time: the true gas so far, in the meter's units."""
    out, total, keys = [], 1000.0, sorted(true_gas)
    for t in times:
        used = sum(g * min(1.0, max(0.0, (t - k) / 1800)) for k, g in true_gas.items() if k < t)
        out.append({"ts": t, "value": total + used / meter.to_kwh(1.0, unit, cv)})
    return out


def _fit(summaries, readings, **kw):
    gas, shared = meter.share_out(summaries, readings, TZ, unit="m3", cv=39.5)
    view = meter.apply(summaries, gas, flow_fixed=FLOW, efficiency_fixed=None, hot_water="none")
    pts, meta = meter.fit_points(view, gas, shared, TZ, min_dt=0, excluded=kw.get("excluded", ()), first=None, last=None,
                                 flow_fixed=FLOW, efficiency_fixed=None)
    return view, pts, meta, results(list(view.values()), points=pts, meta=meta, min_dt=0, excluded=(), design_in=21,
                                     design_out=-3, area_m2=None)


def test_the_units():
    assert meter.to_kwh(1, "kwh", 39.5) == 1
    assert meter.to_kwh(1, "m3", 39.5) == pytest.approx(11.22, abs=0.01)  # (as on a bill)
    assert meter.to_kwh(1, "ft3", 39.5) == pytest.approx(31.77, abs=0.02)  # (100 ft³)


def test_daily_readings_measure_the_heat_loss():
    true_gas, summaries = _house()
    times = [_ts(START + datetime.timedelta(days=n), 7, (n * 13) % 50) for n in range(21)]  # about 7am, give or take
    view, pts, meta, r = _fit(summaries, _readings(true_gas, times))
    assert r["ok"] and r["method"] == "fit" and r["unit"] == "stretch"
    assert r["heat_loss_w_k"] == pytest.approx(W_K, rel=0.03)
    assert r["r2"] > 0.99 and len(pts) == 20
    # the gas between the readings, all of it shared out to the half hours: none lost or made up
    total = sum(d["gas_kwh"] for d in view.values())
    between = sum(g for k, g in true_gas.items() if times[0] <= k and k + 1800 <= times[-1])
    assert total == pytest.approx(between, rel=0.01)
    # shared by the thermostats: no gas in the night's setback (they weren't calling)
    day = view[(START + datetime.timedelta(days=5)).isoformat()]
    assert day["gas_from"] == "estimated from your readings" and all(h["est"] for h in day["hh"])
    assert sum(h["gas"] for h in day["hh"][:12]) < 0.01 and day["complete"]
    # ...and each day's share about right (not what's fitted, but what's shown)
    true_day = sum(g for k, g in true_gas.items() if _ts(START + datetime.timedelta(days=5), 0) <= k < _ts(START + datetime.timedelta(days=6), 0))
    assert day["gas_kwh"] == pytest.approx(true_day, rel=0.1)
    assert r["validation"]["days"][0]["label"].count("→") == 1


def test_weekly_readings_too():
    true_gas, summaries = _house(days=42)
    times = [_ts(START + datetime.timedelta(days=n), 18, 30) for n in range(0, 42, 4)]
    _, pts, _, r = _fit(summaries, _readings(true_gas, times))
    assert len(pts) == 10 and r["heat_loss_w_k"] == pytest.approx(W_K, rel=0.04)


def test_short_stretches_are_joined_and_days_left_out():
    true_gas, summaries = _house(days=10)
    times = [_ts(START, 8), _ts(START, 20), _ts(START + datetime.timedelta(days=1), 8), _ts(START + datetime.timedelta(days=2), 8),
             _ts(START + datetime.timedelta(days=3), 8)]
    _, pts, meta, _ = _fit(summaries, _readings(true_gas, times))
    assert [round(p[3], 2) for p in pts] == [1.0, 1.0, 1.0]  # (8am to 8pm joined to 8pm to 8am)
    _, pts, meta, r = _fit(summaries, _readings(true_gas, times), excluded=[(START + datetime.timedelta(days=1)).isoformat()])
    assert len(pts) == 1 and sum(1 for m in meta.values() if m["why"] == "Has a day you left out") == 2


def test_no_temperatures_no_stretch():
    true_gas, summaries = _house(days=3)
    times = [_ts(START, 8) - 5 * 86400, _ts(START, 8) - 4 * 86400]  # before Home Assistant's history
    gas, shared = meter.share_out(summaries, _readings(true_gas, times), TZ, unit="m3", cv=39.5)
    assert not gas and shared[0]["why"].startswith("Home Assistant had no temperatures")


def test_hot_water_spread_over_the_waking_hours():
    true_gas, summaries = _house(days=3)
    times = [_ts(START, 0), _ts(START + datetime.timedelta(days=1), 0)]
    gas, _ = meter.share_out(summaries, _readings(true_gas, times), TZ, unit="m3", cv=39.5, hot_water="fixed", hot_water_kwh=4.0)
    view = meter.apply(summaries, gas, flow_fixed=FLOW, efficiency_fixed=None, hot_water="fixed")
    d = view[START.isoformat()]
    assert d["dhw_kwh"] == pytest.approx(4.0, abs=0.01)
    assert sum(h["dhw"] for h in d["hh"][:12]) == 0  # (none in the night)


def test_readings_kept_and_checked(tmp_path):
    changed = []
    r = meter.Readings(str(tmp_path), on_change=lambda: changed.append(1))
    now = _ts(START, 12)
    r.add({"at": "2026-11-02T08:00:00+00:00", "value": 1234.5}, now)
    r.add({"ts": _ts(START, 10), "value": 1235.1}, now)
    with pytest.raises(ValueError, match="less than the reading before"):
        r.add({"ts": _ts(START, 11), "value": 1234.0}, now)
    with pytest.raises(ValueError, match="hasn't happened"):
        r.add({"ts": now + 3600, "value": 1300}, now)
    with pytest.raises(ValueError, match="already a reading"):
        r.add({"ts": _ts(START, 10) + 20, "value": 1235.2}, now)
    assert [x["value"] for x in meter.Readings(str(tmp_path)).items] == [1234.5, 1235.1] and len(changed) == 2
    assert r.delete(_ts(START, 10)) and len(meter.Readings(str(tmp_path)).items) == 1


def _days_with_sun(n=30, seed=5, sun_effect=-0.8):
    """Whole days, sunnier ones colder (as in winter): each kWh of sunshine saves 0.8 kWh of heat."""
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        dt = rnd.uniform(8, 20)
        sun = max(0.0, rnd.gauss(4 + 0.5 * (dt - 8), 2))
        heat = W_K * 24 / 1000 * dt + sun_effect * sun - GAINS + rnd.gauss(0, 1.0)
        out.append({"date": (START + datetime.timedelta(days=i)).isoformat(), "dt": round(dt, 2), "complete": True,
                    "heat_kwh": heat, "fit_heat_kwh": heat, "fit_weight": 1.0, "fit_sun": round(sun, 2), "inside": 20.0})
    return out


def test_the_sun_taken_into_account():
    days = _days_with_sun()
    plain = fit(days, 5)
    with_sun = fit(days, 5, sun=True)
    assert plain["heat_loss_w_k"] < W_K * 0.95  # (sunny cold days pull it low)
    assert with_sun["heat_loss_w_k"] == pytest.approx(W_K, rel=0.05) and with_sun["sun"]["coef"] == pytest.approx(-0.8, abs=0.25)
    # no difference from the sun: left out, and said why
    flat = fit(_days_with_sun(sun_effect=0.3), 5, sun=True)
    assert "sun" not in flat and "no clear difference" in flat["sun_note"]
    assert "10" in fit(days[:6], 5, sun=True)["sun_note"]


def test_the_plus_minus_from_the_days_worth():
    days = _days_with_sun(sun_effect=0)
    whole = fit(days[:8], 5)
    # (the same days counted as half each: half the days' worth, so a wider ±; too few to say: none)
    half = fit([dict(d, fit_weight=0.5) for d in days[:8]], 5)
    assert half["heat_loss_w_k"] == whole["heat_loss_w_k"] and half["plus_minus_w_k"] > 1.5 * whole["plus_minus_w_k"]
    assert fit([dict(d, fit_weight=0.25) for d in days[:8]], 5)["plus_minus_w_k"] is None


def test_unusual_days_named():
    days = _days_with_sun(n=8)
    days[3]["inside"] = 23.0
    assert [d["date"] for d in unusual_days(days, [d["date"] for d in days])] == [days[3]["date"]]
    r = results(days, min_dt=5, excluded=(), design_in=21, design_out=-3, area_m2=None)
    assert any("off your usual" in w for w in r["quality"]["warnings"])


def test_fit_points_direct():
    pts = [(f"s{i}", dt, W_K * 24 / 1000 * dt, 1.5, None) for i, dt in enumerate([6, 8, 10, 12, 14])]
    r = fit_points(pts, unit="stretch")
    assert r["heat_loss_w_k"] == pytest.approx(W_K) and r["weight_days"] == 7.5
