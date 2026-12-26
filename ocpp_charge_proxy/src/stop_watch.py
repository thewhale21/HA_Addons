"""Supplier stops: a record of each time your supplier stops a session (RemoteStopTransaction),
and of how its plan changed while the car was plugged in, for troubleshooting.

Seen with Octopus (Dec 2026): in a 10:00-12:00 slot its plan split at 11:00 and it stopped the
session then, without starting the next part. A stop like that (with its own plan still
charging, and the schedule still plugged in) is logged as a warning with the plan as it was, and
watched: whether it starts again, and if not, warnings after 5 and 15 minutes and how it ended.

Kept in supplier_stops.json (the last STOPS_KEPT stops and PLAN_KEPT plan changes), shown in the
diagnostics bundle (/api/supplier_stops). `snapshot` (set by __main__) gives what's known now:
{"charger": {"state", "plugged_in"},
 "schedule": {"plugged_in_since", "next_unplug", "ready_time"},
 "supplier": {"entity_id", "state", "slots": [{"start", "end", "charge_kwh", "source"}]}}
(the supplier's slots one by one, not merged, as its integration lists them)."""
from __future__ import annotations

import datetime
import logging
import os
import time
from typing import Callable, Optional

from src import jsonfile
from src.timeutil import iso_utc as _iso

logger = logging.getLogger(__name__)

STOPS_KEPT = 30
PLAN_KEPT = 60
MARGIN_S = 120  # slots this close together are one stretch of the plan
NEAR_END_S = 5 * 60  # a stop with no more than this of its plan (or before the unplug) left is just the end of it
WARN_AFTER_MIN = (5, 15)  # still no session this long after a mid-plan stop: a warning
WATCH_MAX_S = 2 * 3600


def _ts(value) -> Optional[float]:
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _hm(t: Optional[float], seconds: bool = False) -> str:
    if t is None:
        return "?"
    return datetime.datetime.fromtimestamp(t).astimezone().strftime("%H:%M:%S" if seconds else "%H:%M")


def slots_text(slots: list) -> str:
    """"11:00–11:30 0.69 kWh SMART, ..." (or "none")."""
    out = []
    for s in slots or []:
        kwh = s.get("charge_kwh")
        out.append(f"{_hm(_ts(s.get('start')))}–{_hm(_ts(s.get('end')))}"
                   + (f" {abs(kwh):.2f} kWh" if isinstance(kwh, (int, float)) else "")
                   + (f" {s['source']}" if s.get("source") else ""))
    return ", ".join(out) or "none"


class StopWatch:
    def __init__(self, data_dir: Optional[str] = None, clock: Callable[[], float] = time.time,
                 snapshot: Optional[Callable[[], dict]] = None) -> None:
        self._path = os.path.join(data_dir, "supplier_stops.json") if data_dir else None
        self._clock = clock
        self.snapshot = snapshot or (lambda: {})
        self.stops: list = []
        self.plan_changes: list = []

        def use(data: dict) -> None:
            self.stops = [e for e in data.get("stops") or [] if isinstance(e, dict)][-STOPS_KEPT:]
            self.plan_changes = [e for e in data.get("plan_changes") or [] if isinstance(e, dict)][-PLAN_KEPT:]
        jsonfile.load(self._path, "supplier stops", use, backup=False)
        self._plan_sig: Optional[tuple] = None
        self._watch: Optional[dict] = None  # the mid-plan stop being watched
        self.nudge_info: Callable[[], Optional[dict]] = lambda: None  # (src/ready_nudge.py, set by __main__)

    # --- what's known now ---------------------------------------------------

    def _snap(self) -> dict:
        try:
            snap = self.snapshot() or {}
        except Exception:
            logger.debug("Supplier stops: no snapshot", exc_info=True)
            snap = {}
        return snap if isinstance(snap, dict) else {}

    @staticmethod
    def _running_on(snap: dict, t: float) -> list:
        """The supplier's slots still charging (or starting) MARGIN_S after `t`."""
        later = t + MARGIN_S
        return [s for s in (snap.get("supplier") or {}).get("slots") or []
                if (_ts(s.get("end")) or 0) > later and (_ts(s.get("start")) or later + 1) <= later]

    @staticmethod
    def _charging_until(running: list, snap: dict) -> Optional[float]:
        """When the stretch of its plan going on now ends: from the slots `running`, on through those that follow."""
        until = max((_ts(s.get("end")) or 0 for s in running), default=None)
        if until is None:
            return None
        for s in sorted((snap.get("supplier") or {}).get("slots") or [], key=lambda s: _ts(s.get("start")) or 0):
            if (_ts(s.get("start")) or until + MARGIN_S + 1) <= until + MARGIN_S:
                until = max(until, _ts(s.get("end")) or 0)
        return until

    @staticmethod
    def _plugged_on(snap: dict, t: float) -> bool:
        sched = snap.get("schedule") or {}
        unplug = _ts(sched.get("next_unplug"))
        return bool(sched.get("plugged_in_since")) and (unplug is None or unplug > t + NEAR_END_S)

    # --- events from the charger ---------------------------------------------

    def supplier_stopped(self, session: Optional[dict] = None) -> dict:
        """Your supplier sent RemoteStopTransaction. `session`: {"started", "energy_kwh"}."""
        now = self._clock()
        snap = self._snap()
        session = session or {}
        running = self._running_on(snap, now)
        until = self._charging_until(running, snap)
        mid = until is not None and until > now + NEAR_END_S and self._plugged_on(snap, now)
        started = _ts(session.get("started"))
        ev = {"at": _iso(now), "kind": "mid-plan" if mid else "stop",
              "session": {"started": session.get("started"), "energy_kwh": session.get("energy_kwh"),
                          "minutes": None if started is None else round((now - started) / 60, 1)},
              **snap, "outcome": None if mid else "stopped", "followups": []}
        self.stops = (self.stops + [ev])[-STOPS_KEPT:]
        slots = (snap.get("supplier") or {}).get("slots") or []
        energy = session.get("energy_kwh")
        what = (f" after {ev['session']['minutes']:.0f} min" if ev["session"]["minutes"] is not None else "") \
            + (f", {energy:.2f} kWh" if isinstance(energy, (int, float)) else "")
        if mid:
            unplug = _ts((snap.get("schedule") or {}).get("next_unplug"))
            logger.warning("Supplier stopped the session at %s%s, with its own plan still charging until %s "
                           "(its plan now: %s); the schedule has the car plugged in until %s. Watching for a new "
                           "session (Diagnostics bundle: supplier_stops)",
                           _hm(now, True), what, _hm(until), slots_text(slots), _hm(unplug) if unplug else "its next unplug")
            self._watch = {"at": now, "until": until, "warned": set(), "ev": ev}
        else:
            logger.info("Supplier stopped the session at %s%s (its plan: %s)", _hm(now, True), what, slots_text(slots))
            self._watch = None
        self._save()
        return ev

    def supplier_started(self) -> None:
        """Your supplier sent RemoteStartTransaction."""
        w = self._watch
        if w is None:
            return
        now = self._clock()
        mins = (now - w["at"]) / 60
        w["ev"]["outcome"] = f"started again after {mins:.1f} min"
        logger.info("Supplier started a new session %.1f min after it stopped one mid-plan", mins)
        self._watch = None
        self._save()

    # --- every half minute or so ----------------------------------------------

    def tick(self) -> None:
        snap = None
        now = self._clock()
        # The supplier's plan, while the car's plugged in: a change in its slots (not their kWh,
        # which its integration updates as it charges) is logged and kept
        charger = None
        try:
            snap = self._snap()
            charger = snap.get("charger") or {}
            if charger.get("plugged_in"):
                slots = (snap.get("supplier") or {}).get("slots") or []
                sig = tuple((s.get("start"), s.get("end"), s.get("source")) for s in slots)
                if self._plan_sig is not None and sig != self._plan_sig:
                    logger.info("Supplier plan changed: %s", slots_text(slots))
                    self.plan_changes = (self.plan_changes + [{"at": _iso(now), "slots": slots,
                                                               "charger": charger.get("state")}])[-PLAN_KEPT:]
                    if self._watch is not None:
                        self._watch["ev"]["followups"].append({"at": _iso(now), "plan": slots_text(slots)})
                    self._save()
                self._plan_sig = sig
            else:
                self._plan_sig = None
        except Exception:
            logger.debug("Supplier stops: plan check failed", exc_info=True)
        w = self._watch
        if w is None or snap is None:
            return
        ev = w["ev"]
        mins = (now - w["at"]) / 60
        if not charger.get("plugged_in"):
            ev["outcome"] = f"no new session; unplugged {mins:.0f} min after the stop"
            logger.info("Supplier stop at %s: no new session before it was unplugged (%.0f min later)", _hm(w["at"]), mins)
        elif not self._running_on(snap, now - MARGIN_S) and now >= w["until"]:
            ev["outcome"] = f"no new session; the supplier's plan ended {mins:.0f} min after the stop"
            logger.warning("Supplier stop at %s: it never started a new session; its plan ended at %s (%.0f min lost)",
                           _hm(w["at"]), _hm(w["until"]), (w["until"] - w["at"]) / 60)
        elif now - w["at"] > WATCH_MAX_S:
            ev["outcome"] = "no new session in 2 hours"
        else:
            for m in WARN_AFTER_MIN:
                if mins >= m and m not in w["warned"]:
                    w["warned"].add(m)
                    slots = (snap.get("supplier") or {}).get("slots") or []
                    ev["followups"].append({"at": _iso(now), "minutes": m, "charger": charger.get("state"),
                                            "plan": slots_text(slots)})
                    logger.warning("Still no session %d min after your supplier stopped one mid-plan (charger %s; "
                                   "its plan: %s)", m, charger.get("state") or "?", slots_text(slots))
                    self._save()
            return
        self._watch = None
        self._save()

    def note(self, followup: dict) -> None:
        """Something done after the latest stop (the ready time moved and put back, src/ready_nudge.py)."""
        if self.stops:
            self.stops[-1].setdefault("followups", []).append(followup)
            self._save()

    # --- kept -------------------------------------------------------------------

    def info(self) -> dict:
        """For the diagnostics bundle."""
        return {"stops": self.stops, "plan_changes": self.plan_changes, "ready_moved": self.nudge_info(),
                "watching": None if self._watch is None else {"since": _iso(self._watch["at"]),
                                                              "plan_until": _iso(self._watch["until"])}}

    def _save(self) -> None:
        if self._path:
            jsonfile.save(self._path, {"stops": self.stops, "plan_changes": self.plan_changes}, "supplier stops",
                          backup=False, quiet=True)
