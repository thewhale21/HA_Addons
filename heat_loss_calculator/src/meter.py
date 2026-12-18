"""Gas meter readings you take yourself, for a home without a smart meter (Settings › Gas › Meter
readings): each reading's time and what the meter said, kept in /data/readings.json.

1. Between two readings: the gas used (the meter's units to kWh, as your bill works it out).
2. The fit (accurate, nothing guessed): each stretch between readings is one point, its heat a
   day against its average ΔT (inside − outside, from Home Assistant's history, half hour by half
   hour), counting for as many days as it lasts. Stretches shorter than MIN_STRETCH_H are joined
   to the next. Readings at about the same time each day are best: the house's warming and
   cooling over the day then evens out.
3. The half hours (for the charts and the Days tab, marked estimated): each stretch's gas is
   shared out over its half hours by how much heat each was likely to need, the thermostats'
   calling for heat (when they say) times how much warmer it was inside than out, with any hot
   water you set spread over the waking hours. The fit never uses this sharing: if it did, the
   days would only show back the model that shared them out.
"""
from __future__ import annotations

import datetime
import json
import logging
import os
from typing import Callable, Optional

from src import heat_loss

logger = logging.getLogger(__name__)

HH = heat_loss.HH
UNITS = ("m3", "ft3", "kwh")
VOLUME_CORRECTION = 1.02264  # as on a UK gas bill
FT3_HUNDREDS = 2.83168  # an imperial meter counts hundreds of cubic feet: m³ in each unit
CV_DEFAULT = 39.5  # MJ/m³, the calorific value on your bill (about 38 to 40)
MIN_STRETCH_H = 20  # a stretch between readings shorter than this is joined to the next for the fit
MAX_WEIGHT_DAYS = 7.0  # ...and a long one counts for at most this many days
MIN_TEMP_SHARE = 0.8  # the temperatures must cover this much of a stretch
WAKING = (6, 23)  # hot water's spread over these hours (local)
MAX_READINGS = 2000


def to_kwh(units: float, unit: str, cv: float) -> float:
    """The meter's units to kWh, as your bill does it: m³ × 1.02264 × calorific value ÷ 3.6
    (imperial meters count hundreds of cubic feet: × 2.83168 to m³ first)."""
    if unit == "kwh":
        return units
    m3 = units * (FT3_HUNDREDS if unit == "ft3" else 1.0)
    return m3 * VOLUME_CORRECTION * cv / 3.6


def validate_reading(raw, now: float) -> dict:
    """{"ts": s since the epoch (or "at": ISO time), "value": the meter's reading, "note"}."""
    if not isinstance(raw, dict):
        raise ValueError("Send {at, value}")
    ts = raw.get("ts")
    if ts is None:
        ts = heat_loss.parse_ts(raw.get("at"))
    try:
        ts = float(ts)
        value = float(raw.get("value"))
    except (TypeError, ValueError):
        raise ValueError("A reading needs a time and a number") from None
    if value < 0 or value > 1e9:
        raise ValueError("The reading must be a positive number")
    if ts > now + 300:
        raise ValueError("That time hasn't happened yet")
    if ts < now - 5 * 365 * 86400:
        raise ValueError("That's more than five years ago")
    return {"ts": round(ts), "value": value, "note": str(raw.get("note") or "").strip()[:60]}


class Readings:
    def __init__(self, data_dir: Optional[str], on_change: Optional[Callable[[], None]] = None) -> None:
        self._path = os.path.join(data_dir, "readings.json") if data_dir else None
        self.on_change = on_change
        self.items: list[dict] = self._load()

    def add(self, raw, now: float) -> dict:
        r = validate_reading(raw, now)
        if len(self.items) >= MAX_READINGS:
            raise ValueError("That's as many readings as can be kept: delete some old ones")
        if any(abs(x["ts"] - r["ts"]) < 60 for x in self.items):
            raise ValueError("There's already a reading at that time")
        items = sorted(self.items + [r], key=lambda x: x["ts"])
        i = items.index(r)
        before, after = (items[i - 1] if i else None), (items[i + 1] if i + 1 < len(items) else None)
        if before and r["value"] < before["value"] - 1e-6:
            raise ValueError(f"That's less than the reading before it ({before['value']:g}): meters only go up")
        if after and r["value"] > after["value"] + 1e-6:
            raise ValueError(f"That's more than the reading after it ({after['value']:g}): meters only go up")
        self.items = items
        self._save()
        return r

    def delete(self, ts) -> bool:
        before = len(self.items)
        self.items = [x for x in self.items if abs(x["ts"] - float(ts)) >= 1]
        if len(self.items) != before:
            self._save()
            return True
        return False

    def _load(self) -> list:
        if not self._path:
            return []
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
            return sorted([x for x in data.get("readings", []) if isinstance(x, dict) and "ts" in x and "value" in x],
                          key=lambda x: x["ts"])
        except FileNotFoundError:
            return []
        except Exception:
            logger.warning("Meter readings %s are unreadable", self._path)
            return []

    def _save(self) -> None:
        if self._path:
            try:
                tmp = self._path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"readings": self.items}, f, indent=1)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self._path)
            except Exception:
                logger.warning("Could not save the meter readings", exc_info=True)
        if self.on_change is not None:
            self.on_change()


# --- the half hours ----------------------------------------------------------------


def _slots(days: dict, tz) -> list[tuple]:
    """Every stored half hour, in time order: (start, key, index, hh)."""
    out = []
    for key in sorted(days):
        d = days[key]
        hh = d.get("hh")
        if not hh:
            continue
        start, _ = heat_loss.day_bounds(datetime.date.fromisoformat(key), tz)
        for i, h in enumerate(hh):
            out.append((start + i * HH, key, i, h))
    return out


def stretches(readings: list[dict], unit: str, cv: float) -> list[dict]:
    """Between each reading and the next: {from, to, kwh, units}."""
    out = []
    for a, b in zip(readings, readings[1:]):
        if b["ts"] <= a["ts"]:
            continue
        units = max(0.0, b["value"] - a["value"])
        out.append({"from": a["ts"], "to": b["ts"], "units": round(units, 4), "kwh": round(to_kwh(units, unit, cv), 3)})
    return out


def share_out(days: dict, readings: list[dict], tz, *, unit: str, cv: float, hot_water: str = "none",
              hot_water_kwh: float = 0.0) -> tuple[dict, list[dict]]:
    """Each stretch's gas shared out over its half hours: ({(day, index): (kWh, hot water kWh, share
    of the half hour covered)}, the stretches with how they were shared ("by thermostats", "by ΔT"
    or why not)). How much heat a half hour was likely to need: the share of it the thermostats
    called for heat (when they say; else all of it) times how much warmer it was inside than out
    (at least 0.5 °C). Hot water (a set amount a day) goes over the waking hours first."""
    slots = _slots(days, tz)
    starts = [s[0] for s in slots]
    import bisect
    gas: dict = {}
    out = []
    for st in stretches(readings, unit, cv):
        a, b = st["from"], st["to"]
        i = max(0, bisect.bisect_right(starts, a) - 1)
        inside = []
        while i < len(slots) and slots[i][0] < b:
            s0 = slots[i][0]
            share = (min(b, s0 + HH) - max(a, s0)) / HH
            if share > 0:
                inside.append((slots[i], share))
            i += 1
        covered = sum(share for _, share in inside) * HH / (b - a)
        st = dict(st, covered=round(min(1.0, covered), 3))
        if covered < 0.5:
            st["how"], st["why"] = None, "Home Assistant had no temperatures for this time"
            out.append(st)
            continue
        days_long = (b - a) / 86400
        dhw = min(st["kwh"], (hot_water_kwh or 0.0) * days_long) if hot_water == "fixed" else 0.0
        heat_gas = st["kwh"] - dhw
        calls = [h.get("call") for (_, _, _, h), _ in inside]
        known = sum(1 for c in calls if c is not None) >= 0.8 * len(calls)

        def need(h, share, by_call):
            if h.get("in") is None or h.get("out") is None:
                return None
            w = share * max(0.5, h["in"] - h["out"])
            return w * (h.get("call") if by_call and h.get("call") is not None else 1.0)
        how = "by thermostats" if known else "by ΔT"
        weights = [need(h, share, known) for (_, _, _, h), share in inside]
        if known and not any(weights):  # the gas went somewhere: the thermostats didn't catch it
            how, weights = "by ΔT", [need(h, share, False) for (_, _, _, h), share in inside]
        known_w = [w for w in weights if w is not None]
        fill = sum(known_w) / len(known_w) if known_w else 1.0  # (a half hour without temperatures: an average one)
        weights = [fill if w is None else w for w in weights]
        total = sum(weights) or 1.0
        waking = []
        for (s0, _, _, _), share in inside:
            hour = datetime.datetime.fromtimestamp(s0, tz).hour
            waking.append(share if WAKING[0] <= hour < WAKING[1] else 0.0)
        wsum = sum(waking) or sum(share for _, share in inside) or 1.0
        if not sum(waking):
            waking = [share for _, share in inside]
        parts = []
        for ((_, key, idx, h), share), w, wk in zip(inside, weights, waking):
            g = heat_gas * w / total + dhw * wk / wsum
            d = dhw * wk / wsum
            old = gas.get((key, idx), (0.0, 0.0, 0.0))
            gas[(key, idx)] = (old[0] + g, old[1] + d, min(1.0, old[2] + share))
            parts.append((h, g, d))
        st["how"], st["parts"] = how, parts
        out.append(st)
    return gas, out


def apply(days: dict, gas: dict, *, flow_fixed: Optional[float], efficiency_fixed: Optional[float],
          hot_water: str) -> dict:
    """The days with the shared-out gas in their half hours (marked estimated), and their totals
    worked out again: gas, hot water, heat (each half hour's gas at the boiler's efficiency for its
    flow temperature, plus any other heating), and how much of the day the readings cover."""
    out = {}
    for key, d in days.items():
        if not d.get("manual") or not d.get("hh"):
            out[key] = d
            continue
        hh = [dict(h) for h in d["hh"]]
        covered = 0.0
        for i, h in enumerate(hh):
            g, dw, share = gas.get((key, i), (0.0, 0.0, 0.0))
            h["gas"], h["dhw"], h["est"] = round(g, 3), (round(dw, 3) if hot_water == "fixed" else None), True
            covered += share
        n = len(hh) or 1
        gas_kwh = sum(h["gas"] for h in hh)
        dhw = sum(h["dhw"] or 0.0 for h in hh)
        eff = lambda h: heat_loss.efficiency(h["flow"] if h["flow"] is not None else flow_fixed, efficiency_fixed)  # noqa: E731
        boiler = sum((h["gas"] - (h["dhw"] or 0.0)) * eff(h) for h in hh)
        other = sum(o.get("heat_kwh") or 0.0 for o in d.get("other") or [])
        share = covered / n
        nd = dict(d, hh=hh, gas_kwh=round(gas_kwh, 2), dhw_kwh=round(dhw, 2) if hot_water == "fixed" else None,
                  dhw_from="set" if hot_water == "fixed" else None, boiler_heat_kwh=round(boiler, 2),
                  heat_kwh=round(boiler + other, 2), readings_cover=round(share, 3),
                  efficiency=round(boiler / (gas_kwh - dhw), 3) if gas_kwh - dhw > 0.01 else d.get("efficiency"),
                  gas_from="estimated from your readings")
        if share < 0.999 and not d.get("why_data"):
            nd["why"] = "Not all of it between two readings yet" if share > 0 else "No meter readings around it yet"
            nd["complete"] = False
        out[key] = nd
    return out


def fit_points(days: dict, gas: dict, shared: list[dict], tz, *, min_dt: float, excluded, first: Optional[str],
               last: Optional[str], flow_fixed: Optional[float], efficiency_fixed: Optional[float],
               sun: bool = False) -> tuple[list, dict]:
    """The fit's points from the stretches between readings: (key, ΔT, heat a day, days it
    counts for, sunshine a day or None), joining stretches shorter than MIN_STRETCH_H to the next,
    and leaving out those with a day you left out, outside the days used, or with temperatures
    missing. Each point's heat is its gas at the boiler's efficiency (the hot water you set taken
    off) plus any other heating; its ΔT the time-weighted mean over its half hours. Also
    {key: details} for the page."""
    slots = _slots(days, tz)
    skip = set(excluded or ())
    pts, meta = [], {}
    group: list[dict] = []
    for st in shared:
        group.append(st)
        if (group[-1]["to"] - group[0]["from"]) < MIN_STRETCH_H * 3600 and st is not shared[-1]:
            continue
        a, b = group[0]["from"], group[-1]["to"]
        g = group
        group = []
        dts, outs, ins, dates = [], [], [], set()
        temps = heat = 0.0
        for s0, key, idx, h in slots:
            share = (min(b, s0 + HH) - max(a, s0)) / HH
            if share <= 0:
                continue
            dates.add(key)
            heat += (h.get("extra") or 0.0) * share  # (other heating: heat already)
            if h.get("in") is not None and h.get("out") is not None:
                dts.append((h["in"] - h["out"], share))
                outs.append((h["out"], share))
                ins.append((h["in"], share))
                temps += share
        # the gas: what the readings say, at the boiler's efficiency for the half hours it went in
        gas_kwh = sum(st2["kwh"] for st2 in g)
        boiler = dhw = 0.0
        for st2 in g:
            for h, gk, dw in st2.get("parts") or []:
                eff = heat_loss.efficiency(h.get("flow") if h.get("flow") is not None else flow_fixed, efficiency_fixed)
                boiler += (gk - dw) * eff
                dhw += dw
        heat += boiler
        sun_kwh, sun_seen = 0.0, 0
        hours = (b - a) / 3600
        label = f"{_when(a, tz)} → {_when(b, tz)}"
        info = {"from": a, "to": b, "label": label, "from_date": _date(a, tz), "to_date": _date(b, tz),
                "gas_kwh": round(gas_kwh, 2), "heat_kwh": round(heat, 2), "dhw_kwh": round(dhw, 2) if dhw else None,
                "dhw_from": "set" if dhw else None, "hours": round(hours, 1),
                "readings": len(g) + 1}
        key = f"{int(a)}-{int(b)}"
        meta[key] = info
        why = None
        if any(st2.get("why") for st2 in g):
            why = next(st2["why"] for st2 in g if st2.get("why"))
        elif temps * HH < MIN_TEMP_SHARE * (b - a):
            why = "Temperatures missing for part of it"
        elif dates & skip:
            why = "Has a day you left out"
        elif (first and info["to_date"] < first) or (last and info["from_date"] > last):
            why = "Outside the days used"
        x = sum(v * w for v, w in dts) / sum(w for _, w in dts) if dts else None
        info["outside"] = round(sum(v * w for v, w in outs) / sum(w for _, w in outs), 2) if outs else None
        info["inside"] = round(sum(v * w for v, w in ins) / sum(w for _, w in ins), 2) if ins else None
        info["dt"] = None if x is None else round(x, 2)
        if why is None and x is not None and x < min_dt:
            why = f"ΔT under {min_dt:g} °C"
        if sun:
            for key2 in dates:
                d = days.get(key2) or {}
                if d.get("sun_kwh") is not None and d.get("covered"):
                    # (a day's sunshine, for the part of the day this stretch has)
                    day_share = sum(min(b, s0 + HH) - max(a, s0) for s0, k, _, _ in slots
                                    if k == key2 and min(b, s0 + HH) > max(a, s0)) / (HH * len(d.get("hh") or [1]))
                    sun_kwh += d["sun_kwh"] / d["covered"] * day_share
                    sun_seen += 1
        info["why"] = why
        if why is None and x is not None:
            days_long = hours / 24
            pts.append((key, x, heat / days_long, min(days_long, MAX_WEIGHT_DAYS),
                        (sun_kwh / days_long) if sun and sun_seen else None))
    return pts, meta


def _when(ts: float, tz) -> str:
    return datetime.datetime.fromtimestamp(ts, tz).strftime("%a %d %b %H:%M")


def _date(ts: float, tz) -> str:
    return datetime.datetime.fromtimestamp(ts, tz).date().isoformat()
