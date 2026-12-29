"""The decision: start the charger, stop it, or leave it.

The charger only has Start and Stop. Once started, Sigenergy decides
whether the car charges or discharges; this keeps it running only while
that's wanted, so the car's state of charge (SoC) stays between the low and
high limits:

- Between the limits it's always allowed to run.
- At or above the high limit it only runs while the house needs power (so
  the car discharges), and is stopped once it isn't discharging. If it's
  charging there (for a minute: not a moment's "Charging" as it starts), it's
  stopped whatever the grid's doing: the import that charging causes isn't the
  house needing power. It isn't then started for the house above the high limit
  again until the house has stopped needing power (e.g. it's exported) and
  needs it again, or the house retry wait is over, so it doesn't start, charge
  and stop every few minutes. Each new spell of importing gets a fresh try.
- At or below the low limit it only runs when there's spare power to charge
  from (exporting, or a "charge now" signal such as Predbat charging), and
  is stopped if it starts discharging.
- Charge only (a schedule entry): it's only started when there's spare power to charge
  from, never for the house or just for being between the limits, and stopped if it
  discharges. Discharge only: only started when the house needs power, and stopped if it
  charges (for a minute) or sits doing neither while the house doesn't need power. Either
  way the limits still hold.
- At 100% the charger can't start a charge or a discharge, so it isn't started until the SoC
  drops. If 100% is only the last the charger said (it stops reporting the SoC once it's
  stopped), it's tried now and then in case the car's dropped since (FULL_RETRY_S).
- After the charger stops, for whatever reason, it isn't started again for
  the restart wait (some cars stop discharging now and then; this stops it
  being restarted straight away, over and over).

Pure functions, no I/O: src/manager.py gathers the inputs and presses the
buttons.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional

# The limits can never go outside these, whatever the helpers or the schedule say
SOC_FLOOR = 20.0  # the low limit is at least this
SOC_CEILING = 99.0  # the high limit is at most this
FULL_PCT = 100.0  # the charger can't be started, either way, with the car at this
FULL_RETRY_S = 3600  # ...but it's tried this often where that isn't a reading from now


def bound_limits(high: Optional[float], low: Optional[float]) -> tuple:
    """(high, low) kept within SOC_FLOOR..SOC_CEILING, with the low below the high."""
    if high is not None:
        high = min(max(high, SOC_FLOOR + 1), SOC_CEILING)
    if low is not None:
        low = max(min(low, SOC_CEILING - 1), SOC_FLOOR)
    if high is not None and low is not None and low >= high:
        low = high - 1
    return high, low


def check_limit(key: str, value: float) -> float:
    """A limit someone set: refused if it's outside the bounds."""
    if key == "low" and not SOC_FLOOR <= value <= SOC_CEILING - 1:
        raise ValueError(f"Keep at least must be between {SOC_FLOOR:g}% and {SOC_CEILING - 1:g}%")
    if key == "high" and not SOC_FLOOR + 1 <= value <= SOC_CEILING:
        raise ValueError(f"The maximum charge must be between {SOC_FLOOR + 1:g}% and {SOC_CEILING:g}%")
    return value


# The tuning, as saved by the Settings tab (src/app_settings.py)
TUNING_DEFAULTS = {
    "restart_wait_s": 180,  # charger off at least this long before it's started again
    "house_battery_kw": 0.1,  # home battery discharging faster than this = the house needs power
    "house_grid_kw": 0.1,  # ...or importing more than this from the grid
    "export_kw": 0.5,  # exporting more than this = spare power to charge the car from
    "margin_pct": 0.0,  # starts need the SoC this far inside the limits (stops are at the limits)
    "press_gap_s": 60,  # at least this long before pressing the same button again
    "charge_stop_s": 60,  # charging at or above the high limit this long: stopped
    "house_retry_s": 1800,  # ...and then not started for the house above the high limit for this long
    "pause_with_limits": False,  # "stop" by setting the charger's power limits to 0, "start" by putting them back
    "pause_check_s": 60,  # ...and if it still moves power this long after, press Stop instead
    "raise_limits": False,  # raise the charger's power limits to the top rate (src/rates.py) while the
    # home battery is nearly full (rate_full_soc_pct there: the charging one)...
    "raise_empty_pct": 0.0,  # ...or down to this (the discharging one)
    # At 100% (where the charger can't start), something of yours is run to bring it down (manager._car_full)
    "full_needed": True,  # only when the charger would have been started
    "full_repeat_min": 30.0,  # ...again this often while it's still full (0: once)
}


@dataclass
class Inputs:
    plugged_in: bool
    mode_on: Optional[bool]  # in V2X mode (None: can't tell)
    running_state: Optional[str]
    active: bool  # the charger is running (charging, discharging or preparing)
    discharging: bool  # ...and discharging the car
    inactive_for: Optional[float]  # seconds since it stopped (None while running)
    soc: Optional[float]  # the car's last known SoC, %
    high: Optional[float]  # limits, %
    low: Optional[float]
    battery_kw: Optional[float]  # home battery: negative = discharging
    grid_kw: Optional[float]  # grid: positive = importing
    export_kw: Optional[float]  # grid export, kW
    export_held_s: float  # how long export has been above the export level (shown, not needed)
    ems_mode: Optional[str]
    charge_signal: Optional[bool]  # e.g. Predbat charging (None: not set up)
    ems_blocked: bool = False  # the EMS mode is one that rules out charging from export
    alarm: bool = False  # the charger reports an alarm (an error): it's left alone
    charging_for: Optional[float] = None  # seconds it's been charging (None: not charging)
    charge_stopped_ago: Optional[float] = None  # seconds since it was stopped for charging above the high limit
    only: Optional[str] = None  # "charge" or "discharge": the schedule lets it work this way only (None: both)
    full_try_in: Optional[float] = None  # at FULL_PCT: seconds until it's tried anyway (inf: not until the SoC drops)
    charging: bool = False  # running and charging the car (a "Charging states" running state, not discharging)


@dataclass
class Decision:
    action: Optional[str]  # "start", "stop" or None
    rule: str  # a short key, e.g. "house_needs_power"
    status: str  # a few words for the page and the status sensor
    reason: str  # one sentence: why
    wanted: bool = False  # (car_full: it would have been started)


RULES = {
    "house_needs_power": "Start: the house needs power",
    "charge_opportunity": "Start: spare power to charge from",
    "in_range": "Start: SoC within the limits",
    "high_limit": "Stop: reached the maximum charge",
    "charging_above_high": "Stop: charging at or above the maximum charge",
    "low_limit": "Stop: reached the keep-at-least level",
    "charge_only": "Stop: discharging while it's charge only",
    "discharge_only": "Stop: charging while it's discharge only",
    "discharge_only_idle": "Stop: not discharging while it's discharge only",
    "pause_failed": "Stop: pausing with the power limits didn't stop it",
    "pause_ended": "Stop: the pause couldn't go on",
}

# (stopping for these means it charged when started for the house: not started for it again
# until the house stops needing power and needs it again, or the house retry wait is over)
CHARGE_STOP_RULES = ("charging_above_high", "discharge_only")


def _pct(v: float) -> str:
    return f"{v:g}%"


def _kw(v: float) -> str:
    return f"{v:.1f} kW"


def soc_place(soc: float, high: float, low: float) -> str:
    """Where the SoC is against the limits, in a few words."""
    if soc >= high:
        return f"at or above the maximum charge ({_pct(high)})"
    if soc <= low:
        return f"at or below the keep-at-least level ({_pct(low)})"
    return f"between the limits ({_pct(low)}–{_pct(high)})"


def house_need(i: Inputs, tuning: Optional[dict] = None) -> str:
    """What shows the house needing power, in a few words ("" if nothing does)."""
    t = {**TUNING_DEFAULTS, **(tuning or {})}
    parts = []
    if i.battery_kw is not None and i.battery_kw < -t["house_battery_kw"]:
        parts.append(f"the home battery is discharging {_kw(-i.battery_kw)}")
    if i.grid_kw is not None and i.grid_kw > t["house_grid_kw"]:
        parts.append(f"importing {_kw(i.grid_kw)} from the grid")
    return " and ".join(parts)


def house_needs_power(i: Inputs, tuning: Optional[dict] = None) -> bool:
    """The home battery is discharging, or the grid importing for the house: not while the
    home battery charges or a charge signal is on (that's a grid charge)."""
    t = {**TUNING_DEFAULTS, **(tuning or {})}
    battery_charging = i.battery_kw is not None and i.battery_kw > t["house_battery_kw"]
    return i.charge_signal is not True and (
        (i.battery_kw is not None and i.battery_kw < -t["house_battery_kw"])
        or (i.grid_kw is not None and i.grid_kw > t["house_grid_kw"] and not battery_charging))


def decide(i: Inputs, tuning: Optional[dict] = None) -> Decision:
    """What to do now (see the module docstring)."""
    d = _decide(i, tuning)
    # At 100% neither a charge nor a discharge can start: not pressed, only for the charger not to respond
    if i.active or i.soc is None or i.soc < FULL_PCT or not i.full_try_in or i.full_try_in <= 0 \
            or not (d.action == "start" or d.rule in ("restart_wait", "held_high")):
        return d
    again = "it starts again once that drops" if i.full_try_in == float("inf") else \
        f"it's tried again in {max(1, round(i.full_try_in / 60))} min, or as soon as that drops"
    return Decision(None, "car_full", "Car full",
                    f"The car is at {_pct(i.soc)}, and the charger can't start a charge or a discharge then: {again}.",
                    wanted=d.action == "start" or d.rule == "restart_wait")


def _decide(i: Inputs, tuning: Optional[dict] = None) -> Decision:
    t = {**TUNING_DEFAULTS, **(tuning or {})}
    if i.alarm:
        return Decision(None, "alarm", "Charger alarm",
                        f"The charger reports an alarm ({i.running_state}): it's left alone until that clears. "
                        "Check it in the Sigenergy app.")
    if not i.plugged_in:
        return Decision(None, "not_plugged_in", "Not plugged in", "The car isn't plugged in.")
    if i.mode_on is None:
        return Decision(None, "mode_unknown", "Mode unknown", "Can't read the V2X mode entity.")
    if not i.mode_on:
        return Decision(None, "not_v2x", "Not in V2X mode", "The charger isn't in V2X mode, so it's left alone.")
    if i.soc is None:
        return Decision(None, "no_soc", "Waiting for the SoC", "The car's state of charge isn't known yet.")
    if i.high is None or i.low is None:
        return Decision(None, "no_limits", "Limits not set", "The maximum charge and keep-at-least level can't be read.")
    if i.low >= i.high:
        return Decision(None, "bad_limits", "Limits overlap",
                        f"The keep-at-least level ({_pct(i.low)}) must be below the maximum charge ({_pct(i.high)}).")

    soc, high, low, margin = i.soc, i.high, i.low, float(t["margin_pct"])
    wait = float(t["restart_wait_s"])
    rested = not i.active and i.inactive_for is not None and i.inactive_for >= wait
    house_needs = house_needs_power(i, t)
    charging = i.active and not i.discharging and i.charging
    # Stopped for charging above the high limit in this spell of the house needing power (the
    # manager forgets the stop once the house stops needing power): it isn't started there for it
    only = i.only if i.only in ("charge", "discharge") else None
    retry_wait = (i.charge_stopped_ago is not None and i.charge_stopped_ago < float(t["house_retry_s"])
                  and (soc >= high - margin or only == "discharge"))
    house_quiet = (i.battery_kw is not None and i.battery_kw > -t["house_battery_kw"]
                   and i.grid_kw is not None and i.grid_kw < t["house_grid_kw"])
    # Exporting now is enough, as in the automation's condition
    exporting = i.export_kw is not None and i.export_kw > t["export_kw"] and not i.ems_blocked
    opportunity = i.charge_signal is True or exporting
    why_spare = "a charge signal is on" if i.charge_signal is True else "you're exporting"

    # One way only (the schedule): stop it working the other way
    if only == "charge" and i.discharging:
        return Decision("stop", "charge_only", "Stopping",
                        f"It's charge only for now and the car was discharging (at {_pct(soc)}).")
    if only == "discharge" and charging and (i.charging_for is None or i.charging_for >= float(t["charge_stop_s"])):
        return Decision("stop", "discharge_only", "Stopping",
                        f"It's discharge only for now and the car was charging (at {_pct(soc)}).")
    if only == "discharge" and i.active and not i.discharging and house_quiet and not charging:
        return Decision("stop", "discharge_only_idle", "Stopping",
                        f"It's discharge only for now, and the house doesn't need the car's power (at {_pct(soc)}).")

    # 1. The house needs power and the car has some to spare: start, so it can discharge
    if house_needs and rested and soc > low + margin and not retry_wait and only != "charge":
        return Decision("start", "house_needs_power", "Starting",
                        f"The house needs power ({house_need(i, t) or 'the home battery or the grid'}) and the car "
                        f"is at {_pct(soc)}, {soc_place(soc, high, low)}: started so the car can discharge to the "
                        "house.")
    # 2. Spare power and room in the car: start, so it can charge
    if opportunity and rested and soc < high - margin and not i.discharging and only != "discharge":
        return Decision("start", "charge_opportunity", "Starting",
                        f"There's spare power ({why_spare}) and the car is at {_pct(soc)}, "
                        f"below the maximum charge ({_pct(high)}).")
    # 3. At the high limit and charging: stop, whatever the house is doing (the
    #    car's own charging shows as grid import). Not discharging and the house
    #    quiet (e.g. still preparing): stop too
    if soc >= high and charging and (i.charging_for is None or i.charging_for >= float(t["charge_stop_s"])):
        return Decision("stop", "charging_above_high", "Stopping",
                        f"The car is at {_pct(soc)}, at or above the maximum charge ({_pct(high)}), "
                        "and charging.")
    if soc >= high and i.active and not i.discharging and house_quiet:
        return Decision("stop", "high_limit", "Stopping",
                        f"The car is at {_pct(soc)}, at or above the maximum charge ({_pct(high)}), "
                        "and the house doesn't need its power.")
    # 4. At the low limit and discharging: stop (unless told to charge)
    if soc <= low and i.discharging and i.charge_signal is not True:
        return Decision("stop", "low_limit", "Stopping",
                        f"The car is at {_pct(soc)}, at or below the keep-at-least level ({_pct(low)}), and was discharging.")
    # 5. Within the limits: keep it running
    if low + margin < soc < high - margin and rested and not only:
        return Decision("start", "in_range", "Starting",
                        f"The car is at {_pct(soc)}, between the limits ({_pct(low)}–{_pct(high)}).")

    # Nothing to do: say what it's waiting for
    if i.active:
        doing = "Discharging" if i.discharging else ("Charging" if i.charging
                                                     else "Running")
        return Decision(None, "running", doing, f"The charger is {(i.running_state or 'running').lower()}; "
                        f"the car is at {_pct(soc)} ({_pct(low)}–{_pct(high)}).")
    # In the restart wait: say when it'll reconnect, if it would start once the wait's over
    if not rested and i.inactive_for is not None:
        after = _decide(replace(i, inactive_for=wait), t)
        if after.action == "start":
            left = max(0, round(wait - i.inactive_for))
            return Decision(None, "restart_wait", f"Reconnecting car in {left} s",
                            f"The charger stopped {round(i.inactive_for)} s ago; it starts again in {left} s: "
                            f"{after.reason[0].lower()}{after.reason[1:]}")
    if only == "charge":
        return Decision(None, "charge_only_wait", "Charge only",
                        f"The car is at {_pct(soc)}. It's charge only for now: it starts when there's spare power "
                        f"to charge from{'' if soc < high - margin else ' and the car is below the maximum charge'}.")
    if only == "discharge":
        if retry_wait and house_needs:
            left = round((float(t["house_retry_s"]) - i.charge_stopped_ago) / 60)
            return Decision(None, "discharge_only_wait", "Discharge only",
                            f"The car is at {_pct(soc)}. It's discharge only for now; it charged when started for "
                            f"the house, so it's tried again once the house stops needing power and needs it "
                            f"again, or in {left} min.")
        return Decision(None, "discharge_only_wait", "Discharge only",
                        f"The car is at {_pct(soc)}. It's discharge only for now: it starts when the house needs "
                        f"power{'' if soc > low + margin else ' and the car is above the keep-at-least level'}.")
    if soc >= high - margin:
        if retry_wait and house_needs:
            left = round((float(t["house_retry_s"]) - i.charge_stopped_ago) / 60)
            return Decision(None, "held_high", "Held at the maximum charge",
                            f"The car is at {_pct(soc)}. It charged instead of discharging when started for "
                            f"the house, so it's started for the house again once the house stops needing "
                            f"power and needs it again, or in {left} min.")
        return Decision(None, "held_high", "Held at the maximum charge",
                        f"The car is at {_pct(soc)}: it starts again when the house needs power.")
    if soc <= low + margin:
        return Decision(None, "held_low", "Held at the keep-at-least level",
                        f"The car is at {_pct(soc)}: it starts again when there's spare power to charge from.")
    return Decision(None, "idle", "Idle", f"The car is at {_pct(soc)}.")
