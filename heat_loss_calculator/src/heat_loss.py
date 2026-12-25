"""The heat loss calculation: Home Assistant history in, your home's heat loss out.

Pure (no I/O) so it can be tested on its own; src/__main__.py fetches the
history and stores the days.

1. Each day (local midnight to midnight) is summarised from the history of
   the gas sensor, the outside temperature, the flow temperature (or a fixed
   one) and the inside thermostats:
   - gas: each half hour's use from the sensor's charges attribute (Octopus
     Energy's accumulative consumption sensors list every half hour, with
     its start, whenever the data arrives, which can be hours later); for
     other sensors, the change between readings (a drop is a reset at
     midnight, so the new reading is all new use);
   - heat: each half hour's gas times the boiler's efficiency at that half
     hour's flow temperature;
   - temperatures: time-weighted means (a reading holds until the next);
     inside is the floors' means weighted by their floor area.
   - hot water: on a combi, gas burnt while no floor's thermostat is calling
     for heat is hot water (showers, taps), not heat for the house, and is
     taken out; or a set amount a day. Calling: its hvac_action, or (most
     thermostats don't have one) on heat and under its set temperature.
2. The fit: a straight line through each day's heat against inside minus
   outside (ΔT). Its slope ÷ 24 h is the heat loss (W/K). Hot water and
   cooking are about the same every day, so on a combi they end up in where
   the line crosses ΔT 0 (with the free heat from the sun, people and
   appliances), not in the slope. Today so far is summarised the same way
   up to now, scaled to a whole day's heat and weighted by the part of the
   day covered, so it joins the fit without a few hours counting as a day.
"""
from __future__ import annotations

import bisect
import datetime
import math
from typing import Iterable, Optional

HH = 1800  # a half hour, s
MAX_GAS_GAP_S = 3 * 3600  # a gap between gas readings longer than this: the day's incomplete
EDGE_S = 90 * 60  # ...and the first and last reading must be this close to midnight
MIN_TEMP_COVER = 0.8  # temperatures must cover this much of the day
MIN_DAYS = 5  # the fewest days for a fit
MIN_SPREAD = 3.0  # ...and their ΔT must span at least this (°C)
MIN_PARTIAL_COVER = 0.1  # a part-day (today so far) is used once this much of it has passed


# --- readings -------------------------------------------------------------------


def parse_ts(text) -> Optional[float]:
    if not text:
        return None
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def value_of(st: dict, attribute: Optional[str] = None) -> Optional[float]:
    """A state's number: its state, or an attribute (a climate entity's current_temperature)."""
    if not st:
        return None
    raw = (st.get("attributes") or {}).get(attribute) if attribute else st.get("state")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def temperature_attribute(entity_id: str) -> Optional[str]:
    """Where an entity keeps its temperature: climate in current_temperature, weather in
    temperature, sensors in their state."""
    domain = (entity_id or "").split(".", 1)[0]
    return {"climate": "current_temperature", "weather": "temperature"}.get(domain)


def series(rows: Iterable[dict], attribute: Optional[str] = None, gaps: bool = False) -> list:
    """History rows (state, attributes, last_changed / last_updated) to [(ts, value)], oldest
    first. With an attribute, last_updated (attribute changes don't move last_changed). With
    gaps, unavailable / unknown states stay in as None (so the reading before doesn't hold
    through them); without, they're left out."""
    out = []
    for row in rows or []:
        ts = parse_ts(row.get("last_updated") if attribute else row.get("last_changed")) \
            or parse_ts(row.get("last_changed")) or parse_ts(row.get("last_updated"))
        value = value_of(row, attribute)
        if ts is not None and (value is not None or gaps):
            out.append((ts, value))
    out.sort(key=lambda p: p[0])
    return out


GAS_MAX_KW = 60.0  # no home boiler burns faster: a bigger jump in the readings is a glitch
ELECTRIC_MAX_KW = 15.0  # ...nor does an air con unit or heater use more


def gas_deltas(points: list[tuple[float, float]], max_kw: Optional[float] = None) -> list[tuple[float, float]]:
    """kWh used between readings of an accumulating sensor, at each reading's time. A drop is a
    reset (midnight): the new reading is all new use. With max_kw, a jump faster than that is
    a glitch, not use: e.g. a lifetime total that drops to 0 for a moment (a restart) and comes
    back, which would otherwise count the whole total as used."""
    out, prev, prev_ts = [], None, None
    for ts, value in points:
        if prev is not None:
            delta = max(0.0, value - prev if value >= prev - 0.001 else value)
            hours = max((ts - prev_ts) / 3600, 1 / 60)
            if max_kw is not None and delta > max_kw * hours + 0.05:
                delta = 0.0
            out.append((ts, delta))
        prev, prev_ts = value, ts
    return out


def energy_series(rows: Iterable[dict]) -> list[tuple[float, float]]:
    """An energy sensor's history to [(ts, kWh)]: in kWh whatever it reports in (Wh, kWh, MWh)."""
    scale = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0}
    out = []
    for row in rows or []:
        unit = str((row.get("attributes") or {}).get("unit_of_measurement") or "kWh").strip().lower()
        for ts, value in series([row]):
            out.append((ts, value * scale.get(unit, 1.0)))
    out.sort(key=lambda p: p[0])
    return out


def gas_charges(rows: Iterable[dict]) -> dict[int, float]:
    """Each half hour's gas (kWh) by its start (s since the epoch), from the charges attribute
    of an Octopus Energy accumulative consumption sensor's history: [{start, end, consumption
    or consumption_kwh}]. A later state's figure for the same half hour wins."""
    out: dict[int, float] = {}
    for row in rows or []:
        for charge in (row.get("attributes") or {}).get("charges") or []:
            if not isinstance(charge, dict):
                continue
            start = parse_ts(charge.get("start"))
            kwh = charge.get("consumption_kwh", charge.get("consumption"))
            try:
                kwh = float(kwh)
            except (TypeError, ValueError):
                continue
            if start is not None and math.isfinite(kwh):
                snapped = int(round(start / HH) * HH)
                # Snapping hides sub-minute rounding, but must not move a time zone whose
                # half hours don't fall on :00/:30 (e.g. a 45-minute offset).
                key = snapped if abs(start - snapped) <= 60 else int(round(start))
                out[key] = max(0.0, kwh)
    return out


CALL_BELOW = 0.3  # a thermostat without hvac_action calls for heat until this close to its set temperature (°C)


def heating_series(rows: Iterable[dict], below: float = CALL_BELOW) -> list:
    """A climate entity's history to [(ts, 1.0 calling for heat / 0.0 not / None unknown)]:
    from its hvac_action attribute, or, when it doesn't have one, worked out: on heat and more
    than `below` under its set temperature (off: not calling)."""
    out = []
    for row in rows or []:
        ts = parse_ts(row.get("last_updated")) or parse_ts(row.get("last_changed"))
        if ts is not None:
            out.append((ts, _calling(row, below)))
    out.sort(key=lambda p: p[0])
    return out


def _calling(row: dict, below: float = CALL_BELOW) -> Optional[float]:
    attrs = row.get("attributes") or {}
    action = attrs.get("hvac_action")
    if action not in (None, "", "unavailable", "unknown"):
        return 1.0 if action == "heating" else 0.0
    state = row.get("state")
    if state == "off":
        return 0.0
    if state not in ("heat", "auto", "heat_cool"):
        return None
    current, target = value_of(row, "current_temperature"), value_of(row, "temperature")
    if current is None or target is None:
        return None
    return 1.0 if current < target - below else 0.0


def calling_from(rows: Iterable[dict]) -> Optional[str]:
    """How a thermostat's calling for heat is known: "reported" (hvac_action), "worked out"
    (its temperature against what it's set to), or None."""
    rows = list(rows or [])
    if any((r.get("attributes") or {}).get("hvac_action") not in (None, "", "unavailable", "unknown") for r in rows):
        return "reported"
    if any(_calling(r) is not None for r in rows):
        return "worked out"
    return None


def on_series(entity_id: str, rows: Iterable[dict]) -> list:
    """What says the heating's on, to [(ts, 1.0 on / 0.0 off / None unknown)]: a climate entity's calling
    for heat, a sensor's power (more than 0: % or W), else on or off."""
    domain = (entity_id or "").split(".", 1)[0]
    if domain == "climate":
        return heating_series(rows)
    if domain == "sensor":
        return [(ts, None if v is None else 1.0 if v > 0 else 0.0) for ts, v in series(rows, gaps=True)]
    out = []
    for row in rows or []:
        ts = parse_ts(row.get("last_changed")) or parse_ts(row.get("last_updated"))
        if ts is not None:
            out.append((ts, {"on": 1.0, "off": 0.0}.get(row.get("state"))))
    out.sort(key=lambda p: p[0])
    return out


SLOW_S = 15 * 60  # heating sensors that never change closer together than this are only looked at now and then
SLOW_MIN = 5  # ...going by this many times between changes, or more, that keep to a regular beat
SLOW_MAX_S = 60 * 60


def looks(on: list, start: float, end: float) -> list[float]:
    """When the sensors changed, those within 90 s of each other as one (they all change at one look)."""
    out: list[float] = []
    for ts in sorted({ts for points in on for ts, _ in points if start - 86400 <= ts <= end}):
        if not out or ts - out[-1] > 90:
            out.append(ts)
    return out


def update_gap(on: list, start: float, end: float) -> Optional[float]:
    """How long the heating sensors go between updates (s), when that's long enough to matter: the shortest
    time between their changes, if the others are multiples of it (else they just don't change often). Some
    are read from the cloud (Tado X without a subscription: every 45 minutes), so they say it's on up to that
    much late. None: soon enough, or too few changes to tell."""
    seen = looks(on, start, end)
    if len(seen) < SLOW_MIN + 1:
        return None
    if sum(1 for t in seen if abs(t / 900 - round(t / 900)) * 900 <= 40) >= 0.8 * len(seen):
        return None  # (on the quarter hours: that's a heating schedule)
    apart = [b - a for a, b in zip(seen, seen[1:])]
    gap = min(apart)
    on_beat = sum(1 for d in apart if abs(d / gap - round(d / gap)) < 0.1)
    return min(gap, SLOW_MAX_S) if gap >= SLOW_S and on_beat >= 0.8 * len(apart) else None


def _at(points: list, ts: float) -> Optional[float]:
    i = bisect.bisect_right([t for t, _ in points], ts) - 1
    return points[i][1] if i >= 0 else None


def _spells(series: list, start: float, end: float) -> list[tuple[float, float]]:
    """When any of them was on, as (from, to), joined up."""
    out: list = []
    for a, b in sorted((max(ts, start), min(points[n + 1][0] if n + 1 < len(points) else end, end))
                       for points in series for n, (ts, value) in enumerate(points) if value == 1.0):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def between_looks(said: list, live: list, clear: list, looked: list[float], gap: float, start: float, end: float) -> list:
    """When the heating was on, from sensors that are right but only look every `gap` s (said) and thermostats that
    are up to date but only show they'd want heat (e.g. Matter ones: heating_series, `live` until they reach what
    they're set to, `clear` only while well under it), as one series.

    What was said holds at each look. In between: when it came on, the thermostats' last change to wanting heat,
    or without one the look before (so heating isn't taken for hot water); when it went off, their last change
    to not wanting it, or the look that said so; and a spell of wanting heat that came and went between two looks
    was heating too (going by `clear`: a reading that flickers about its set temperature isn't one). One that goes on through a look that said off wasn't."""
    at = [looked[0]]
    for t in looked[1:]:  # (looks where nothing changed aren't in the history)
        n = max(1, round((t - at[-1]) / gap))
        at += [at[-1] + (t - at[-1]) * k / n for k in range(1, n)] + [t]
    while at[0] > start:
        at.insert(0, at[0] - gap)
    while at[-1] < end:
        at.append(at[-1] + gap)
    wants, sure = _spells(live, at[0], at[-1]), _spells(clear, at[0], at[-1])
    out: list = []

    def add(ts, value):
        if not out or out[-1][1] != value:
            if out and out[-1][0] >= ts:
                out.pop()
            if not out or out[-1][1] != value:
                out.append((ts, value))
    for a, b in zip(at, at[1:]):
        if a > end:
            break
        def state(ts):
            known = [v for v in (_at(p, ts + 90) for p in said) if v is not None]
            return None if not known else max(known)
        was, now = state(a), state(b)
        starts = [x for x, _ in wants if a < x <= b]
        stops = [y for _, y in wants if a < y <= b]
        if was is None or now is None and was != 1.0:
            add(a, was)
        elif was == 1.0:
            add(a, 1.0)
            if now == 0.0 and stops:
                add(stops[-1], 0.0)
        elif now == 1.0:
            begin = starts[-1] if starts else a
            if begin > a:
                add(a, 0.0)
            add(begin, 1.0)
        else:
            add(a, 0.0)
            for x, y in sure:
                if a < x and y < b:
                    add(x, 1.0)
                    add(y, 0.0)
    return out


def known_share(on: list, start: float, end: float) -> float:
    """How much of the time at least one of them said (0..1), by half hour."""
    n = max(1, int((end - start) // HH))
    return sum(1 for k in range(n) if any(step_mean(p, start + k * HH, start + (k + 1) * HH)[1] >= 0.5 for p in on)) / n


def usual_hot_water(day: dict, kwh: float) -> dict:
    """A day whose hot water isn't known, with the usual day's taken out instead, so it can sit beside days it's
    known for: left in, those would look as if the house needed more heat. Never more than half its gas."""
    gas, was = day.get("gas_kwh") or 0.0, day.get("dhw_kwh") or 0.0
    share = day.get("covered") or 1.0 if day.get("partial") else 1.0
    now = round(min(kwh * share, gas / 2), 2)
    if gas <= 0:
        return day
    if gas - was > 0.05 * gas:
        boiler = (day.get("boiler_heat_kwh") or 0.0) * (gas - now) / (gas - was)
    else:  # (all of it had been taken as hot water)
        boiler = (gas - now) * (day.get("efficiency") or efficiency(None))
    others = (day.get("heat_kwh") or 0.0) - (day.get("boiler_heat_kwh") or 0.0)
    out = dict(day, dhw_kwh=now, dhw_from="usual", calling_from=None, boiler_heat_kwh=round(boiler, 2), heat_kwh=round(boiler + others, 2))
    if day.get("fit_heat_kwh") is not None:
        out["fit_heat_kwh"] = round((boiler + others) / share, 2)
    if day.get("hh"):
        out["hh"] = [dict(h, dhw=None) for h in day["hh"]]
    return out


def step_mean(points: list[tuple[float, float]], start: float, end: float) -> tuple[Optional[float], float]:
    """The time-weighted mean of a step series over [start, end) (each reading holds until the
    next), and how much of the time it covers (0..1): before the first reading, and while
    it's unavailable (None), isn't covered."""
    if end <= start:
        return None, 0.0
    total = weight = 0.0
    for n, (ts, value) in enumerate(points):
        if value is None:
            continue
        nxt = points[n + 1][0] if n + 1 < len(points) else end
        a, b = max(ts, start), min(nxt, end)
        if b > a:
            total += value * (b - a)
            weight += b - a
    return (total / weight if weight else None), weight / (end - start)


# --- the boiler -------------------------------------------------------------------


def efficiency(flow_c: Optional[float], fixed: Optional[float] = None) -> float:
    """A condensing boiler's efficiency at a flow temperature: about 97% at 35 °C, falling to
    about 87% at 70 °C (the return is cooler, so less condenses). A fixed one wins."""
    if fixed:
        return fixed
    if flow_c is None:
        return 0.9
    return max(0.80, min(0.97, 0.97 - (flow_c - 35) * 0.003))


# --- a day ----------------------------------------------------------------------------


def day_bounds(day: datetime.date, tz) -> tuple[float, float]:
    start = datetime.datetime.combine(day, datetime.time(), tz)
    end = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time(), tz)
    return start.timestamp(), end.timestamp()


def summarise_day(day: datetime.date, tz, *, gas: list, outside: list, floors: list,
                  flow: Optional[list] = None, flow_fixed: Optional[float] = None,
                  efficiency_fixed: Optional[float] = None, charges: Optional[dict] = None,
                  hot_water: str = "none", calling: Optional[list] = None, hot_water_kwh: float = 0.0,
                  calling_from: Optional[str] = None, extra: Optional[list] = None,
                  now: Optional[float] = None, gas_source: str = "sensor",
                  sun: Optional[tuple] = None, on: Optional[list] = None) -> dict:
    """One day's summary. gas/outside/flow: [(ts, value)] (gas: the accumulating readings, from
    a little before the day); charges: each half hour's gas by its start (gas_charges), used
    instead of the readings when it has any of the day; floors: [(points, area, name)]. Returns
    the day's gas, heat, mean temperatures, ΔT and half hours, with complete False and why
    when it can't be used as a whole day (a part-day has partial True and why "So far today"
    while still being usable in the fit through fit_heat_kwh and fit_weight).

    now: s since the epoch; when it falls inside the day (today so far) only the half hours
    that have finished are used. The day is then partial: its heat is scaled to a full day in
    fit_heat_kwh and weighted by the part of the day covered (fit_weight), so it can join the
    fit without a few morning hours counting as a whole day. None means the whole day.

    extra: other heating, [(points, cop, name)]: an energy sensor's readings (kWh, adding up,
    and may start again at midnight) from a little before the day, and its COP (heat out for
    each kWh in: about 3.5 for air-to-air heat pumps, 1 for a plain electric heater). Its heat
    is added to the boiler's.

    hot_water: "auto" takes the gas of each half hour no floor called for heat in (calling:
    heating_series per floor) as hot water; "fixed" takes hot_water_kwh a day; "none" counts
    all the gas as heating. Hot water isn't heat for the house, so it's left out of heat_kwh.

    on: when the heating was on, by sensors that report it (on_series for each): only for how long it was on.

    gas_source "manual": the gas comes from meter readings you enter (src/meter.py), shared out
    over the half hours afterwards, so here the day has no gas yet: its half hours carry what the
    sharing needs (each half hour's ΔT, and "call": how much of it the thermostats called for heat).

    sun: (points, kind): a sunshine sensor, as a second thing the fit can take account of: kind
    "energy" (kWh adding up, e.g. solar panels' generation: the day's kWh) or "irradiance" (W/m²:
    the day's kWh/m²). sun_kwh is the day's, scaled to a whole day for a part-day in fit_sun."""
    start, end = day_bounds(day, tz)
    now = end if now is None else min(max(now, start), end)
    partial = now < end
    edges = [start + n * HH for n in range(int(round((end - start) / HH)) + 1)]
    slots = [a for a in edges[:-1] if a + HH <= now]  # the half hours that have finished
    starts = [int(round(a)) for a in slots]
    manual = gas_source == "manual"
    if manual:  # (the gas comes later, from your meter readings)
        gas_from, in_day, gas_why = "meter readings", [], None
        period_end = max(starts) + HH if starts else start
        if hot_water == "auto":
            hot_water = "none"  # (which half hours had the gas isn't known: nothing to tell hot water by)
    elif starts and charges and any(t in charges for t in starts):  # each half hour's own figure, whenever it arrived
        gas_from = "half hours"
        in_day = [(t, charges[t]) for t in starts if t in charges]
        missing = [t for t in starts if t not in charges]
        if missing and gas:
            # A slot missing from `charges` (e.g. the current sensor's history gap, or the previous
            # day's sensor not ready yet): estimate it from the cumulative readings, but only when
            # two nearby readings bracket that half hour. Otherwise the same reading pair would be
            # counted again for each missing slot (and the time after the last reading isn't gas).
            gas_times = [ts for ts, _ in gas]
            def _at(t):
                i = bisect.bisect_right(gas_times, t) - 1
                return (gas[i][1], gas[i][0]) if i >= 0 else (None, None)
            still = []
            for t in missing:
                va, ta = _at(t)
                vb, tb = _at(t + HH)
                if va is None or vb is None or tb <= ta or tb - ta > HH * 1.5:
                    still.append(t)
                    continue
                delta = vb - va
                if delta < -0.001:  # a reset in the half hour (midnight): all of the new reading
                    delta = vb
                hours = (tb - ta) / 3600
                if 0 <= delta <= GAS_MAX_KW * hours + 0.05:
                    in_day.append((t, delta))
                else:
                    still.append(t)
            if len(still) < len(missing):
                in_day.sort(key=lambda p: p[0])
                gas_from = "half hours + readings"
            missing = still
        if missing:
            def _hm(ts):
                return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).astimezone(tz).strftime("%H:%M")
            shown = ", ".join(_hm(t) for t in missing[:3])
            if len(missing) > 3:
                shown += f" +{len(missing) - 3} more"
            gas_why = f"Gas missing for {len(missing)} half hour{'' if len(missing) == 1 else 's'} ({shown})"
        else:
            gas_why = None
        period_end = max(starts) + HH  # the charges only cover finished half hours
    else:  # each reading's use goes in the half hour it arrived in
        gas_from = "readings"
        period_end = now
        in_day = [(ts, kwh) for ts, kwh in gas_deltas(gas, GAS_MAX_KW) if start <= ts < period_end]
        gas_why = _gas_gaps(gas, start, period_end) if period_end > start else None
    covered = max(0.0, min(1.0, (period_end - start) / (end - start)))
    extra = [(points, cop, name) for points, cop, name in (extra or [])]
    extra_in_day = [[(ts, kwh) for ts, kwh in gas_deltas(points, ELECTRIC_MAX_KW) if start <= ts < period_end]
                    for points, _, _ in extra]
    hh = []
    for a, b in zip(edges, edges[1:]):
        g = sum(kwh for ts, kwh in in_day if a <= ts < b)
        other = sum(kwh * cop for e_day, (_, cop, _) in zip(extra_in_day, extra) for ts, kwh in e_day if a <= ts < b)
        out_t, _ = step_mean(outside, a, b)
        floor_t = [step_mean(points, a, b)[0] for points, _, _ in floors]
        flow_t = flow_fixed if flow is None else step_mean(flow, a, b)[0]
        hh.append({"gas": round(g, 3), "out": _r(out_t), "in": _r(_weighted(floor_t, [f[1] for f in floors])),
                   "flow": _r(flow_t), "dhw": _hot_water(g, calling, a, b) if hot_water == "auto" else None,
                   "extra": round(other, 3) if extra else None})
        if manual:
            hh[-1]["call"] = _call_share(calling, a, b)
        if on:
            hh[-1]["on"] = _call_share(on, a, b)
    gas_kwh = sum(kwh for _, kwh in in_day)
    measured = [i for i, a in enumerate(edges[:-1]) if a + HH <= period_end]
    on_known = [hh[i]["on"] for i in measured if hh[i].get("on") is not None] if on else []
    known = [hh[i]["dhw"] for i in measured if hh[i]["dhw"] is not None]
    if hot_water == "auto" and measured and len(known) >= 0.8 * len(measured):  # the thermostats said when they were calling
        dhw_from, dhw = "heating off", sum(known)
    elif hot_water == "fixed":
        # a set amount a day: only the part of the day measured so far
        dhw_from, dhw = "set", min((hot_water_kwh or 0.0) * covered, gas_kwh)
    else:
        dhw_from, dhw = None, 0.0
    for h in hh:
        h["dhw"] = round(h["dhw"], 3) if dhw_from == "heating off" and h["dhw"] is not None else None
    eff = lambda h: efficiency(h["flow"] if h["flow"] is not None else flow_fixed, efficiency_fixed)  # noqa: E731
    if dhw_from == "heating off":
        heat = sum((h["gas"] - (h["dhw"] or 0.0)) * eff(h) for h in hh)
    else:  # a set amount: off the day's gas, at the day's efficiency
        all_heat = sum(h["gas"] * eff(h) for h in hh)
        heat = all_heat * (1 - dhw / gas_kwh) if gas_kwh else 0.0
    space_gas = gas_kwh - dhw
    boiler_heat = heat
    others = [{"name": name, "kwh": round(sum(k for _, k in e_day), 2), "cop": cop,
               "heat_kwh": round(sum(k for _, k in e_day) * cop, 2), "read": any(v is not None for _, v in points)}
              for e_day, (points, cop, name) in zip(extra_in_day, extra)]
    heat += sum(o["heat_kwh"] for o in others)
    sun_kwh = _sun(sun, start, period_end) if sun else None
    out_mean, out_cover = step_mean(outside, start, period_end)
    floor_means = [step_mean(points, start, period_end) for points, _, _ in floors]
    in_mean = _weighted([m for m, _ in floor_means], [f[1] for f in floors])
    in_cover = min((c for m, c in floor_means), default=0.0)
    if flow is None:
        flow_mean = flow_fixed
    else:  # while the boiler's burning: what its efficiency follows
        burning = [(h["flow"], h["gas"]) for h in hh if h["gas"] > 0 and h["flow"] is not None]
        flow_mean = (sum(f * g for f, g in burning) / sum(g for _, g in burning)) if burning else step_mean(flow, start, period_end)[0]
    unread = [o["name"] for o in others if not o["read"]]
    why_data = (gas_why or _temps_missing(out_cover, in_cover, floors, covered)
                or (f"No readings from {unread[0]}" if unread else None)) if period_end > start else None
    why = why_data or ("So far today" if partial else None)
    if partial and why_data:
        why = f"So far today ({why_data})"
    d_t = None if in_mean is None or out_mean is None else in_mean - out_mean
    usable = partial and why_data is None and covered >= MIN_PARTIAL_COVER
    fit_heat = (round(heat / covered, 2) if usable
                else round(heat, 2) if not partial and why_data is None else None)
    if manual:
        fit_heat = None  # (the fit takes the gas between your readings: src/meter.py)
    return {
        "date": day.isoformat(),
        "gas_kwh": round(gas_kwh, 2), "heat_kwh": round(heat, 2), "boiler_heat_kwh": round(boiler_heat, 2),
        "other": [{k: v for k, v in o.items() if k != "read"} for o in others],
        "dhw_kwh": round(dhw, 2) if dhw_from else None, "dhw_from": dhw_from,
        "calling_from": calling_from if dhw_from == "heating off" else None,
        "efficiency": round(boiler_heat / space_gas, 3) if space_gas > 0.01 else round(efficiency(flow_mean, efficiency_fixed), 3),
        "outside": _r(out_mean), "inside": _r(in_mean), "dt": _r(d_t), "flow": _r(flow_mean),
        "floors": [{"name": name, "temp": _r(m)} for (_, _, name), (m, _) in zip(floors, floor_means)],
        "complete": why_data is None and not partial, "why": why, "why_data": why_data,
        "partial": partial, "covered": round(covered, 4),
        "fit_heat_kwh": fit_heat, "fit_weight": round(covered, 4) if fit_heat is not None else None,
        "gas_from": gas_from,
        "heating_h": round(sum(on_known) / 2, 1) if on_known and len(on_known) >= 0.8 * len(measured) else None,
        "sun_kwh": _r(sun_kwh, 3),
        "fit_sun": (_r(sun_kwh / covered, 3) if partial and covered else _r(sun_kwh, 3)) if sun_kwh is not None and fit_heat is not None else None,
        "manual": manual or None,
        "hh": hh,
    }


def _call_share(calling: Optional[list], a: float, b: float) -> Optional[float]:
    """How much of a half hour the thermostats called for heat (0..1; the most any floor did),
    None when they didn't say."""
    best = None
    for series in calling or []:
        frac, cover = step_mean(series, a, b)
        if cover >= 0.5 and frac is not None:
            best = frac if best is None else max(best, frac)
    return None if best is None else round(best, 3)


def _sun(sun: tuple, start: float, end: float) -> Optional[float]:
    """The sunshine between start and end: kWh from an energy sensor (adding up, may start again
    at midnight), or kWh/m² from an irradiance sensor (W/m²)."""
    points, kind = sun
    if not points or end <= start:
        return None
    if kind == "irradiance":
        mean, cover = step_mean(points, start, end)
        return None if mean is None or cover < MIN_TEMP_COVER else max(0.0, mean) * (end - start) / 3600 / 1000
    deltas = [kwh for ts, kwh in gas_deltas(points, 50.0) if start <= ts < end]
    return sum(deltas) if any(ts <= end for ts, _ in points) else None


def _hot_water(gas: float, calling: Optional[list], a: float, b: float) -> Optional[float]:
    """A half hour's hot water: all its gas when no floor called for heat in it, none when one
    did, None when the thermostats didn't say."""
    if not calling:
        return None
    seen = False
    for series in calling:
        frac, cover = step_mean(series, a, b)
        if cover < 0.5:
            continue
        seen = True
        if frac and frac > 0.05:
            return 0.0
    return gas if seen else None


def _gas_gaps(gas, start, end) -> Optional[str]:
    times = [ts for ts, _ in gas]
    inside = [ts for ts in times if start <= ts < end]
    if not inside:
        return "No gas readings"
    if not any(ts < start for ts in times) and inside[0] - start > EDGE_S:
        return "Gas readings start late"
    if end - inside[-1] > EDGE_S:
        return "Gas readings stop early"
    near = [ts for ts in times if start - EDGE_S <= ts <= end + EDGE_S]
    if any(b - a > MAX_GAS_GAP_S for a, b in zip(near, near[1:])):
        return "A gap in the gas readings"
    return None


def _temps_missing(out_cover, in_cover, floors, expect: float = 1.0) -> Optional[str]:
    """Whether the temperatures cover enough of the period that should have data (expect: the
    part of the day measured, 1 for a whole day)."""
    want = MIN_TEMP_COVER * max(0.0, min(1.0, expect))
    if want > 0 and out_cover < want:
        return "Outside temperature missing"
    if not floors:
        return "No inside temperature"
    if want > 0 and in_cover < want:
        return "Inside temperature missing"
    return None


def _weighted(values: list, weights: list) -> Optional[float]:
    pairs = [(v, w if w and w > 0 else 1.0) for v, w in zip(values, weights) if v is not None]
    total = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / total if total else None


def _r(v, d: int = 2):
    return None if v is None else round(v, d)


# --- the fit -----------------------------------------------------------------------------


def _fit_points(days: list[dict], min_dt: float, excluded) -> list[tuple]:
    """(date, ΔT, heat a day, weight, sunshine a day or None) for the days the fit can use. A
    part-day (today so far) uses its heat scaled to a whole day (fit_heat_kwh) and counts as the
    part of the day it covers (fit_weight); days stored before part-days were used have neither,
    so a complete day's heat counts once."""
    skip = set(excluded or ())
    pts = []
    for d in days:
        if d.get("date") in skip:
            continue
        x = d.get("dt")
        if x is None or x < min_dt:
            continue
        y, w = d.get("fit_heat_kwh"), d.get("fit_weight")
        if y is None:  # a whole day stored before part-days were weighed
            if not d.get("complete") or d.get("heat_kwh") is None or d.get("manual"):
                continue
            y, w = d["heat_kwh"], 1.0
        if w is None or w <= 0 or y is None:
            continue
        pts.append((d["date"], x, y, min(float(w), 1.0), d.get("fit_sun")))
    return pts


def _weighted_sums(pts) -> tuple[float, float, float, float, float, float]:
    sw = sum(p[3] for p in pts)
    mx = sum(p[3] * p[1] for p in pts) / sw
    my = sum(p[3] * p[2] for p in pts) / sw
    sxx = sum(p[3] * (p[1] - mx) ** 2 for p in pts)
    sxy = sum(p[3] * (p[1] - mx) * (p[2] - my) for p in pts)
    syy = sum(p[3] * (p[2] - my) ** 2 for p in pts)
    return sw, mx, my, sxx, sxy, syy


SUN_MIN_POINTS = 10  # the sunshine's taken account of with at least this many days (or stretches) that have it
SUN_MIN_DAYS = 10.0  # ...worth this many days


def fit(days: list[dict], min_dt: float = 5.0, excluded: Iterable[str] = (), sun: bool = False) -> dict:
    """The straight line through heat per day against ΔT, from the days with ΔT at least min_dt
    that aren't excluded. heat_loss (W/K) is its slope ÷ 24 h; baseline (kWh/day) is where it
    crosses ΔT 0 (hot water and cooking, less the free heat). Today so far joins as a part-day:
    its heat is scaled to a whole day and it pulls on the line by the part of the day it covers.
    sun: take the days' sunshine into account too, when there's enough of it (fit_points)."""
    return fit_points(_fit_points(days, min_dt, excluded), min_dt, sun=sun)


def fit_points(pts: list[tuple], min_dt: float = 5.0, sun: bool = False, unit: str = "day") -> dict:
    """The fit through points (label, ΔT, heat a day, weight in days, sunshine a day or None):
    days, or the stretches between your meter readings (src/meter.py). The weight is how many
    days' worth each is, so the ± is from the days' worth there are (a part-day counts as part).

    With sun and enough points that have it, the heat's fitted against the sunshine too
    (heat = slope × ΔT + sun_coef × sunshine + baseline): a sunny day needs less gas, so without
    it sunny cold days pull the line flatter and the heat loss reads low. It's only kept when the
    sun shows as making less heat needed (sun_coef below 0) and the heat loss is still positive;
    the baseline is then given at the average sunshine, so the line drawn is the average day's."""
    out = {"ok": False, "days": len(pts), "weight_days": round(sum(p[3] for p in pts), 2),
           "used": [p[0] for p in pts], "method": None, "unit": unit}
    if len(pts) < MIN_DAYS:
        out["why"] = f"Needs {MIN_DAYS} {unit}s with ΔT of {min_dt:g} °C or more for the full fit: {len(pts)} so far"
        return estimate(pts, out)
    xs = [p[1] for p in pts]
    if max(xs) - min(xs) < MIN_SPREAD:
        out["why"] = f"Needs {unit}s at more different temperatures for the full fit (ΔT spans {max(xs) - min(xs):.1f} °C so far)"
        return estimate(pts, out)
    sw, mx, my, sxx, sxy, syy = _weighted_sums(pts)
    if sxx <= 0:
        return estimate(pts, out)
    slope = sxy / sxx
    intercept = my - slope * mx
    resid = sum(p[3] * (p[2] - (slope * p[1] + intercept)) ** 2 for p in pts)
    dof = sw - 2  # (the days' worth there are, less the line's two numbers)
    se = math.sqrt(resid / dof / sxx) if dof > 0.5 else None  # (too few days' worth to say)
    r2 = round(sxy * sxy / (sxx * syy), 3) if syy else 1.0
    sun_note = None
    if sun:
        with_sun = [p for p in pts if p[4] is not None]
        if len(with_sun) >= SUN_MIN_POINTS and sum(p[3] for p in with_sun) >= SUN_MIN_DAYS and len(with_sun) >= 0.8 * len(pts):
            two = _fit_with_sun(with_sun)
            if two and two["coef"] < 0 and two["slope"] > 0:
                slope, se, r2 = two["slope"], two["se"], two["r2"]
                intercept = two["intercept"] + two["coef"] * two["mean_sun"]
                out["sun"] = {"coef": round(two["coef"], 3), "mean": round(two["mean_sun"], 2),
                              "slope_without": round(sxy / sxx, 3), "points": len(with_sun)}
                pts = with_sun
                out["used"] = [p[0] for p in pts]
                out["days"], out["weight_days"] = len(pts), round(sum(p[3] for p in pts), 2)
            else:
                sun_note = "The sunshine made no clear difference, so it's not taken into account"
        else:
            sun_note = f"The sunshine is taken into account once there are {SUN_MIN_POINTS} {unit}s with it"
    if sun_note:
        out["sun_note"] = sun_note
    out.update({
        "ok": slope > 0, "method": "fit",
        "slope_kwh_per_k_day": round(slope, 3), "baseline_kwh": round(intercept, 2),
        "heat_loss_w_k": round(slope * 1000 / 24, 1), "plus_minus_w_k": None if se is None else round(1.96 * se * 1000 / 24, 1),
        "r2": r2,
        "dt_range": [round(min(p[1] for p in pts), 1), round(max(p[1] for p in pts), 1)],
    })
    if slope <= 0:
        out["why"] = f"The {unit}s don't show more heat on colder {unit}s yet"
    return out


def _fit_with_sun(pts: list[tuple]) -> Optional[dict]:
    """Weighted least squares of heat against ΔT and sunshine: {slope, coef, intercept, se (of
    the slope), r2, mean_sun}, or None when the two can't be told apart."""
    sw = sum(p[3] for p in pts)
    mx = sum(p[3] * p[1] for p in pts) / sw
    ms = sum(p[3] * p[4] for p in pts) / sw
    my = sum(p[3] * p[2] for p in pts) / sw
    sxx = sum(p[3] * (p[1] - mx) ** 2 for p in pts)
    sss = sum(p[3] * (p[4] - ms) ** 2 for p in pts)
    sxs = sum(p[3] * (p[1] - mx) * (p[4] - ms) for p in pts)
    sxy = sum(p[3] * (p[1] - mx) * (p[2] - my) for p in pts)
    ssy = sum(p[3] * (p[4] - ms) * (p[2] - my) for p in pts)
    syy = sum(p[3] * (p[2] - my) ** 2 for p in pts)
    det = sxx * sss - sxs * sxs
    if sxx <= 0 or sss <= 0 or det <= 1e-9 * sxx * sss:
        return None
    a = (sxy * sss - ssy * sxs) / det
    b = (ssy * sxx - sxy * sxs) / det
    c = my - a * mx - b * ms
    resid = sum(p[3] * (p[2] - (a * p[1] + b * p[4] + c)) ** 2 for p in pts)
    dof = sw - 3
    se = math.sqrt(resid / dof * sss / det) if dof > 0.5 else None
    return {"slope": a, "coef": b, "intercept": c, "se": se, "r2": round(1 - resid / syy, 3) if syy else 1.0, "mean_sun": ms}


def estimate(pts, out: dict) -> dict:
    """Too few days for a line: the heat loss from the heat over the ΔT of the days there are
    (a line through 0, as if the hot water and the free heat cancel out). From one day; ± from
    how much the days differ, when there are two or more."""
    days = [p for p in pts if p[1] and p[1] > 0 and p[2] is not None]
    if not days:
        return out
    sw = sum(p[3] for p in days)
    per_day = [p[2] / p[1] for p in days]  # kWh a day per °C
    mean = sum(p[3] * v for p, v in zip(days, per_day)) / sw
    slope = sum(p[3] * p[2] for p in days) / sum(p[3] * p[1] for p in days)
    n = len(days)
    pm = None
    if n >= 2:
        sd = math.sqrt(sum(p[3] * (v - mean) ** 2 for p, v in zip(days, per_day)) / (n - 1))
        pm = round(1.96 * sd / math.sqrt(n) * 1000 / 24, 1)
    xs = [p[1] for p in days]
    out.update({
        "ok": slope > 0, "method": "estimate",
        "slope_kwh_per_k_day": round(slope, 3), "baseline_kwh": 0.0,
        "heat_loss_w_k": round(slope * 1000 / 24, 1), "plus_minus_w_k": pm, "r2": None,
        "dt_range": [round(min(xs), 1), round(max(xs), 1)],
    })
    return out


def _fit_quality(f: dict, design_in: float, design_out: float) -> dict:
    """How much to trust the fit (feature 3): label, extrapolation and warnings."""
    if not f.get("ok"):
        return {"label": "Not enough data", "warnings": [f.get("why")] if f.get("why") else []}
    design_dt = design_in - design_out
    dt_range = f.get("dt_range") or [None, None]
    dt_max = dt_range[1]
    extrap = round(max(0.0, design_dt - dt_max), 1) if dt_max is not None else None
    n = f.get("days") or 0
    wn = f.get("weight_days") or n  # today so far counts as the part of the day it covers
    r2 = f.get("r2")
    warnings = []
    if extrap is not None and extrap > 2:
        warnings.append(f"Design ΔT is {extrap:g} K above your coldest measured day — the result is extrapolated")
    if wn < 15:
        warnings.append(f"Only {wn:g} day{'s' if wn != 1 else ''} used — it firms up as more cold days come in")
    if r2 is not None and r2 < 0.6:
        warnings.append("High scatter (low R²) — check DHW/other heating, sensor readings, or excluded days")
    if f.get("method") == "estimate":
        label = "Estimate"
        if f.get("why"):
            warnings.insert(0, f["why"])
    else:
        strong = (r2 is not None and r2 >= 0.8 and wn >= 15 and (extrap is None or extrap <= 2))
        ok = (r2 is not None and r2 >= 0.6 and wn >= 7 and (extrap is None or extrap <= 5))
        label = "Strong" if strong else "OK" if ok else "Weak"
    return {"label": label, "n": n, "weight_days": round(wn, 2), "r2": r2, "dt_min": dt_range[0], "dt_max": dt_max,
            "design_dt": round(design_dt, 1), "extrapolation_k": extrap, "warnings": warnings,
            "method": f.get("method")}


def _validation(days: list[dict], f: dict, design_in: float, design_out: float) -> Optional[dict]:
    """Per-day measured/implied heat loss for the fitted days (feature 2). A part-day uses the
    heat the fit used (scaled to a whole day), with the heat actually measured so far beside it."""
    if not f.get("ok"):
        return None
    used = set(f.get("used") or [])
    design_dt = design_in - design_out
    slope = f.get("slope_kwh_per_k_day")
    baseline = f.get("baseline_kwh") or 0.0
    if slope is None or design_dt <= 0:
        return None
    rows = []
    for d in days:
        if d.get("date") not in used or not d.get("dt") or d["dt"] <= 0:
            continue
        heat, weight = d.get("fit_heat_kwh"), d.get("fit_weight")
        if heat is None:
            if not d.get("complete") or d.get("heat_kwh") is None:
                continue
            heat, weight = d["heat_kwh"], 1.0
        if weight is None or weight <= 0:
            continue
        implied_w_k = heat * 1000 / (24 * d["dt"])
        predicted = slope * d["dt"] + baseline
        if f.get("sun") and d.get("fit_sun") is not None:  # (the line's at the average sunshine)
            predicted += f["sun"]["coef"] * (d["fit_sun"] - f["sun"]["mean"])
        rows.append({
            "date": d["date"], "dt": d["dt"], "heat_kwh": heat,
            "outside": d.get("outside"), "inside": d.get("inside"),
            "implied_w_k": round(implied_w_k, 1),
            "implied_design_kw": round(implied_w_k * design_dt / 1000, 2),
            "predicted_kwh": round(predicted, 2),
            "residual_kwh": round(heat - predicted, 2),
            "dhw_kwh": d.get("dhw_kwh"), "dhw_from": d.get("dhw_from"),
            "partial": bool(d.get("partial")), "covered": d.get("covered"),
            "actual_heat_kwh": d.get("heat_kwh"), "weight": weight,
        })
    rows.sort(key=lambda r: r["date"], reverse=True)
    if not rows:
        return None
    sw = sum(r["weight"] for r in rows)
    avg = sum(r["implied_design_kw"] * r["weight"] for r in rows) / sw
    res = sum(r["residual_kwh"] * r["weight"] for r in rows) / sw
    vals = [r["implied_design_kw"] for r in rows]
    summary = {
        "implied_design_kw_avg": round(avg, 2),
        "implied_design_kw_min": round(min(vals), 2),
        "implied_design_kw_max": round(max(vals), 2),
        "residual_mean_kwh": round(res, 2),
        "n": len(rows), "partial_days": sum(1 for r in rows if r["partial"]),
    }
    return {"days": rows, "summary": summary}


def _validation_points(pts: list[tuple], meta: dict, f: dict, design_in: float, design_out: float) -> Optional[dict]:
    """Measured validation for the stretches between meter readings (src/meter.py): as
    _validation, a row for each, labelled by its dates."""
    used = set(f.get("used") or [])
    design_dt = design_in - design_out
    slope, baseline = f.get("slope_kwh_per_k_day"), f.get("baseline_kwh") or 0.0
    if not f.get("ok") or slope is None or design_dt <= 0:
        return None
    rows = []
    for label, x, y, w, sun in pts:
        if label not in used or not x or x <= 0:
            continue
        m = meta.get(label, {})
        predicted = slope * x + baseline + (f["sun"]["coef"] * (sun - f["sun"]["mean"]) if f.get("sun") and sun is not None else 0.0)
        implied = y * 1000 / (24 * x)
        rows.append({"date": m.get("to_date") or label, "label": m.get("label") or label, "from": m.get("from"), "to": m.get("to"),
                     "dt": round(x, 2), "heat_kwh": round(y, 2), "outside": m.get("outside"), "inside": m.get("inside"),
                     "implied_w_k": round(implied, 1), "implied_design_kw": round(implied * design_dt / 1000, 2),
                     "predicted_kwh": round(predicted, 2), "residual_kwh": round(y - predicted, 2),
                     "dhw_kwh": m.get("dhw_kwh"), "dhw_from": m.get("dhw_from"), "partial": False, "covered": None,
                     "actual_heat_kwh": m.get("heat_kwh"), "weight": round(w, 3), "interval": True})
    rows.sort(key=lambda r: r["from"] or r["date"], reverse=True)
    if not rows:
        return None
    sw = sum(r["weight"] for r in rows)
    vals = [r["implied_design_kw"] for r in rows]
    return {"days": rows, "summary": {
        "implied_design_kw_avg": round(sum(r["implied_design_kw"] * r["weight"] for r in rows) / sw, 2),
        "implied_design_kw_min": round(min(vals), 2), "implied_design_kw_max": round(max(vals), 2),
        "residual_mean_kwh": round(sum(r["residual_kwh"] * r["weight"] for r in rows) / sw, 2),
        "n": len(rows), "partial_days": 0}}


UNUSUAL_INSIDE = 2.0  # a day this much warmer or cooler inside than the usual is worth a look (°C)


def unusual_days(days: list[dict], used: Iterable[str]) -> list[dict]:
    """The days used whose inside temperature was well off the usual (the median of the days
    used): the thermostats turned up or down, away, a party. They pull the line, so worth a look."""
    used = set(used or ())
    temps = sorted(d["inside"] for d in days if d.get("date") in used and d.get("inside") is not None)
    if len(temps) < 5:
        return []
    mid = temps[len(temps) // 2] if len(temps) % 2 else (temps[len(temps) // 2 - 1] + temps[len(temps) // 2]) / 2
    return [{"date": d["date"], "inside": d["inside"], "usual": round(mid, 1)} for d in days
            if d.get("date") in used and d.get("inside") is not None and abs(d["inside"] - mid) > UNUSUAL_INSIDE]


def results(days: list[dict], *, min_dt: float, excluded: Iterable[str], design_in: float, design_out: float,
            area_m2: Optional[float], efficiency_note: str = "", sun: bool = False,
            points: Optional[list] = None, meta: Optional[dict] = None) -> dict:
    """The fit, and what it means: the heat loss at the design temperatures (kW, as a heat pump
    survey quotes it) and per m² of floor. points (with meta): the stretches between your meter
    readings (src/meter.py), fitted instead of the days."""
    if points is not None:
        f = fit_points(points, min_dt, sun=sun, unit="stretch")
        f["unit"] = "stretch"
    else:
        f = fit(days, min_dt, excluded, sun=sun)
    if f["ok"]:
        design_w = f["heat_loss_w_k"] * (design_in - design_out)
        f["design_kw"] = round(design_w / 1000, 2)
        f["design_plus_minus_kw"] = None if f["plus_minus_w_k"] is None else \
            round(f["plus_minus_w_k"] * (design_in - design_out) / 1000, 2)
        if area_m2:
            f["design_w_m2"] = round(design_w / area_m2, 1)
            f["heat_loss_w_k_m2"] = round(f["heat_loss_w_k"] / area_m2, 2)
    f["design_in"], f["design_out"], f["area_m2"] = design_in, design_out, area_m2
    f["quality"] = _fit_quality(f, design_in, design_out)
    if points is not None:
        validation = _validation_points(points, meta or {}, f, design_in, design_out)
        by_key = {p[0]: p for p in points}
        used = set(f.get("used") or [])
        f["stretches"] = []
        for key, m in (meta or {}).items():  # (every stretch: those not used say why)
            p = by_key.get(key)
            f["stretches"].append({**m, "key": key, "heat_per_day": round(p[2], 2) if p else None,
                                   "days": round(p[3], 2) if p else round(m.get("hours", 0) / 24, 2), "sun": p[4] if p else None,
                                   "used": key in used, "why": m.get("why") or (None if key in used else "Not used")})
    else:
        validation = _validation(days, f, design_in, design_out)
        odd = unusual_days(days, f.get("used") or [])
        if odd:
            f["unusual"] = odd
            f["quality"]["warnings"].append(
                f"{len(odd)} day{'s' if len(odd) != 1 else ''} had the inside temperature over {UNUSUAL_INSIDE:g} °C off your usual "
                f"({', '.join(o['date'] for o in odd[:3])}{'…' if len(odd) > 3 else ''}): if the heating wasn't as normal, leave "
                f"{'them' if len(odd) != 1 else 'it'} out on the Days tab")
    if f.get("sun_note"):
        f["quality"]["warnings"].append(f["sun_note"])
    if validation is not None:
        f["validation"] = validation
    return f
