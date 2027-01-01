"""Ready time nudge: when your supplier stops a session with its own plan still charging (a
mid-plan stop, src/stop_watch.py), its ready time is moved NUDGE_MIN minutes later so it plans
again, and put back once its plan has changed.

Seen with Octopus (Nov-Dec 2026): with an 11:30 ready time, a 10:00-11:30 plan split at 11:00
and it stopped the session then without starting the next part. Here the ready time goes to
12:00 and, once its plan changes (or after HOLD_MAX_S), back to 11:30.

- Only when the ready time comes within WITHIN_S (it's this stretch's, not tomorrow's), once per
  stop, never in read only mode (set_ready says so), and only to a time the supplier accepts.
- Kept at least HOLD_MIN_S, so the supplier sees it; put back when its plan changes after that,
  after HOLD_MAX_S anyway, or at once when the car's unplugged.
- If the ready time's been changed by something else meanwhile (its app, the schedule), it's
  left as it is. Kept in ready_nudge.json, so it's still put back after a restart.
- The plan check (src/plan_check.py) takes the supplier's slots to the moved time as to the
  original while it's moved, and after it's put back until the supplier plans again (its plan
  changes) or AFTER_MAX_S: it planned to the moved time, as asked, and needs a moment to plan
  back to the original.
"""
from __future__ import annotations

import datetime
import logging
import os
import time
from typing import Awaitable, Callable, Optional

from src import jsonfile

logger = logging.getLogger(__name__)

NUDGE_MIN = 30
WITHIN_S = 3 * 3600
HOLD_MIN_S = 5 * 60
HOLD_MAX_S = 30 * 60
AFTER_MAX_S = 30 * 60  # after putting it back: slots to the moved time still taken as to the original until it plans again, at most this long
RETRY_S = 60
TRIES = 5


def _hhmm(value) -> Optional[str]:
    """"11:30" from "11:30" or "11:30:00"; None if it isn't a time."""
    s = str(value or "")[:5]
    if len(s) == 5 and s[2] == ":" and s[:2].isdigit() and s[3:].isdigit():
        return s
    return None


def next_at(hhmm: str, now: datetime.datetime) -> datetime.datetime:
    """The next time it's `hhmm` after `now` (today, else tomorrow)."""
    t = now.replace(hour=int(hhmm[:2]), minute=int(hhmm[3:]), second=0, microsecond=0)
    return t if t > now else t + datetime.timedelta(days=1)


class ReadyNudge:
    def __init__(self, data_dir: Optional[str] = None, clock: Callable[[], float] = time.time, *,
                 set_ready: Callable[[datetime.datetime], Awaitable[dict]],
                 current: Callable[[], Optional[str]],
                 plan_sig: Callable[[], list],
                 plugged: Callable[[], bool],
                 enabled: Callable[[], bool] = lambda: True,
                 note: Optional[Callable[[dict], None]] = None) -> None:
        """set_ready: sets the supplier's ready time for an unplug at that time (the latest it
        accepts at or before it), returns {"ready": "HH:MM"} or {"error"}. current: its ready time
        setting now ("HH:MM", None if unknown). plan_sig: its planned slots, to see a change.
        plugged: the car's plugged in. note: each step, for the supplier stops record."""
        self._path = os.path.join(data_dir, "ready_nudge.json") if data_dir else None
        self._clock = clock
        self._set_ready = set_ready
        self._current = current
        self._plan_sig = plan_sig
        self._plugged = plugged
        self._enabled = enabled
        self._note = note
        self.state: Optional[dict] = None  # {"original", "set", "at", "sig", "tries", "next_try"}
        self.after: Optional[dict] = None  # just put back: {"original_at", "set_at", "sig", "until"} (shown_slots)

        def use(data: dict) -> None:
            if _hhmm(data.get("original")) and _hhmm(data.get("set")) and isinstance(data.get("at"), (int, float)):
                self.state = data
        jsonfile.load(self._path, "ready time nudge", use, backup=False)

    def _now(self) -> datetime.datetime:
        return datetime.datetime.fromtimestamp(self._clock()).astimezone()

    def _sig(self) -> list:
        try:
            return [list(s) for s in self._plan_sig() or []]
        except Exception:
            logger.debug("Ready time nudge: no plan", exc_info=True)
            return []

    def _tell(self, text: str) -> None:
        if self._note is not None:
            try:
                self._note({"at": self._now().isoformat(timespec="seconds"), "ready_time": text})
            except Exception:
                logger.debug("Ready time nudge: not noted", exc_info=True)

    @property
    def active(self) -> bool:
        return self.state is not None

    def shown_slots(self, slots: list) -> list:
        """The supplier's slots as the schedule's plan check should see them: while nudged, one
        that ends after the original ready time, up to the moved one (the supplier planning to the
        moved time, as asked), as if it ended at the original (2.139.1: it was reported as past
        the schedule's unplug)."""
        st = self.state or self._after() or {}
        try:
            orig = datetime.datetime.fromisoformat(st["original_at"])
            moved = datetime.datetime.fromisoformat(st["set_at"])
        except (KeyError, TypeError, ValueError):
            return slots
        out = []
        for s in slots or []:
            try:
                end = datetime.datetime.fromisoformat(str(s.get("end")).replace("Z", "+00:00"))
            except ValueError:
                out.append(s)
                continue
            out.append({**s, "end": orig.isoformat()} if orig < end <= moved else s)
        return out

    def shown_plan(self, plan: dict) -> dict:
        """The supplier's plan as the schedule's plan check should see it: while the ready time's moved,
        and after it's put back until the supplier plans again (2.145.2: only while it was moved, so
        2.143.1's wait after it never happened)."""
        if not plan.get("found") or (self.state is None and self._after() is None):
            return plan
        return {**plan, "supplier_ready": self.shown_ready(plan.get("supplier_ready")),
                "slots": self.shown_slots(plan.get("slots") or [])}

    def _after(self) -> Optional[dict]:
        """Just put back, and the supplier hasn't planned again yet (its plan's the one it had
        then): its slots to the moved time are still the plan it made for it."""
        a = self.after
        if a is None:
            return None
        if self._clock() >= a["until"] or self._sig() != a["sig"]:
            self.after = None
            return None
        return a

    def shown_ready(self, value):
        """The supplier's ready time as the schedule's plan check should see it: while nudged,
        the one it was (so the nudge isn't reported as the ready time changed in its app)."""
        if self.state is not None and _hhmm(value) == self.state["set"]:
            return self.state["original"]
        return value

    # --- after a mid-plan stop ---------------------------------------------------

    async def stopped(self) -> Optional[dict]:
        """Your supplier stopped a session with its plan still charging: move its ready time later."""
        if self.state is not None or not self._enabled():
            return None
        original = _hhmm(self._current())
        if original is None:
            logger.info("Supplier stopped mid-plan: its ready time isn't known, so it isn't moved")
            return None
        now = self._now()
        at = next_at(original, now)
        if (at - now).total_seconds() > WITHIN_S:
            logger.info("Supplier stopped mid-plan: its ready time (%s) isn't for a while, so it isn't moved", original)
            return None
        res = await self._set_ready(at + datetime.timedelta(minutes=NUDGE_MIN)) or {}
        if res.get("error"):
            logger.info("Supplier stopped mid-plan: the ready time wasn't moved (%s)", res["error"])
            self._tell(f"not moved: {res['error']}")
            return None
        moved = _hhmm(res.get("ready"))
        if moved is None or moved == original:
            logger.info("Supplier stopped mid-plan: it accepts no ready time later than %s, so it isn't moved", original)
            return None
        moved_at = next_at(moved, at - datetime.timedelta(minutes=1))
        self.state = {"original": original, "set": moved, "at": self._clock(), "sig": self._sig(),
                      "tries": 0, "next_try": 0,
                      # (when each falls: the plan check takes a slot to the moved one as to the original)
                      "original_at": at.isoformat(), "set_at": moved_at.isoformat()}
        self._save()
        logger.info("Supplier stopped mid-plan: ready time moved from %s to %s so it plans again; "
                    "put back once its plan changes", original, moved)
        self._tell(f"moved from {original} to {moved}")
        return self.state

    # --- every half minute or so ----------------------------------------------------

    async def tick(self) -> None:
        st = self.state
        if st is None:
            return
        now = self._clock()
        held = now - st["at"]
        try:
            plugged = bool(self._plugged())
        except Exception:
            plugged = True
        if not plugged:
            why = "the car was unplugged"
        elif self._sig() != st["sig"] and held >= HOLD_MIN_S:
            why = "its plan changed"
        elif held >= HOLD_MAX_S:
            why = f"its plan didn't change in {HOLD_MAX_S // 60} min"
        else:
            return
        if now < st.get("next_try", 0):
            return
        have = _hhmm(self._current())
        if have is not None and have != st["set"]:
            logger.info("Ready time: changed to %s meanwhile (not by the add-on), so it's left as it is, not put back to %s",
                        have, st["original"])
            self._tell(f"changed to {have} meanwhile, left as it is")
            return self._done()
        res = await self._set_ready(next_at(st["original"], self._now())) or {}
        if res.get("error") and res.get("away"):  # (Home Assistant's restarting: not one of the tries)
            st["next_try"] = now + 60
            self._save()
            return
        if res.get("error"):
            st["tries"] = st.get("tries", 0) + 1
            if st["tries"] >= TRIES:
                logger.warning("Couldn't put your supplier's ready time back to %s (%s): it's still %s, set it in its app",
                               st["original"], res["error"], st["set"])
                self._tell(f"not put back to {st['original']}: {res['error']}")
                return self._done()
            st["next_try"] = now + RETRY_S
            self._save()
            return
        logger.info("Ready time put back to %s (%s, %.0f min after it was moved)", st["original"], why, held / 60)
        self._tell(f"put back to {st['original']} ({why})")
        if plugged and st.get("original_at") and st.get("set_at"):
            # (2.143.1: put back at 20:05, Octopus's plan still ran to the moved 21:00 for a moment and
            # the plan check warned it was past the 20:30 unplug: not till it's planned again)
            self.after = {"original_at": st["original_at"], "set_at": st["set_at"], "sig": self._sig(),
                          "until": now + AFTER_MAX_S}
        self._done()

    def _done(self) -> None:
        self.state = None
        self._save()

    def info(self) -> Optional[dict]:
        """For the diagnostics bundle."""
        st = self.state
        return None if st is None else {"original": st["original"], "set": st["set"],
                                        "since": datetime.datetime.fromtimestamp(st["at"]).astimezone().isoformat(timespec="seconds")}

    def _save(self) -> None:
        if self._path:
            jsonfile.save(self._path, self.state or {}, "ready time nudge", backup=False, quiet=True)
