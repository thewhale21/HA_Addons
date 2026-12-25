"""Keeps the days and the result up to date: each complete day is summarised once from Home
Assistant's history (src/heat_loss.py) and kept in /data/days.json, so the add-on isn't
limited to the history Home Assistant keeps (10 days by default); today so far is summarised
again on every refresh and joins the fit as a part-day. Changing the sensors, floors
or flow temperature summarises again the days Home Assistant still has the history for."""
from __future__ import annotations

import datetime
import json
import logging
import os
import time
from typing import Optional
from zoneinfo import ZoneInfo

from src import heat_loss, meter

logger = logging.getLogger(__name__)

HISTORY_DAYS = 10  # how far back to look in Home Assistant's history (its recorder's default)
RETRY_DAYS = 3  # an incomplete day is tried again for this long (e.g. a reading came late)
KEEP_HALF_HOURS_DAYS = 45  # days keep their half hours this long (for the day chart), then just the totals
KEEP_DAYS = 800
CALC_VERSION = 3  # days read by an older way of working them out are read again (3: part-days weigh into the fit)
BEFORE_S = 6 * 3600  # history from this long before the day: the last readings before midnight
USUAL_MIN_DAYS = 3  # days with the hot water known before it's taken as the usual for the others
GAS_AFTER_S = 48 * 3600  # ...and the gas's until this long after it: half hours that arrive late


def companion_gas(entity_id: Optional[str]) -> Optional[str]:
    """Octopus Energy's other accumulative gas sensor: the previous day's for the current day's.
    It has each whole day's half hours the next day, including any the current one missed."""
    if entity_id and entity_id.endswith("_current_accumulative_consumption_kwh"):
        return entity_id[: -len("_current_accumulative_consumption_kwh")] + "_previous_accumulative_consumption_kwh"
    return None


def companions(ids: list[str], kinds: tuple = ("heating_power", "temperature", "humidity")) -> list[str]:
    """Tado X's other sensors of the same rooms: they change more often than its Heating, so they show how often
    the integration looks. (One that doesn't exist, or is something else's, is no harm: no regular beat.)"""
    rooms = [x[len("binary_sensor."):-len("_heating")] for x in ids if x.startswith("binary_sensor.") and x.endswith("_heating")]
    return [f"sensor.{r}_{k}" for r in rooms for k in kinds]


class Calculator:
    def __init__(self, data_dir: Optional[str], settings) -> None:
        self._path = os.path.join(data_dir, "days.json") if data_dir else None
        self.settings = settings  # src.calc_settings.CalcSettings
        self.readings = meter.Readings(data_dir)  # your own meter readings (Settings › Gas: meter readings)
        self.view: dict[str, dict] = {}  # the days as shown: with meter readings, their gas shared out
        self.shared: list[dict] = []  # ...and the stretches between the readings
        self._gas: dict = {}
        self.days: dict[str, dict] = self._load()
        self.result: dict = {}
        # The sensors changed: summarise the days again. Also days read before 0.1.3, when the
        # gas was only taken from the readings (not each half hour's own figure)
        self.redo = any(d.get("calc", 0) < CALC_VERSION for d in self.days.values())
        self.tz = None
        self.last_run: Optional[float] = None
        self.error: Optional[str] = None
        self.refit()

    # --- what it reads -------------------------------------------------------------

    def entities(self, picked: dict) -> dict:
        """{"gas", "outside", "flow" (None when fixed), "floors": [(entity, area, name)]}."""
        s = self.settings.data
        manual = s.get("gas_source") == "manual"
        return {
            "gas": None if manual else (picked.get("gas") or None),
            "manual": manual,
            "sun": s.get("sun_entity") or None,
            "heating": list(s.get("heating_on") or []),
            "outside": picked.get("outside") or None,
            "flow": (picked.get("flow") or None) if s["flow_mode"] == "sensor" else None,
            "floors": [(f["entity"], f.get("area"), f["name"]) for f in s["floors"] if f.get("entity")],
            "extra": [(x["entity"], x["cop"], x["name"]) for x in s.get("extra_heat", []) if x.get("entity")],
        }

    def missing(self, picked: dict) -> list[str]:
        e = self.entities(picked)
        out = []
        if not e["gas"] and not e["manual"]:
            out.append("the gas sensor")
        if not e["outside"]:
            out.append("the outside temperature")
        if not e["floors"]:
            out.append("an inside thermostat")
        if self.settings.data["flow_mode"] == "sensor" and not e["flow"]:
            out.append("the flow temperature sensor")
        return out

    # --- updating ------------------------------------------------------------------

    async def update(self, link, picked: dict, today: Optional[datetime.date] = None,
                     now: Optional[float] = None) -> int:
        """Summarise the days still to do from Home Assistant's history. Returns how many.
        `now` (s since the epoch) is where today has got to: today joins the days as a part-day.
        Future days (when can they be? a clock that was wrong) are left alone."""
        if self.missing(picked):
            self.refit()
            return 0
        if self.tz is None:
            config = await link.query({"type": "get_config"})
            self.tz = ZoneInfo((config or {}).get("time_zone") or "UTC")
        now = time.time() if now is None else now
        today = today or datetime.datetime.fromtimestamp(now, self.tz).date()
        redo, self.redo = self.redo, False
        done = 0
        for back in range(HISTORY_DAYS, -1, -1):
            day = today - datetime.timedelta(days=back)
            key = day.isoformat()
            have = self.days.get(key)
            if have and not redo and back != 0 and (have.get("complete") or back > RETRY_DAYS):
                continue
            summary = await self._summarise(link, picked, day, now)
            if summary is None:
                continue
            if summary.get("why_data") == "No gas readings" and not have:
                continue  # before the history starts (or the meter wasn't there yet)
            summary["calc"] = CALC_VERSION
            if summary != have:
                self.days[key] = summary
                done += 1
        trimmed = self._trim(today)
        if done or trimmed:
            self._save()
        self.refit()
        self.last_run, self.error = time.time(), None
        return done

    async def _summarise(self, link, picked: dict, day: datetime.date, now: float) -> Optional[dict]:
        e = self.entities(picked)
        start, end = heat_loss.day_bounds(day, self.tz)
        if start > now:
            return None  # not arrived yet
        ids = [e["outside"]] + ([e["flow"]] if e["flow"] else []) + [f[0] for f in e["floors"]] + [x[0] for x in e["extra"]] \
            + ([e["sun"]] if e["sun"] else []) + e["heating"] + companions(e["heating"])
        rows = await link.history(sorted(set(ids)), start - BEFORE_S, min(end + 60, now))
        if e["manual"]:
            gas_ids, gas_rows = [], {}
        else:
            gas_ids = [e["gas"]] + ([companion_gas(e["gas"])] if companion_gas(e["gas"]) else [])
            gas_rows = await link.history(gas_ids, start - BEFORE_S, min(end + GAS_AFTER_S, now))
        charges = {}
        for entity in reversed(gas_ids):  # the sensor picked wins where both have a half hour
            charges.update(heat_loss.gas_charges(gas_rows.get(entity, [])))
        temp = lambda entity: heat_loss.series(rows.get(entity, []), heat_loss.temperature_attribute(entity),  # noqa: E731
                                               gaps=True)
        s = self.settings.data
        on, calling, calling_from, gap = self._heating(rows, e, start, min(end, now))
        summary = heat_loss.summarise_day(
            day, self.tz,
            gas=[] if e["manual"] else heat_loss.series([r for r in gas_rows.get(e["gas"], []) if heat_loss.parse_ts(r.get("last_changed")) is None
                                  or heat_loss.parse_ts(r.get("last_changed")) <= min(end + 3600, now)]),
            charges=charges,
            outside=temp(e["outside"]),
            floors=[(temp(entity), area, name) for entity, area, name in e["floors"]],
            flow=temp(e["flow"]) if e["flow"] else None,
            flow_fixed=s["flow_fixed"], efficiency_fixed=s["efficiency"],
            hot_water=s["hot_water"], hot_water_kwh=s["hot_water_kwh"],
            calling=calling, calling_from=calling_from, on=on,
            extra=[(heat_loss.energy_series(rows.get(entity, [])), cop, name) for entity, cop, name in e["extra"]],
            now=now, gas_source="manual" if e["manual"] else "sensor", sun=self._sun(rows.get(e["sun"], [])) if e["sun"] else None)
        summary["heating_gap_min"] = round(gap / 60) if gap else None
        return summary

    def _heating(self, rows: dict, e: dict, start: float, end: float) -> tuple:
        """(when the heating was on, what to tell hot water by, where that's from, how long the sensors go between
        updates when it's long). The sensors that report it, while they cover the day (they may be new); else the
        floors' thermostats. When the sensors are slow, thermostats that only show whether they'd want heat but are
        up to date (e.g. the same ones through Matter) say when it changed in between."""
        thermostats = [entity for entity, _, _ in e["floors"] if entity.startswith("climate.")]
        how = {x: heat_loss.calling_from(rows.get(x, [])) for x in [*thermostats, *e["heating"]] if x.startswith("climate.")}
        said_ids = [x for x in e["heating"] if how.get(x, "reported") == "reported"]
        said = [p for p in (heat_loss.on_series(x, rows.get(x, [])) for x in said_ids) if p]
        climates = list(dict.fromkeys([*thermostats, *(x for x in e["heating"] if x.startswith("climate."))]))
        if not said or heat_loss.known_share(said, start, end) < 0.8:
            return [], [heat_loss.heating_series(rows.get(x, [])) for x in climates], self._calling_from(rows, climates), None
        said_beat, gap = said, None
        for kinds in ((), ("heating_power",), ("heating_power", "temperature", "humidity")):
            # (its other sensors change more often than its Heating: they show when it looks)
            said_beat = said + [p for p in (heat_loss.series(rows.get(x, [])) for x in companions(said_ids, kinds)) if p]
            gap = heat_loss.update_gap(said_beat, start, end)
            if gap:
                break
        looked = heat_loss.looks(said_beat, start, end)
        if gap is None and 0 < len(looked) <= heat_loss.SLOW_MIN:  # (too few changes to tell: as on the last day it could)
            known = [d["heating_gap_min"] for _, d in sorted(self.days.items()) if d.get("heating_gap_min")]
            gap = known[-1] * 60 if known else None
        if gap is None:
            return said, said, "sensors", None
        worked_out = [rows.get(x, []) for x in climates if how.get(x) == "worked out"]
        live = [heat_loss.heating_series(r, 0.0) for r in worked_out]
        on = [heat_loss.between_looks(said, live, [heat_loss.heating_series(r) for r in worked_out],
                                      looked, gap, start, end)]
        on += [heat_loss.heating_series(rows.get(x, [])) for x in climates if how.get(x) == "reported" and x not in said_ids]
        return on, on, "sensors and thermostats" if live else "sensors", gap

    @staticmethod
    def _sun(rows: list) -> Optional[tuple]:
        """A sunshine sensor's history: (points, "irradiance") for W/m², else (kWh, "energy")."""
        units = {str((r.get("attributes") or {}).get("unit_of_measurement") or "").strip().lower() for r in rows}
        if any(u in ("w/m²", "w/m2") for u in units):
            return heat_loss.series(rows, gaps=True), "irradiance"
        return heat_loss.energy_series(rows), "energy"

    @staticmethod
    def _calling_from(rows: dict, climates: list) -> Optional[str]:
        found = {heat_loss.calling_from(rows.get(x, [])) for x in climates}
        return "reported" if "reported" in found else "worked out" if "worked out" in found else None

    def _share(self) -> None:
        """With meter readings: each stretch's gas shared out over its half hours (self.view);
        else the days as they are."""
        s = self.settings.data
        if s.get("gas_source") != "manual":
            self.view, self.shared = self._usual(), []
            return
        tz = self.tz or ZoneInfo("UTC")
        gas, self.shared = meter.share_out(self.days, self.readings.items, tz, unit=s["meter_unit"], cv=s["calorific_value"],
                                           hot_water=s["hot_water"], hot_water_kwh=s["hot_water_kwh"])
        self._gas = gas
        self.view = meter.apply(self.days, gas, flow_fixed=s["flow_fixed"] if s["flow_mode"] == "fixed" else None,
                                efficiency_fixed=s["efficiency"], hot_water=s["hot_water"])

    def _usual(self) -> dict:
        """The days, with the hot water taken out of all of them alike: once a few have it by the heating sensors,
        the ones from before those have the usual day's (heat_loss.usual_hot_water)."""
        s = self.settings.data
        if s["hot_water"] != "auto" or not s.get("heating_on"):
            return self.days
        sure = [d["dhw_kwh"] for d in self.days.values() if d.get("complete") and str(d.get("calling_from")).startswith("sensors")]
        if len(sure) < USUAL_MIN_DAYS:
            return self.days
        usual = sum(sure) / len(sure)
        return {k: d if str(d.get("calling_from")).startswith("sensors") else heat_loss.usual_hot_water(d, usual) for k, d in self.days.items()}

    def refit(self) -> dict:
        s = self.settings.data
        self._share()
        recent = self.recent_days()
        kw = dict(min_dt=s["min_dt"], excluded=s["excluded"], design_in=s["design_in"],
                  design_out=s["design_out"], area_m2=self.settings.area, sun=bool(s.get("sun_entity")))
        if s.get("gas_source") == "manual":
            first, last = self.period_bounds()
            pts, meta = meter.fit_points(self.view, self._gas, self.shared, self.tz or ZoneInfo("UTC"), min_dt=s["min_dt"],
                                         excluded=s["excluded"], first=first, last=last,
                                         flow_fixed=s["flow_fixed"] if s["flow_mode"] == "fixed" else None,
                                         efficiency_fixed=s["efficiency"], sun=kw["sun"])
            self.result = heat_loss.results(recent, points=pts, meta=meta, **kw)
            used = {k for k in self.result.get("used") or []}
            # (the days the stretches used cover: for the efficiency and the Days tab)
            self.result["used_stretches"] = sorted(used)
            self.result["used"] = sorted({d for k in used for d in _dates(meta[k]["from_date"], meta[k]["to_date"])})
        else:
            self.result = heat_loss.results(recent, **kw)
        first, last = self.period_bounds()
        self.result["period"] = {"mode": s["period"], "window_days": s["window_days"], "from": first, "to": last,
                                 "days_in": len(recent)}
        return self.result

    def period_bounds(self) -> tuple[Optional[str], Optional[str]]:
        """The first and last day the fit may use (YYYY-MM-DD; None: open): the last
        window_days (up to the latest day that can be fitted), every day, or the dates set."""
        s = self.settings.data
        if s["period"] == "all":
            return None, None
        if s["period"] == "range":
            return s["date_from"], s["date_to"]
        days = self.view or self.days
        keys = sorted(days)
        if not keys:
            return None, None
        # A day only just started (today before there's enough of it) shouldn't shift the window
        usable = [k for k in keys if days[k].get("complete") or days[k].get("fit_heat_kwh") is not None
                  or (days[k].get("manual") and days[k].get("readings_cover"))]
        last = datetime.date.fromisoformat((usable or keys)[-1])
        return (last - datetime.timedelta(days=s["window_days"] - 1)).isoformat(), last.isoformat()

    def recent_days(self) -> list[dict]:
        """The days in the period, oldest first."""
        first, last = self.period_bounds()
        days = self.view or self.days
        return [days[k] for k in sorted(days)
                if (first is None or k >= first) and (last is None or k <= last)]

    def day_list(self) -> list[dict]:
        """Every day without its half hours (for the page), newest first."""
        days = self.view or self.days
        return [{k: v for k, v in days[key].items() if k != "hh"} for key in sorted(days, reverse=True)]

    def day(self, key: str) -> Optional[dict]:
        """A day with its half hours (with meter readings: the gas shared out)."""
        return (self.view or self.days).get(key)

    def reading_list(self) -> dict:
        """Your meter readings, newest first, and the stretches between them (for the page)."""
        s = self.settings.data
        return {"readings": list(reversed(self.readings.items)), "unit": s["meter_unit"], "cv": s["calorific_value"],
                "stretches": [{k: v for k, v in st.items() if k != "parts"} for st in reversed(self.shared)],
                "fit": [x for x in self.result.get("stretches") or []]}

    def forget(self) -> None:
        """Start again (e.g. a new gas meter): forget every day."""
        self.days = {}
        self.redo = True
        self._save()
        self.refit()

    def _trim(self, today: datetime.date) -> bool:
        """Forget very old days, and old days' half hours. True when anything went."""
        hh_from = (today - datetime.timedelta(days=KEEP_HALF_HOURS_DAYS)).isoformat()
        changed = False
        for key in sorted(self.days)[:-KEEP_DAYS]:
            del self.days[key]
            changed = True
        for key, day in self.days.items():
            if key < hh_from and "hh" in day:
                day.pop("hh", None)
                changed = True
        return changed

    # --- saving --------------------------------------------------------------------

    def _load(self) -> dict:
        if not self._path:
            return {}
        for path in (self._path, self._path + ".bak"):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                continue
            except Exception:
                logger.warning("Days %s are unreadable", path)
        return {}

    def _save(self) -> None:
        if not self._path:
            return
        try:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.days, f, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self._path):
                os.replace(self._path, self._path + ".bak")
            os.replace(tmp, self._path)
        except Exception:
            logger.warning("Could not save the days", exc_info=True)


def _dates(first: str, last: str) -> list[str]:
    a, b = datetime.date.fromisoformat(first), datetime.date.fromisoformat(last)
    return [(a + datetime.timedelta(days=n)).isoformat() for n in range((b - a).days + 1)]
