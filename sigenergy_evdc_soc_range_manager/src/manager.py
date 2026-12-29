"""Reads Home Assistant's entities, asks src/controller.py what to do and
presses the charger's Start or Stop button.

Kept apart from the Home Assistant link so it can be tested with plain
dictionaries: `states` is entity_id -> {"state", "attributes",
"last_changed"}, `entities` is the Settings tab's picks (key -> entity_id)
and `press` / `notify` are coroutines supplied by src/__main__.py.
"""
from __future__ import annotations

import datetime
import json
import logging
import math
import os
import time
from collections import deque
from dataclasses import replace
from typing import Awaitable, Callable, Optional

from src.controller import (CHARGE_STOP_RULES, FULL_PCT, FULL_RETRY_S, RULES, Decision, Inputs, bound_limits, decide,
                            house_need, house_needs_power, soc_place)
from src.flow import flows, house_load
from src.ha_entities import PREFIX
from src.rates import battery_rates
from src.schedule import describe, only_of
from src.stats import Sample

logger = logging.getLogger(__name__)

LOG_SIZE = 500  # the history on the Schedule tab
FULL_HOLD_S = 60  # at 100% and wanted this long before the car-full action's run
FULL_RUNS = 6  # ...and at most this many times until the SoC drops or the car's unplugged
FULL_AFTER_S = 600  # after it, a car whose SoC isn't reported is tried this soon
UNANSWERED_LIMIT = 3  # presses of the same button in a row without a response: then only every unanswered_wait_s
UNKNOWN = ("unknown", "unavailable", "none", "")
SOC_TREND_S = 1800  # the SoC's direction is worked out over this long (logging only)
SOC_TREND_MIN_S = 300  # ...and needs readings at least this far apart
SOC_SAMPLES_KEEP_S = 7200
RATE_SMOOTH_S = 60  # the car's rate for the time to full / empty is averaged over about this long
NO_READING_HOLD_S = 300  # the charger's sensor unavailable: everything's kept as it was for this long
LIMITS_SETTLE_S = 30  # a power limit's reading isn't gone by this soon after it's set
RAISE_RETRY_S = 60  # ...and one that couldn't be set is tried again after this
MIN_RATE_KW = 0.05  # slower than this isn't going anywhere: no time to full or empty
QUIET_RULES = ("press_gap",)  # decisions not logged when they change (they're about a press just made)

# Lists the Settings tab can change (Advanced); matched without regard to case
LIST_DEFAULTS = {
    # The charger's running states (sensor.sigen_inverter_dc_charger_running_state)
    # (not Alarm or Fault: those are an alarm, whether or not a car's plugged in)
    "plugged_states": ["Occupied", "Ended", "Preparing Comm", "Preparing Insulation",
                       "Charging", "Discharging"],
    "active_states": ["Charging", "Discharging", "Preparing Insulation", "Preparing Comm"],
    "charging_states": ["Charging"],
    "discharging_states": ["Discharging"],
    # ...and that mean the charger has a fault
    "alarm_states": ["Alarm", "#Alarm", "Fault"],
    # The V2X mode entity's state(s) that mean "manage the charger"
    "mode_states": ["V2X", "on"],
    # ...that count for the energy and battery rate sensors (as the V2X template sensors did)
    "energy_mode_states": ["V2X", "Solar Surplus", "on"],
    # ...that mean fast charging (the battery rate sensor's top rate)
    "fast_mode_states": ["Fast Charging"],
    # EMS modes in which exporting isn't spare power (the plant is being told to discharge)
    "blocked_ems_modes": ["Command Discharging (PV First)", "Command Discharging (ESS First)"],
}


def _float(st: Optional[dict]) -> Optional[float]:
    if not st:
        return None
    try:
        value = float(st.get("state"))
    except (TypeError, ValueError):
        return None
    return value if value == value else None  # not NaN


_SIDES = {"charge": "charging power", "discharge": "discharging power"}


def power_kw(st: Optional[dict]) -> Optional[float]:
    """A power sensor's reading in kW (W and MW converted)."""
    value = _float(st)
    if value is None:
        return None
    unit = ((st.get("attributes") or {}).get("unit_of_measurement") or "kW").strip()
    return value / 1000 if unit == "W" else value * 1000 if unit == "MW" else value


def energy_kwh(st: Optional[dict], unit: Optional[str] = None) -> Optional[float]:
    """An energy sensor's reading in kWh (Wh and MWh converted)."""
    value = _float(st)
    if value is None:
        return None
    unit = (unit or ((st or {}).get("attributes") or {}).get("unit_of_measurement") or "kWh").strip()
    return value / 1000 if unit == "Wh" else value * 1000 if unit == "MWh" else value


def price_gbp(st: Optional[dict]) -> Optional[float]:
    """A rate sensor's price in £/kWh (p/kWh converted)."""
    value = _float(st)
    if value is None:
        return None
    unit = (((st or {}).get("attributes") or {}).get("unit_of_measurement") or "").lower()
    return value / 100 if unit.startswith("p") or "pence" in unit else value


def _text(st: Optional[dict]) -> Optional[str]:
    value = (st or {}).get("state")
    return None if value is None or str(value).lower() in UNKNOWN else str(value)


# Settings › Advanced › Charging mode names: the charging mode entity's states read as the add-on's own names,
# so the checks, the Overview, the rate sensors and the "<mode> Plugged In" binary sensors work as with the
# add-on's helper (and keep their entity IDs). It starts with the mySigen integration's DC charging mode: its
# select shows these labels, its "Current DC charging mode" sensor the keys. [[the entity's state, the name], ...]
MODE_NAMES_DEFAULT = [
    ["Charge and let the car supply power (V2X)", "V2X"], ["bidirectional", "V2X"],
    ["Charge on solar surplus only", "Solar Surplus"], ["solar_surplus", "Solar Surplus"],
    ["Charge now at full power", "Fast Charging"], ["fast_charging", "Fast Charging"],
]


def mode_name(value: Optional[str], names=None) -> Optional[str]:
    """A charging mode as the add-on names it (`names`: Settings › Advanced › Charging mode names; None: the
    defaults, MODE_NAMES_DEFAULT). Anything not in it is used as it is."""
    if value is None:
        return None
    pairs = MODE_NAMES_DEFAULT if names is None else names
    return next((name for state, name in pairs if _norm(state) == _norm(value)), value)


def _norm(value: str) -> str:
    """A state, to match: without regard to case, or to underscores, dashes or spaces between
    words (the Sigenergy integration's running state can come as "Preparing Comm" or as
    "preparing_comm")."""
    return " ".join(value.replace("_", " ").replace("-", " ").lower().split())


def _in(value: Optional[str], options) -> bool:
    return value is not None and _norm(value) in {_norm(o) for o in options}


# A device's "plugged in" entity counts as plugged in with one of these states (or a number above 0)
PLUGGED_WORDS = ("on", "true", "yes", "home", "plugged", "plugged in", "plugged_in", "connected", "charging",
                 "occupied", "running", "heating")


def plugged_now(st: Optional[dict]) -> bool:
    text = _text(st)
    if text is None:
        return False
    if _in(text, PLUGGED_WORDS):
        return True
    try:
        return float(text) > 0
    except ValueError:
        return False


def flow_devices(devices, states: dict) -> list:
    """The power flow card's devices to show now: with a power sensor, and plugged in (when
    there's an entity for it). Each {n, name, icon, kw}: n is its place in the settings, for its colour."""
    out = []
    for n, d in enumerate(devices or []):
        if not d.get("power") or (d.get("plugged") and not plugged_now(states.get(d["plugged"]))):
            continue
        kw = power_kw(states.get(d["power"]))
        out.append({"n": n, "name": d.get("name") or f"Device {n + 1}", "icon": d.get("icon") or "plug",
                    "kw": None if kw is None else round(max(0.0, kw), 3), "entity": d["power"]})
    return out


def combined_battery(energy: dict, home_soc: Optional[float], home_kwh: Optional[float]) -> dict:
    """The virtual battery (the car between its limits) and the home battery as one: how full
    the two are together (%), weighted by their size, and the kWh in each. The virtual battery
    only counts while it's in use (its window over 0.01 kWh); without the home battery's SoC and
    size, None."""
    if home_soc is None or not home_kwh or home_kwh <= 0:
        return {"pct": None}
    window = energy.get("window_kwh") or 0.0
    car_size = window if window > 0.01 else 0.0
    car_kwh = min(max(energy.get("available_kwh") or 0.0, 0.0), car_size) if car_size else 0.0
    home_stored = home_kwh * min(max(home_soc, 0.0), 100.0) / 100
    size = car_size + home_kwh
    return {"pct": round((car_kwh + home_stored) / size * 100, 1),
            "kwh": round(car_kwh + home_stored, 2), "max_kwh": round(size, 2),
            "home_kwh": round(home_stored, 2), "home_max_kwh": round(home_kwh, 2),
            "virtual_kwh": round(car_kwh, 2), "virtual_max_kwh": round(car_size, 2)}


def _pct_text(v: float) -> str:
    return f"{v:g}%"


def _iso(ts: Optional[float]) -> Optional[str]:
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Manager:
    def __init__(self, data_dir: Optional[str] = None, *,
                 press: Optional[Callable[[str], Awaitable[None]]] = None,
                 notify: Optional[Callable[[str, str], Awaitable[None]]] = None,
                 set_value: Optional[Callable[[str, float], Awaitable[None]]] = None) -> None:
        self._path = os.path.join(data_dir, "state.json") if data_dir else None
        self.press = press  # (entity_id) -> presses that button
        self.notify = notify  # (title, message) -> sends a notification
        self.set_value = set_value  # (entity_id, value) -> sets a number entity
        # Pause with the power limits (Settings): stopped by setting the charger's charging and
        # discharging limits to 0 instead of pressing Stop; resumed by putting them back
        self.paused_at: Optional[float] = None
        self.pause_power_since: Optional[float] = None  # still moving power while paused, since then
        self.pause_failed: Optional[str] = None  # why pausing didn't work last time (shown until a pause works)
        self._pause_blocked = False  # ...and Stop is used until the charger's stopped (the next stop tries again)
        self._restore = False  # the limits need putting back (paused, then unplugged or stopped)
        self.schedule = None  # src.schedule.Schedule: limits changed for a while
        self.was_discharging = False  # what the charger was doing while it last ran
        self.dropouts: list[float] = []  # times the car stopped discharging by itself, not yet collected
        self._scheduled: Optional[tuple] = None  # the schedule entries on at the last look
        self.alarm_since: Optional[float] = None  # the charger has reported an alarm since then
        self.alarms: list[str] = []  # alarm messages not yet sent as notifications
        self.soc: Optional[float] = None  # the car's last known SoC
        self.soc_at: Optional[float] = None  # ...when it was read
        self.soc_before_plug_in = False  # ...and it's from before the car was last plugged in
        self.active: Optional[bool] = None
        self.active_since: Optional[float] = None
        self.plugged: Optional[bool] = None
        self.export_since: Optional[float] = None
        self.charging_since: Optional[float] = None  # the charger has been charging since then
        self.charge_stopped_at: Optional[float] = None  # stopped for charging above the high limit then
        self.full_runs: list = []  # when the car-full action was run, since it's been at 100%
        self._full_since: Optional[float] = None  # (wanted since)
        self.run_action = None  # async (entity ID, on): src/__main__.py
        self.full_tried_at: Optional[float] = None  # started with the car at 100% (see controller.FULL_RETRY_S)
        self.unanswered = 0  # presses of the same button in a row that the charger didn't respond to
        self.last_press_at: Optional[float] = None
        self.last_press: Optional[dict] = None  # its log entry: what was pressed, and whether it worked
        self.presses_today = 0
        self.day: Optional[str] = None
        self.log: deque = deque(maxlen=LOG_SIZE)
        self.soc_samples: deque = deque()  # (time, SoC) readings, for the direction it's going in the log
        self._logged_rule: Optional[str] = None  # the last decision written to the log
        self.inputs: Optional[Inputs] = None
        self.decision: Optional[Decision] = None
        self.readings: dict = {}
        self.no_reading_since: Optional[float] = None  # the running state has had no reading since then
        self.limits_before: Optional[list] = None  # the power limits before a pause, to put back [charge, discharge]
        self._limit_now: list = [None, None]  # ...and what they read now
        # Raised power limits (Settings › Battery rates): side -> {"before", "to"} kW, while raised
        self.raised: dict = {}
        self.raise_problem: Optional[str] = None  # why one couldn't be raised or put back
        self._raise_left: set = set()  # sides changed by something else while raised: left until it's over
        self._raise_wait = 0.0  # not tried again before this
        self._limits_set_at: Optional[float] = None  # when this add-on last set a power limit
        self._rate: Optional[tuple] = None  # (direction, smoothed kW, time) while it charges or discharges
        self._load()

    # --- saved between restarts ------------------------------------------------

    def _load(self) -> None:
        if not self._path:
            return
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
            self.soc, self.soc_at = data.get("soc"), data.get("soc_at")
            self.soc_before_plug_in = bool(data.get("soc_before_plug_in"))
            self.log.extend(data.get("log") or [])
            self.presses_today, self.day = int(data.get("presses_today") or 0), data.get("day")
            before = data.get("limits_before")
            self.limits_before = before if isinstance(before, list) and len(before) == 2 else None
            self.raised = {k: v for k, v in (data.get("raised") or {}).items()
                           if k in ("charge", "discharge") and v["before"] > 0 and v["to"] > 0}
            runs = data.get("full_runs")
            self.full_runs = [t for t in runs if isinstance(t, (int, float))] if isinstance(runs, list) else []
            self.paused_at = data.get("paused_at")  # (still paused over a restart: the limits are still 0)
        except FileNotFoundError:
            pass
        except Exception:
            logger.warning("Saved state %s is unreadable: starting afresh", self._path)

    def _save(self) -> None:
        if not self._path:
            return
        try:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"soc": self.soc, "soc_at": self.soc_at, "soc_before_plug_in": self.soc_before_plug_in,
                           "presses_today": self.presses_today, "day": self.day, "log": list(self.log),
                           "paused_at": self.paused_at, "limits_before": self.limits_before,
                           "raised": self.raised, "full_runs": self.full_runs}, f)
            os.replace(tmp, self._path)
        except Exception:
            logger.warning("Could not save the state", exc_info=True)

    # --- reading Home Assistant ---------------------------------------------------

    def observe(self, states: dict, entities: dict, settings: dict, now: float) -> Inputs:
        """Turn the entities' states into the controller's inputs, keeping track of
        what needs remembering (last known SoC, when the charger stopped...)."""
        lists = {k: settings.get(k) or v for k, v in LIST_DEFAULTS.items()}
        get = lambda key: states.get(entities.get(key) or "")  # noqa: E731

        running_st = get("running_state")
        running = _text(running_st)
        self._limit_now = [_float(get("charge_limit")), _float(get("discharge_limit"))]
        if running is None:
            return self._no_reading(now)
        if self.no_reading_since is not None:
            gone = now - self.no_reading_since
            self.no_reading_since = None
            logger.info("The charger's sensor is back after %d s (%s)", round(gone), running)
            if gone > NO_READING_HOLD_S:  # too long to say what happened meanwhile: as a first look
                self.active = self.plugged = None
                self.was_discharging = False
        plugged = _in(running, lists["plugged_states"])
        active = _in(running, lists["active_states"])
        discharging = _in(running, lists["discharging_states"])
        charging = _in(running, lists["charging_states"])
        alarm = _in(running, lists["alarm_states"])
        if alarm != bool(self.alarm_since) and self.active is not None:
            self._alarm_changed(alarm, running, now)
        elif alarm and not self.alarm_since:
            self.alarm_since = now

        if self.active is None:  # first look: when did the running state last change?
            changed = (running_st or {}).get("last_changed")
            self.active_since = changed if isinstance(changed, (int, float)) else now
        elif active != self.active:
            self.unanswered = 0  # it responded (or something else changed it)
            # When it changed, by Home Assistant's clock (we may only look a few seconds later)
            changed = (running_st or {}).get("last_changed")
            self.active_since = changed if isinstance(changed, (int, float)) and now - 120 <= changed <= now else now
            logger.info("Charger %s (%s)", "running" if active else "stopped", running or "unknown")
            if active and plugged and not self._ours("start", now):
                self._elsewhere("start", now)
            elif not active and plugged and not alarm and not self._ours("stop", now):  # an alarm is noted as one
                if self.was_discharging:
                    self._dropout(now)
                else:
                    self._elsewhere("stop", now)
        # A pause that didn't stop it: once the charger's stopped (or the car's unplugged), the next
        # stop tries pausing again
        if self._pause_blocked and (not plugged or not active):
            self._pause_blocked = False
            logger.info("Pause with the power limits: the charger's stopped; the next stop tries pausing again")
        # Paused with the power limits: the charger still reads Charging or Discharging at 0 W
        if self.paused_at is not None and (not plugged or not active or alarm):
            logger.info("Pause over: %s; the power limits go back", "the car was unplugged" if not plugged
                        else "the charger reports an alarm" if alarm else "the charger stopped")
            self.paused_at, self.pause_power_since, self._restore = None, None, True
            self._save()
        self.active = active
        if self.paused_at is not None:
            active, discharging, charging, self.was_discharging = False, False, False, False  # (not a dropout if it ends)
        self._problem_over(active, plugged)
        if active:
            self.was_discharging = discharging
        if active and not discharging and charging:
            self.charging_since = self.charging_since or now
        else:
            self.charging_since = None

        if plugged and self.plugged is False:
            self.soc_before_plug_in = self.soc is not None  # until a new reading arrives
            logger.info("Car plugged in")
        elif not plugged and self.plugged:
            logger.info("Car unplugged")
        self.plugged = plugged

        soc = _float(get("vehicle_soc"))
        if soc is not None and 0 < soc <= 100:
            if soc != self.soc or self.soc_before_plug_in:
                previous = None if self.soc_before_plug_in else self.soc
                self.soc, self.soc_at, self.soc_before_plug_in = soc, now, False
                self._save()
                self._soc_sample(now, soc)
                if previous is not None:
                    logger.info("Car SoC %s → %s (%s; charger %s)", _pct_text(previous), _pct_text(soc),
                                self.soc_trend_text(now), (running or "unknown").lower())
            else:
                self.soc_at = now
                self._soc_sample(now, soc)

        base_high, base_low = _float(get("soc_high")), _float(get("soc_low"))
        high, low, scheduled = base_high, base_low, []
        if self.schedule is not None:
            local = datetime.datetime.fromtimestamp(now)
            self.schedule.tidy(local)
            high, low, scheduled = self.schedule.apply(base_high, base_low, local)
        high, low = bound_limits(high, low)  # never below 20% or above 99%
        self._limits_changed(scheduled, high, low, now)

        mode_st = get("v2x_mode")
        names = settings.get("mode_names")
        mode = mode_name(_text(mode_st), names)
        mode_on = None if mode is None else _in(mode, lists["mode_states"])

        export = power_kw(get("export_power"))
        level = float(settings.get("export_kw", 0.5))
        if export is not None and export > level:
            self.export_since = self.export_since or now
        else:
            self.export_since = None

        signal_st = get("charge_signal")
        signal = None if not entities.get("charge_signal") else _in(_text(signal_st), ("on", "true", "charging"))
        ems = _text(get("ems_mode"))

        paused = self.paused_at is not None
        self.inputs = Inputs(
            plugged_in=plugged, mode_on=mode_on, running_state=running, active=active, discharging=discharging,
            alarm=alarm, charging=active and not discharging and charging,
            # (paused: as if stopped long ago, so it resumes as soon as it's wanted)
            inactive_for=None if active
            else max(float(settings.get("restart_wait_s", 180)), now - self.paused_at) if paused
            else max(0.0, now - (now if self.active_since is None else self.active_since)),
            soc=self.soc, high=high, low=low,
            battery_kw=power_kw(get("battery_power")), grid_kw=power_kw(get("grid_power")),
            export_kw=export, export_held_s=0.0 if self.export_since is None else now - self.export_since,
            ems_mode=ems, charge_signal=signal, ems_blocked=_in(ems, lists["blocked_ems_modes"]),
            charging_for=None if self.charging_since is None or paused else now - self.charging_since,
            charge_stopped_ago=None if self.charge_stopped_at is None else now - self.charge_stopped_at,
            only=only_of(scheduled),
            full_try_in=self._full_try_in(soc, now),
        )
        # The house stopped needing power (e.g. exporting): the next time it does, the car may be
        # started for it again, even above the high limit
        if self.charge_stopped_at is not None and not house_needs_power(self.inputs, settings):
            self.charge_stopped_at = None
            self.inputs = replace(self.inputs, charge_stopped_ago=None)
        self.readings = {
            "base_high": base_high, "base_low": base_low,
            "scheduled": [{"id": e["id"], "kind": e["kind"], "high": e["high"], "low": e["low"], "until": e["until"],
                           "label": e.get("label") or "", "only": e.get("only")} for e in scheduled],
            "only": only_of(scheduled),
            "capacity_kwh": _float(get("capacity")), "capacity_entity": entities.get("capacity") or None, "mode": mode,
            "mode_entity": entities.get("v2x_mode") or None,  # (the Overview's Mode opens it, to change it)
            # Its options (a select's): a "<mode> Plugged In" binary sensor each (src/ha_entities.py)
            "mode_options": list(dict.fromkeys(mode_name(str(o), names) for o in ((mode_st or {}).get("attributes") or {}).get("options") or []
                                               if isinstance(o, str) and o.strip())),
            # (as the entity has them: Settings › Advanced shows which aren't given a name)
            "mode_raw": _text(mode_st),
            "mode_raw_options": [str(o) for o in ((mode_st or {}).get("attributes") or {}).get("options") or [] if isinstance(o, str) and o.strip()],
            "energy_mode": plugged and _in(mode, lists["energy_mode_states"]),
            "fast_mode": plugged and _in(mode, lists["fast_mode_states"]),
            "available_kw": power_kw(get("available_power")),
            "car_kw": power_kw(get("charger_power")),
            "home_measured_kw": power_kw(get("home_power")),
            "grid_v": _float(get("grid_voltage")),  # the power flow card's grid circle (phase A)
            "home_soc": _float(get("home_battery_soc")), "home_kwh": _float(get("home_battery_capacity")),
            "flow_devices": flow_devices(entities.get("flow_devices"), states),
            "flow_subtract": entities.get("flow_subtract", True) is not False,
        }
        # The power flow card's own sensors for solar, the grid and the home battery, when picked
        for key, entity_key in (("flow_grid_kw", "flow_grid_power"), ("flow_battery_kw", "flow_battery_power"),
                                ("flow_home_kw", "flow_home_power"), ("flow_car_kw", "flow_car_power")):
            if entities.get(entity_key):
                self.readings[key] = power_kw(get(entity_key))
        # Your solar (the whole array, or each string): the ones that report added together
        self.readings["pv_strings"] = solar_parts(get, entities)
        self.readings["pv_kw"] = solar_kw(self.readings["pv_strings"])
        self._settings = settings
        self._entities = entities  # (the power flow's entities, to open each reading's)
        self._track_rate(now)
        return self.inputs

    def _last_action(self) -> Optional[dict]:
        """The last start or stop in the history (kept over a restart)."""
        return next((x for x in reversed(self.log) if x.get("action") in ("start", "stop")), None)

    def _problem_over(self, active: bool, plugged: bool, full: bool = False) -> None:
        """A start or stop that didn't work stays a problem until the charger's doing what was asked (whatever got
        it there), the car's unplugged, or it's at 100%, where it can't start. The history keeps what happened."""
        last = self._last_action()
        if last and last.get("error") and not last.get("resolved") \
                and (not plugged or full or active == (last["action"] == "start")):
            last["resolved"] = True
            self.unanswered = 0
            self._save()

    def _full_try_in(self, reading: Optional[float], now: float) -> Optional[float]:
        """The car's at 100%, where the charger can't start: how long until it's tried anyway (`reading`: the SoC
        as reported now). None: not at 100%, or that's from before it was plugged in, or it's only paused."""
        if self.soc is None or self.soc < FULL_PCT or self.soc_before_plug_in or self.paused_at is not None:
            self.full_tried_at = None
            return None
        if reading is not None and reading >= FULL_PCT:
            return float("inf")
        if self.full_tried_at is None:
            self.full_tried_at = self.soc_at if self.soc_at is not None else now  # (it was at 100% when last read)
        return max(0.0, FULL_RETRY_S - (now - self.full_tried_at))

    def _no_reading(self, now: float) -> Optional[Inputs]:
        """The running state is unavailable or unknown (e.g. the integration reloading): nobody's
        unplugged anything. What was last read stays (so Predbat still sees the battery) for
        NO_READING_HOLD_S; after that the car's taken as not there, but nothing's noted as having
        started, stopped or been unplugged, and a pause isn't ended."""
        if self.no_reading_since is None:
            self.no_reading_since = now
            if self.inputs is not None:
                logger.info("No reading from the charger's running state: keeping everything as it was for now")
        if self.inputs is not None and now - self.no_reading_since > NO_READING_HOLD_S and self.inputs.running_state is not None:
            self.inputs = replace(self.inputs, plugged_in=False, running_state=None, active=False, discharging=False,
                                  charging=False, alarm=False, inactive_for=None, charging_for=None)
            self.readings = {**self.readings, "energy_mode": False, "fast_mode": False}
            self._rate = None
        return self.inputs

    def _track_rate(self, now: float) -> None:
        """The car's charge or discharge rate, smoothed: following the house it moves every few
        seconds, and the time to full or empty would jump about with it."""
        i, kw = self.inputs, self.readings.get("car_kw")
        direction = _direction(i.active, i.discharging, i.charging)
        if direction not in ("charge", "discharge") or kw is None:
            self._rate = None
            return
        kw = abs(kw)
        if self._rate is None or self._rate[0] != direction:
            self._rate = (direction, kw, now)
            return
        _, was, at = self._rate
        self._rate = (direction, was + (kw - was) * (1 - math.exp(-max(0.0, now - at) / RATE_SMOOTH_S)), now)

    # --- logging what it sees ------------------------------------------------------

    def _soc_sample(self, now: float, soc: float) -> None:
        """Keep a reading for the SoC's direction: when it changes, and every few minutes anyway."""
        last = self.soc_samples[-1] if self.soc_samples else None
        if last is None or last[1] != soc or now - last[0] >= SOC_TREND_MIN_S:
            self.soc_samples.append((now, soc))
        while self.soc_samples and self.soc_samples[0][0] < now - SOC_SAMPLES_KEEP_S:
            self.soc_samples.popleft()

    def soc_trend(self, now: float) -> Optional[float]:
        """How fast the car's SoC is changing, %/h, over the last SOC_TREND_S (None: too few readings)."""
        if not self.soc_samples:
            return None
        start = None
        for ts, soc in self.soc_samples:  # the reading in force when the window starts, else the oldest
            if ts <= now - SOC_TREND_S or start is None:
                start = (ts, soc)
            else:
                break
        end = self.soc_samples[-1]
        span = now - start[0]
        if span < SOC_TREND_MIN_S:
            return None
        return (end[1] - start[1]) / (span / 3600)

    def soc_trend_text(self, now: float) -> str:
        rate = self.soc_trend(now)
        if rate is None:
            return "direction not known yet"
        if rate >= 0.5:
            return f"rising {rate:+.1f}%/h"
        if rate <= -0.5:
            return f"falling {rate:+.1f}%/h"
        return "steady"

    def context(self, now: float) -> str:
        """What it's seeing, on one line for the log: the car, the charger, the house and the grid."""
        i = self.inputs
        if i is None:
            return "no readings yet"
        parts = []
        if i.soc is not None:
            car = f"car {_pct_text(i.soc)} ({self.soc_trend_text(now)})"
            if i.high is not None and i.low is not None:
                car += f", {soc_place(i.soc, i.high, i.low)}"
            parts.append(car)
        parts.append(f"charger {(i.running_state or 'unknown').lower()}")
        if i.battery_kw is not None:
            way = "charging" if i.battery_kw > 0 else "discharging" if i.battery_kw < 0 else "idle"
            soc_home = self.readings.get("home_soc")
            parts.append(f"home battery {way} {abs(i.battery_kw):.1f} kW"
                         + (f" at {_pct_text(soc_home)}" if soc_home is not None else ""))
        if i.grid_kw is not None:
            way = "importing" if i.grid_kw > 0 else "exporting" if i.grid_kw < 0 else "idle"
            parts.append(f"grid {way} {abs(i.grid_kw):.1f} kW")
        if i.export_kw is not None:
            parts.append(f"export {i.export_kw:.1f} kW")
        if i.charge_signal is not None:
            parts.append(f"charge signal {'on' if i.charge_signal else 'off'}")
        if i.ems_mode:
            parts.append(f"EMS {i.ems_mode}")
        return "; ".join(parts)

    # --- acting -----------------------------------------------------------------

    async def step(self, states: dict, entities: dict, settings: dict, now: Optional[float] = None) -> Decision:
        """Look, decide and (unless only watching) press a button. Returns the decision."""
        now = time.time() if now is None else now
        self._new_day(now)
        inputs = self.observe(states, entities, settings, now)
        if self.no_reading_since is not None:
            gone = round(now - self.no_reading_since)
            self.decision = Decision(None, "no_reading", "No reading from the charger",
                                     "The charger's running state sensor is unavailable"
                                     + (f" (for {gone // 60} min)" if gone >= 60 else "") + ", e.g. while the Sigenergy "
                                     "integration restarts. The charger's left as it is until it's back.")
            return self.decision
        if self.paused_at is not None:
            why, stop = None, False
            if not (entities.get("charge_limit") and entities.get("discharge_limit")):
                why, stop = "the power limit entities aren't set any more", True
            elif not settings.get("pause_with_limits"):
                why, stop = "Pause with the power limits was turned off", True
            elif inputs.mode_on is False:
                why = "the charger isn't in V2X mode any more, so it's left to you"
            if why:
                await self._end_pause(why, stop, entities, settings, now)
                inputs = self.observe(states, entities, settings, now)
        if self._restore:
            await self._put_limits_back(entities, settings, now)
        if self.paused_at is not None and await self._pause_not_working(entities, settings, now):
            inputs = self.observe(states, entities, settings, now)
        decision = decide(inputs, settings)
        if decision.rule == "car_full":
            self._problem_over(False, True, full=True)
        if self.paused_at is not None:
            gap = float(settings.get("press_gap_s", 60))
            if decision.action == "start" and now - self.paused_at < gap:
                left = round(gap - (now - self.paused_at))
                decision = Decision(None, "press_gap", "Paused",
                                    f"{RULES.get(decision.rule, decision.rule)}: resumed in {left} s (paused "
                                    f"{round(now - self.paused_at)} s ago).")
            elif not decision.action:
                decision = replace(decision, status=f"Paused · {decision.status}",
                                   reason=decision.reason + " The charger's paused (its power limits are at 0), so "
                                   "it resumes straight away when it's wanted.")
        # Log each new decision (not the presses: act() logs those), with what it was based on
        if decision.rule != self._logged_rule and not decision.action and decision.rule not in QUIET_RULES:
            logger.info("Decision: %s - %s [%s]", decision.status, decision.reason, self.context(now))
        if decision.rule not in QUIET_RULES:
            self._logged_rule = decision.rule
        if decision.action:
            gap = float(settings.get("press_gap_s", 60))
            last = self.last_press or {}
            if self.unanswered >= UNANSWERED_LIMIT and last.get("action") == decision.action:
                gap = max(gap, float(settings.get("unanswered_wait_s", 900)))
            # The gap only stops the same button being pressed again too soon. The other one goes
            # straight away, as the automation would (e.g. a stop at the low limit just after a start);
            # a start straight after a stop can't happen anyway (the restart wait).
            same = last.get("action", decision.action) == decision.action
            if same and self.last_press_at is not None and now - self.last_press_at < gap:
                left = round(gap - (now - self.last_press_at))
                ago = round(now - self.last_press_at)
                if last.get("pressed"):
                    # Just pressed this: the charger takes a few seconds to respond, so not a retry yet
                    decision = Decision(None, "press_gap", "Starting" if decision.action == "start" else "Stopping",
                                        f"{'Start' if decision.action == 'start' else 'Stop'} was pressed {ago} s ago; "
                                        f"waiting for the charger (pressed again in {left} s if it hasn't "
                                        f"{'started' if decision.action == 'start' else 'stopped'}).")
                elif last.get("observe_only") and not last.get("error"):
                    decision = Decision(None, "press_gap", f"Would {decision.action} the charger",
                                        f"{decision.reason} (Watch only is on, so the button isn't pressed.)")
                else:
                    decision = Decision(None, "press_gap", "Waiting to retry",
                                        f"{RULES.get(decision.rule, decision.rule)}, but "
                                        f"{'that was tried' if last.get('error') else 'that was decided'} "
                                        f"{ago} s ago; trying again in {left} s.")
            else:
                await self.act(decision.action, decision.rule, decision.reason, entities, settings, now)
        self.decision = decision
        await self._car_full(decision, entities, settings, now)
        await self._raise_limits(entities, settings, now)
        return decision

    # --- at 100%, where the charger can't start (Settings › When the car's full) ---

    async def _car_full(self, decision: Decision, entities: dict, settings: dict, now: float) -> None:
        """In V2X mode with the car at 100%: run what's picked to bring it down (e.g. preconditioning), and,
        once it's below that, what's picked to end it."""
        i = self.inputs
        if not i.plugged_in:
            self._full_since = None
            if self.full_runs:  # (gone for a drive: not ended, it may be wanted)
                self.full_runs = []
                self._save()
            return
        if not i.mode_on:
            self._full_since = None
            return
        if self.full_runs and i.soc is not None and i.soc < FULL_PCT:
            self.full_runs = []
            await self._run_full("full_done", f"The car is down to {_pct_text(i.soc)}.", entities, settings, now)
            self._save()
            return
        if decision.rule != "car_full" or not (decision.wanted or not settings.get("full_needed", True)):
            self._full_since = None
            return
        if self._full_since is None:
            self._full_since = now
        every = float(settings.get("full_repeat_min") or 0) * 60
        if not entities.get("full_action") or now - self._full_since < FULL_HOLD_S or len(self.full_runs) >= FULL_RUNS \
                or (self.full_runs and (not every or now - self.full_runs[-1] < every)):
            return
        self.full_runs.append(now)
        await self._run_full("full_action", f"The car is at {_pct_text(i.soc)}, where the charger can't start"
                             + (f", and the house needs power ({need})" if (need := house_need(i, settings)) else "")
                             + ": run to bring it down.", entities, settings, now)
        if i.full_try_in != float("inf") and self.full_tried_at is not None:
            self.full_tried_at = min(self.full_tried_at, now - FULL_RETRY_S + FULL_AFTER_S)
        self._save()

    async def _run_full(self, which: str, reason: str, entities: dict, settings: dict, now: float) -> None:
        entity = entities.get(which)
        if not entity:
            return
        watching = bool(settings.get("observe_only"))
        entry = {"at": _iso(now), "action": which, "rule": which, "reason": f"{reason} ({entity})", "soc": self.soc,
                 "pressed": False, "observe_only": watching, "error": None, **self._limits_now()}
        if watching:
            logger.info("Would run %s (watching only): %s", entity, reason)
        elif self.run_action is None:
            entry["error"] = "Not connected to Home Assistant"
        else:
            try:
                await self.run_action(entity, which == "full_action")
                entry["pressed"] = True
                logger.info("Ran %s: %s", entity, reason)
            except Exception as err:
                entry["error"] = str(err) or type(err).__name__
        if entry["error"]:
            logger.warning("Couldn't run %s for the car being full: %s", entity, entry["error"])
        self.log.append(entry)
        if entry["pressed"] and settings.get("notify_service") and self.notify is not None:
            try:
                await self.notify("V2X: the car's full" if which == "full_action" else "V2X: the car's no longer full", entry["reason"])
            except Exception as err:
                logger.warning("Couldn't send the notification: %s", err)

    # --- the top rate while the home battery is full or empty (Settings › Battery rates) ---

    def _raise_wanted(self, side: str, settings: dict) -> bool:
        """Should this side's power limit be raised? Charging: the home battery is nearly full, so it
        needs little of the power itself. Discharging: it's empty, so the car has the house to itself."""
        i, soc = self.inputs, self.readings.get("home_soc")
        if not settings.get("raise_limits") or not i.plugged_in:
            return False
        if i.mode_on is False and not self.readings.get("energy_mode"):
            return False  # (not V2X or Solar Surplus: the charger's left to you)
        if soc is None:
            return side in self.raised  # (no reading for now: as it was)
        if side == "charge":
            return soc >= float(settings.get("rate_full_soc_pct", 95))
        return soc <= float(settings.get("raise_empty_pct", 0))

    async def _raise_limits(self, entities: dict, settings: dict, now: float) -> None:
        """Raise a power limit to the top rate while it's wanted, and put it back after."""
        if self.inputs is None or self.paused_at is not None or self._restore:
            return  # (paused: both are at 0 until it resumes)
        if not self.raised and not any(self._raise_wanted(s, settings) for s in ("charge", "discharge")):
            self.raise_problem = ("The car can't use the top rate: no home battery SoC sensor is set (Settings › Your sensors)"
                                  if settings.get("raise_limits") and not entities.get("home_battery_soc") else None)
        top = float(settings.get("rate_full_kw") or 0)
        settled = self._limits_set_at is None or now - self._limits_set_at >= LIMITS_SETTLE_S
        for k, side in enumerate(("charge", "discharge")):
            entity, reading, was = entities.get(f"{side}_limit"), self._limit_now[k], self.raised.get(side)
            wanted = self._raise_wanted(side, settings)
            if not wanted:
                self._raise_left.discard(side)
            if was and settled and reading is not None and abs(reading - was["to"]) > 0.05:
                logger.info("The %s limit was changed to %g kW by something else: left at that", _SIDES[side], reading)
                del self.raised[side]
                self._save()
                if wanted:
                    self._raise_left.add(side)
                continue
            if was:
                value = top if wanted and top > was["before"] else was["before"]
                if value == was["to"]:
                    continue
            else:
                if not wanted or side in self._raise_left or not settled:
                    continue
                if not entity or reading is None:
                    self.raise_problem = (f"The {_SIDES[side]} limit can't be raised to the top rate: "
                                          + ("no entity is set for it" if not entity else f"{entity} has no reading")
                                          + " (Settings › Your sensors)")
                    continue
                if reading <= 0 or reading >= top:
                    continue  # (0: something's holding it off; or it's there already)
                value = top
            if not entity or bool(settings.get("observe_only")) or self.set_value is None or now < self._raise_wait:
                continue
            try:
                await self.set_value(entity, value)
            except Exception as err:
                problem = f"Couldn't set the {_SIDES[side]} limit to {value:g} kW: {str(err) or type(err).__name__}"
                if problem != self.raise_problem:
                    logger.warning("%s (trying again every minute)", problem)
                self.raise_problem, self._raise_wait = problem, now + RAISE_RETRY_S
                continue
            self._limits_set_at, self._limit_now[k], self.raise_problem = now, value, None
            if was and value == was["before"]:
                del self.raised[side]
                logger.info("The %s limit is back to %g kW", _SIDES[side], value)
            else:
                self.raised[side] = {"before": was["before"] if was else reading, "to": value}
                soc = self.readings.get("home_soc")
                logger.info("The %s limit is raised to %g kW: the home battery is at %s", _SIDES[side], value,
                            "?" if soc is None else f"{soc:g}%")
            self._save()

    @staticmethod
    def _usual_rate(settings: dict) -> float:
        """What the power limits go back to if it isn't known: the rate (Settings › Battery rates)."""
        try:
            rate = float(settings.get("rate_kw") or 0)
        except (TypeError, ValueError):
            rate = 0.0
        return rate if rate > 0 else 8.0

    def _resume_values(self, settings: dict) -> list:
        """What the two power limits go back to after a pause: what they were before it, else (not
        known, or 0) the rate."""
        before = self.limits_before or [None, None]
        return [v if isinstance(v, (int, float)) and v > 0 else self._usual_rate(settings) for v in before]

    async def _put_limits_back(self, entities: dict, settings: dict, now: float) -> None:
        """After a pause ends without a resume (unplugged, stopped, or Stop pressed): the power
        limits back to what they were, so the next session isn't stuck at 0."""
        limits = [(e, v) for e, v in zip((entities.get("charge_limit"), entities.get("discharge_limit")),
                                         self._resume_values(settings)) if e]
        if not limits or self.set_value is None or bool(settings.get("observe_only")):
            self._restore = False
            return
        rate = " and ".join(dict.fromkeys(f"{v:g}" for _, v in limits))
        try:
            for entity, value in limits:
                await self.set_value(entity, value)
            self._restore, self._limits_set_at = False, now
            self._restore_warned = False
            self.limits_before = None
            self._save()
            logger.info("Power limits back to %s kW", rate)
        except Exception as err:
            if not getattr(self, "_restore_warned", False):
                logger.warning("Couldn't put the power limits back to %s kW (trying again until it works): %s",
                               rate, err)
            self._restore_warned = True

    async def release(self, entities: dict, settings: dict) -> None:
        """The add-on is stopping: a paused charger gets its power limits back, so it isn't left
        at 0 while nothing's managing it."""
        if self.paused_at is not None:
            self.paused_at, self._restore = None, True
            self._save()
        if self._restore:
            await self._put_limits_back(entities, settings, time.time())
        if self.raised:  # (and a raised one goes back too)
            await self._raise_limits(entities, {**settings, "raise_limits": False}, time.time())

    async def _end_pause(self, why: str, stop: bool, entities: dict, settings: dict, now: float) -> None:
        """A pause that can't or shouldn't go on: Stop pressed first if it should stay stopped,
        then the power limits back."""
        logger.info("Pause over: %s; the power limits go back%s", why, " after pressing Stop" if stop else "")
        self.paused_at, self.pause_power_since = None, None
        self._save()
        if stop:
            await self.act("stop", "pause_ended", f"The charger was paused, but {why}: stopped with the Stop "
                           "button instead.", entities, settings, now)
        self._restore = True
        await self._put_limits_back(entities, settings, now)

    async def _pause_not_working(self, entities: dict, settings: dict, now: float) -> bool:
        """Paused, but the charger still charges or discharges (more than 0.3 kW for the check
        time): press Stop instead, and use Stop until the charger's stopped (the next stop tries
        pausing again)."""
        car = self.readings.get("car_kw")
        if car is None or abs(car) <= 0.3:
            self.pause_power_since = None
            return False
        self.pause_power_since = self.pause_power_since or now
        if now - self.pause_power_since < float(settings.get("pause_check_s", 60)):
            return False
        self.pause_failed = (f"The charger kept going at {abs(car):.1f} kW with its power limits at 0, so it's "
                             "stopped with the Stop button instead. It tries pausing again the next time it stops it.")
        logger.warning("Pause with the power limits: %s", self.pause_failed)
        if self.notify is not None:
            try:
                await self.notify("SigEnergy DC Charger", self.pause_failed)
            except Exception:
                logger.debug("Couldn't send the notification", exc_info=True)
        self.paused_at, self.pause_power_since, self._restore = None, None, True
        self._pause_blocked = True
        await self._put_limits_back(entities, settings, now)
        await self.act("stop", "pause_failed", self.pause_failed, entities, settings, now)
        return True

    async def act(self, action: str, rule: str, reason: str, entities: dict, settings: dict,
                  now: Optional[float] = None) -> dict:
        """Press Start or Stop (rule "manual" from the web page). Returns the log entry."""
        now = time.time() if now is None else now
        button = entities.get("start_button" if action == "start" else "stop_button")
        watching = bool(settings.get("observe_only")) and rule != "manual"
        context = self.context(now)
        entry = {"at": _iso(now), "action": action, "rule": rule, "reason": reason, "context": context,
                 "soc": self.soc, "pressed": False, "observe_only": watching, "error": None, **self._limits_now(),
                 **({"soc_from_before_plug_in": True} if self.soc_before_plug_in else {})}
        self.last_press_at = now
        limits = [entities.get("charge_limit") or "", entities.get("discharge_limit") or ""]
        resume = action == "start" and self.paused_at is not None
        pause = (action == "stop" and rule != "manual" and bool(settings.get("pause_with_limits")) and all(limits)
                 and not self._pause_blocked and bool(self.active) and bool(self.plugged) and self.paused_at is None)
        if pause or resume:
            entry["paused" if pause else "resumed"] = True
            values = [0.0, 0.0] if pause else self._resume_values(settings)
            if watching:
                logger.info("Would %s the charger (watching only): %s [%s]", "pause" if pause else "resume", reason,
                            context)
            elif self.set_value is None:
                entry["error"] = "Not connected to Home Assistant"
            else:
                try:
                    if pause:
                        self.limits_before = [self.raised[s]["to"] if s in self.raised else v for s, v in
                                              zip(("charge", "discharge"), self._limit_now)]  # (kept first: one may be set and the other fail)
                    for entity, value in zip(limits, values):
                        await self.set_value(entity, value)
                    self._limits_set_at = now
                    entry["pressed"] = True
                    self.unanswered = 0
                    if pause:
                        self.paused_at, self.pause_power_since, self.was_discharging = now, None, False
                        self.pause_failed = None  # (worked this time)
                        if rule in CHARGE_STOP_RULES:
                            self.charge_stopped_at = now
                    else:
                        self.paused_at = self.limits_before = None
                    logger.info("%s the charger (power limits %s): %s [%s]", "Paused" if pause else "Resumed",
                                "0 kW" if pause else "back to " + " and ".join(dict.fromkeys(f"{v:g}" for v in values)) + " kW", reason, context)
                except Exception as err:
                    entry["error"] = str(err) or type(err).__name__
            if entry["error"] and pause:
                # (one limit may have gone to 0 already: both go back, and it's stopped with Stop instead)
                logger.warning("Couldn't pause the charger with its power limits (%s): pressing Stop instead",
                               entry["error"])
                self._restore = True
                entry.pop("paused", None)
                entry["reason"] = f"{reason} (Pausing with the power limits failed: {entry['error']}.)"
                entry["error"] = None
            else:
                if entry["error"]:
                    logger.warning("Couldn't resume the charger: %s", entry["error"])
                self.log.append(entry)
                self.last_press = entry
                self._save()
                return entry
        if action == "stop" and self.paused_at is not None:
            self.paused_at, self._restore = None, True  # (Stop pressed on the page while paused: limits go back)
        if not button:
            entry["error"] = f"No {action} button set on the Settings tab"
        elif watching:
            logger.info("Would %s the charger (watching only): %s [%s]", action, reason, context)
        elif self.press is None:
            entry["error"] = "Not connected to Home Assistant"
        else:
            try:
                await self.press(button)
                entry["pressed"] = True
                self.presses_today += 1
                full = action == "start" and rule != "manual" and self.full_tried_at is not None
                if full:
                    self.full_tried_at = now  # (a try with the car at 100%: nothing's wrong if it doesn't start)
                same = not full and (self.last_press or {}).get("action") == action and (self.last_press or {}).get("pressed")
                self.unanswered = self.unanswered + 1 if same else 1
                if self.unanswered >= UNANSWERED_LIMIT:
                    wait = round(float(settings.get("unanswered_wait_s", 900)) / 60)
                    entry["error"] = (f"The charger hasn't responded to {self.unanswered} {action} presses in a row: "
                                      f"trying again every {wait} min until it does")
                if rule in CHARGE_STOP_RULES:
                    self.charge_stopped_at = now
                logger.info("%s the charger: %s [%s]", "Started" if action == "start" else "Stopped", reason, context)
            except Exception as err:
                entry["error"] = str(err) or type(err).__name__
        if entry["error"]:
            logger.warning("Couldn't %s the charger: %s", action, entry["error"])
        self.log.append(entry)
        self.last_press = entry
        self._save()
        if entry["pressed"] and settings.get("notify_service") and self.notify is not None \
                and not (action == "start" and self.full_tried_at == now):
            title = "V2X: charger " + ("started" if action == "start" else "stopped")
            try:
                await self.notify(title, f"{RULES.get(rule, 'Pressed on the add-on page')}. {reason}")
            except Exception as err:
                logger.warning("Couldn't send the notification: %s", err)
        return entry

    def _ours(self, action: str, now: float) -> bool:
        """Did this add-on start (or stop) the charger just before it started (or stopped)?
        A watch-only "would" counts: something else did what it would have done."""
        for entry in reversed(self.log):
            try:
                at = datetime.datetime.fromisoformat(entry["at"].replace("Z", "+00:00")).timestamp()
            except (KeyError, ValueError):
                return False
            if now - at > 180:
                return False
            # (a press that went through counts even if it's noted as unanswered)
            if entry.get("action") == action and (entry.get("pressed")
                                                  or (entry.get("observe_only") and not entry.get("error"))):
                return True
        return False

    def _elsewhere(self, action: str, now: float) -> None:
        """The charger started or stopped without this add-on: e.g. another automation, the
        Sigenergy app or Predbat. Noted so the history says who did what."""
        self.log.append({"at": _iso(now), "action": f"elsewhere_{action}", "rule": f"elsewhere_{action}",
                         "reason": f"The charger {'started' if action == 'start' else 'stopped'} without this add-on "
                                   "(another automation, the Sigenergy app or the charger itself).",
                         "soc": self.soc, "pressed": False, "observe_only": False, "error": None, **self._limits_now(),
                         **({"soc_from_before_plug_in": True} if self.soc_before_plug_in else {})})
        self._save()
        logger.info("The charger %s without this add-on", "started" if action == "start" else "stopped")

    def _limits_now(self) -> dict:
        """The limits in use, for a history entry."""
        i, r = self.inputs, self.readings
        return {"high": i.high if i else None, "low": i.low if i else None,
                "scheduled": [e.get("label") or "scheduled" for e in r.get("scheduled") or []]}

    def _limits_changed(self, scheduled: list, high, low, now: float) -> None:
        """A schedule entry came on or went off: note it in the history."""
        ids = tuple(sorted(e["id"] for e in scheduled))
        if self._scheduled is None or ids == self._scheduled:
            self._scheduled = ids  # the first look after starting isn't a change
            return
        self._scheduled = ids
        fmt = lambda v: "—" if v is None else f"{v:g}%"  # noqa: E731
        if scheduled:
            names = ", ".join(e.get("label") or describe(e) for e in scheduled)
            reason = f"Scheduled limits on ({names}): maximum charge {fmt(high)}, keep at least {fmt(low)}."
        else:
            reason = f"Back to the default limits: maximum charge {fmt(high)}, keep at least {fmt(low)}."
        self.log.append({"at": _iso(now), "action": "limits", "rule": "schedule", "reason": reason, "soc": self.soc,
                         "pressed": False, "observe_only": False, "error": None, "high": high, "low": low,
                         "scheduled": [e.get("label") or "scheduled" for e in scheduled]})
        self._save()
        logger.info(reason)

    def _alarm_changed(self, alarm: bool, running: Optional[str], now: float) -> None:
        """The charger went into, or came out of, its alarm state."""
        if alarm:
            self.alarm_since = now
            reason = f"The charger reports an alarm ({running}): an error with the charger. Check it in the Sigenergy app."
            self.log.append({"at": _iso(now), "action": "alarm", "rule": "alarm", "reason": reason, "soc": self.soc,
                             "pressed": False, "observe_only": False, "error": None, **self._limits_now()})
            self.alarms.append(reason)
            logger.warning(reason)
        else:
            lasted = round((now - (self.alarm_since or now)) / 60)
            self.alarm_since = None
            reason = f"The charger's alarm cleared after {lasted} min (now {running or 'unknown'})."
            self.log.append({"at": _iso(now), "action": "alarm_cleared", "rule": "alarm", "reason": reason,
                             "soc": self.soc, "pressed": False, "observe_only": False, "error": None,
                             **self._limits_now()})
            logger.info(reason)
        self._save()

    def _dropout(self, now: float) -> None:
        """The car stopped discharging without being told to."""
        self.dropouts.append(now)
        self.log.append({"at": _iso(now), "action": "dropout", "rule": "dropout",
                         "reason": "The car stopped discharging by itself.", "soc": self.soc,
                         "pressed": False, "observe_only": False, "error": None, **self._limits_now()})
        self._save()
        logger.info("The car stopped discharging by itself (at %s%%)", self.soc)

    def _new_day(self, now: float) -> None:
        day = datetime.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
        if day != self.day:
            self.day, self.presses_today = day, 0

    # --- for the web page and the sensors ------------------------------------------

    def energy(self) -> dict:
        """kWh the car can give before the low limit, kWh between the limits, and how
        full that window is (%): like the V2X SoC template sensors, 0.01 when not in use."""
        i, cap = self.inputs, self.readings.get("capacity_kwh")
        out = {"available_kwh": 0.01, "window_kwh": 0.01, "window_pct": 0.0}
        if not i or not self.readings.get("energy_mode") or not cap or i.low is None or i.high is None:
            return out
        if i.soc is not None:
            out["available_kwh"] = round(max(cap * (i.soc - i.low) / 100, 0.01), 2)
        out["window_kwh"] = round(max(cap * (i.high - i.low) / 100, 0.01), 2)
        if out["window_kwh"] > 0.01:
            out["window_pct"] = round(min(100.0, out["available_kwh"] / out["window_kwh"] * 100), 1)
        return out

    def eta(self) -> dict:
        """Minutes until the virtual battery is full (the car at its high limit) while charging,
        or empty (at its low limit) while discharging, at the rate it's going now; None when it
        isn't going that way, or the virtual battery isn't in use."""
        out = {"to_full_min": None, "to_empty_min": None, "rate_kw": None}
        i, cap = self.inputs, self.readings.get("capacity_kwh")
        if self._rate is None or i is None or i.soc is None or self.energy()["window_kwh"] <= 0.01:
            return out
        direction, kw, _ = self._rate
        if kw < MIN_RATE_KW:
            return out
        left = cap * ((i.high - i.soc) if direction == "charge" else (i.soc - i.low)) / 100
        out["to_full_min" if direction == "charge" else "to_empty_min"] = round(max(0.0, left) / kw * 60)
        out["rate_kw"] = round(kw, 2)
        return out

    def rates(self) -> dict:
        """The V2X battery rate sensors (src/rates.py)."""
        i, r = self.inputs, self.readings
        if i is None:
            return {}
        cap = r.get("capacity_kwh") or 0.0
        window = cap * (i.high - i.low) / 100 if i.high is not None and i.low is not None else 0.0
        return battery_rates(plugged_in=i.plugged_in, v2x=bool(r.get("energy_mode")), fast=bool(r.get("fast_mode")),
                             available_kw=r.get("available_kw"), home_soc=r.get("home_soc"), home_kwh=r.get("home_kwh"),
                             car_window_kwh=window, settings=getattr(self, "_settings", None))

    def power_flow(self) -> dict:
        """The Overview's power flow diagram (src/flow.py)."""
        i, r = self.inputs, self.readings
        if i is None:
            return {}
        car_kw = r["flow_car_kw"] if "flow_car_kw" in r else r.get("car_kw")  # the card's own car sensor, if picked
        car = abs(car_kw or 0.0) if i.active else 0.0
        car = -car if i.discharging else car
        # The card's own solar, grid and battery sensors when picked, else the ones it decides from
        pv = r.get("pv_kw")
        grid = r["flow_grid_kw"] if "flow_grid_kw" in r else i.grid_kw
        batt = r["flow_battery_kw"] if "flow_battery_kw" in r else i.battery_kw
        house = house_load(pv, grid, batt, car, r["flow_home_kw"] if "flow_home_kw" in r else r.get("home_measured_kw"))
        strings = r.get("pv_strings") or []
        # Devices off the house (a car charger, a heat pump...): drawn coming off it, the house
        # showing what's left
        devices = r.get("flow_devices") or []
        used = sum(d["kw"] or 0.0 for d in devices)
        rest = None if house is None else round(max(0.0, house - used), 3)
        # (or, with "Take them off the house" off, its whole use: home_kw None)
        return {"entities": self._flow_entities(),"pv_kw": pv, "grid_kw": grid, "battery_kw": batt, "car_kw": car,
                "car_plugged": bool(i.plugged_in),  # (the car's left off the diagram while it's unplugged)
                "house_kw": None if house is None else round(house, 3),
                "home_kw": rest if devices and r.get("flow_subtract", True) else None,
                "home_soc": r.get("home_soc"), "devices": devices, "grid_v": r.get("grid_v"),
                # your solar's parts (2 or more, "Show each one" on): each beside the solar circle
                "pv_strings": strings if len(strings) > 1 and (getattr(self, "_entities", None) or {}).get("flow_pv_show", True) is not False else [],
                "lines": flows(pv, grid, batt, car, house)}

    def _flow_entities(self) -> dict:
        """The entity behind each of the power flow's readings (the card's own sensor when
        picked), so clicking one opens it in Home Assistant."""
        e = getattr(self, "_entities", None) or {}
        pick = lambda own, base: e.get(own) or e.get(base)  # noqa: E731
        solar = [e.get(k) for k in SOLAR_KEYS if e.get(k)]
        # (the solar circle: your one solar sensor, or with several the add-on's total of them)
        out = {"pv": solar[0] if len(solar) == 1 else f"sensor.{PREFIX}_solar_power" if solar else None, "grid": pick("flow_grid_power", "grid_power"),
               "battery": pick("flow_battery_power", "battery_power"), "home": pick("flow_home_power", "home_power"),
               "car": pick("flow_car_power", "charger_power"), "grid_v": e.get("grid_voltage"),
               "home_soc": e.get("home_battery_soc"), "car_soc": e.get("vehicle_soc"),
               **{f"pv{k}": e.get(key) for k, key in enumerate(SOLAR_KEYS, 1)}}
        return {k: v for k, v in out.items() if isinstance(v, str) and v}

    def stats_sample(self, states: dict, entities: dict, now: float) -> Optional[Sample]:
        """This look's readings for the statistics (src/stats.py)."""
        i = self.inputs
        if i is None or self.no_reading_since is not None:
            return None
        get = lambda key: states.get(entities.get(key) or "")  # noqa: E731
        return Sample(
            now=now, direction=_direction(i.active, i.discharging, i.charging),
            soc=_float(get("vehicle_soc")), e_in=energy_kwh(get("charged_energy")),
            e_out=energy_kwh(get("discharged_energy")), car_kw=power_kw(get("charger_power")),
            pv_kw=solar_kw(solar_parts(get, entities)), batt_kw=i.battery_kw, ac_kw=power_kw(get("inverter_power")),
            grid_kw=i.grid_kw, import_price=price_gbp(get("import_rate")), export_price=price_gbp(get("export_rate")),
        )

    def snapshot(self, now: Optional[float] = None) -> dict:
        now = time.time() if now is None else now
        i, d = self.inputs, self.decision
        return {
            "status": d.status if d else "Starting",
            "rule": d.rule if d else None,
            "reason": d.reason if d else "",
            # (full_try_in can be infinite, which a browser can't read as JSON: 0.74.7 and 0.74.8 showed nothing at 100%)
            "inputs": None if i is None else {k: v for k, v in i.__dict__.items() if k != "full_try_in"},
            "soc_at": _iso(self.soc_at),
            "soc_age_s": None if self.soc_at is None else round(now - self.soc_at),
            "soc_before_plug_in": self.soc_before_plug_in,
            "active_since": _iso(self.active_since),
            "presses_today": self.presses_today,
            "paused": self.paused_at is not None, "paused_at": _iso(self.paused_at), "pause_failed": self.pause_failed,
            "raised": {k: dict(v) for k, v in self.raised.items()}, "raise_problem": self.raise_problem,
            "last_action": self._last_action(),
            "log": [x for x in self.log if x.get("action") != "limits"][-5:][::-1],  # (the Overview shows 3; the rest via /api/history)
            "energy": {**self.energy(), **self.eta()},
            "rates": self.rates(),
            "flow": self.power_flow(),
            "readings": dict(self.readings),
        }


SOLAR_KEYS = ("pv_power", "flow_pv2_power", "flow_pv3_power", "flow_pv4_power")  # (src/ha_link.py)


def solar_parts(get, entities: dict) -> list:
    """Your solar's power sensors (the whole array, or each string), the ones picked, in order:
    [{"name", "kw" (None: no reading), "n" (1-4)}]."""
    names = list(entities.get("flow_pv_names") or [])
    out = []
    for k, key in enumerate(SOLAR_KEYS, 1):
        if entities.get(key):
            name = names[k - 1] if k <= len(names) and names[k - 1] else f"String {k}"
            out.append({"name": str(name), "kw": power_kw(get(key)), "n": k})
    return out


def solar_kw(parts: list) -> Optional[float]:
    """The solar power: the parts that report added together (None: none do)."""
    got = [p["kw"] for p in parts if p.get("kw") is not None]
    return round(sum(got), 3) if got else None


def _direction(active: bool, discharging: bool, charging: bool) -> Optional[str]:
    if not active:
        return None
    if discharging:
        return "discharge"
    return "charge" if charging else "other"


def _when(item: dict) -> Optional[float]:
    for key in ("lu", "lc"):
        if isinstance(item.get(key), (int, float)):
            return float(item[key])
    for key in ("last_updated", "last_changed"):
        if item.get(key):
            try:
                return datetime.datetime.fromisoformat(str(item[key]).replace("Z", "+00:00")).timestamp()
            except ValueError:
                pass
    return None


HISTORY_KEYS = ("running_state", "vehicle_soc", "charged_energy", "discharged_energy")


def samples_from_history(history: dict, entities: dict, settings: dict, units: Optional[dict] = None) -> list:
    """Home Assistant's history (history/history_during_period: entity_id -> states)
    as statistics samples, one per change. `units`: key -> the sensor's unit now."""
    lists = {k: settings.get(k) or v for k, v in LIST_DEFAULTS.items()}
    units = units or {}
    events = []
    for key in HISTORY_KEYS:
        for item in (history or {}).get(entities.get(key) or "", []) or []:
            when = _when(item)
            if when is not None:
                events.append((when, key, item.get("s", item.get("state"))))
    events.sort(key=lambda e: e[0])
    now: dict = {}
    out = []
    for when, key, state in events:
        now[key] = state
        running = _text({"state": now.get("running_state")})
        active = _in(running, lists["active_states"])
        discharging = _in(running, lists["discharging_states"])
        out.append(Sample(
            now=when, direction=_direction(active, discharging, _in(running, lists["charging_states"])),
            soc=_float({"state": now.get("vehicle_soc")}),
            e_in=energy_kwh({"state": now.get("charged_energy")}, units.get("charged_energy")),
            e_out=energy_kwh({"state": now.get("discharged_energy")}, units.get("discharged_energy")),
        ))
    return out


def soc_state(active: bool, discharging: bool, charging: bool, plugged: bool, alarm: bool = False) -> str:
    """What the charger is doing, for the SoC chart."""
    if alarm:
        return "alarm"
    if not plugged:
        return "unplugged"
    d = _direction(active, discharging, charging)
    return "charge" if d == "charge" else "discharge" if d == "discharge" else "idle"


def soc_points_from_history(history: dict, entities: dict, settings: dict) -> list:
    """Home Assistant's history of the SoC and the running state as SoC chart points
    (no limits: they weren't recorded then)."""
    lists = {k: settings.get(k) or v for k, v in LIST_DEFAULTS.items()}
    events = []
    for key in ("running_state", "vehicle_soc"):
        for item in (history or {}).get(entities.get(key) or "", []) or []:
            when = _when(item)
            if when is not None:
                events.append((when, key, item.get("s", item.get("state"))))
    events.sort(key=lambda e: e[0])
    soc, running, out = None, None, []
    for when, key, state in events:
        if key == "vehicle_soc":
            value = _float({"state": state})
            if value is None or not 0 < value <= 100:
                continue  # 0 or nothing while the charger's off: keep the last known
            soc = value
        else:
            running = _text({"state": state})
        if soc is None:
            continue
        state_now = soc_state(_in(running, lists["active_states"]), _in(running, lists["discharging_states"]),
                              _in(running, lists["charging_states"]), _in(running, lists["plugged_states"]), _in(running, lists["alarm_states"]))
        point = [round(when, 1), soc, None, None, state_now]
        if out and out[-1][1:] == point[1:]:
            continue
        out.append(point)
    return out
