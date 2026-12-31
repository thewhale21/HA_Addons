"""How well the panels do: against the weather, against each other, and where shade falls.

Worked out from the history (src/store.py) for each day, once, and kept in memory:

- Expected: what the panels, by their rated watts, should make in that day's weather (src/weather.py) for
  the way each string faces, less when they're hot, with nothing in the way. Performance is what they made
  as a share of it. The way each string faces is learned from its own readings, unless it's set.
- Shade: at each reading (every 15 minutes), how far a panel is below what the best of its string makes
  just then, allowing for what it can do when nothing's in the way. Where a whole string is in shade its
  panels agree with each other: that's found from the places in the sky where, even in clear weather, the
  string never makes what it should.
- Health: a panel in shade is low only while the shade's on it; a failing one is low all day. So what's
  compared is each panel's *best* part of the day with its string's, against what it usually is; and as
  in winter shade can last all day, it has to be low when it's cloudy too, when nothing casts a shadow.

Panels are compared within their string, taken to face the same way; a string over two sides of a roof (its
panels' middle of the day well apart) is taken as two."""
from __future__ import annotations

import bisect
import datetime
import logging
import math
import statistics
import threading
import time
from array import array
from functools import wraps
from typing import Callable, Optional

from src import sun

logger = logging.getLogger(__name__)

STEP_MIN = 15
NAN = float("nan")
CLEAR_DNI = 250.0  # W/m2 straight from the sun: shadows are sharp
DULL = 0.12  # with less of the light than this straight from the sun there are none: panels side by side
# should make the same
LOW_SUN = 5.0  # degrees: below it neither the weather nor the horizon is worth comparing
BIN_AZ, BIN_EL = 5, 5  # the map of the sky, degrees
BIN_MIN = 3  # readings for a place in the sky to count
SENSITIVITY = {"low": 0.35, "normal": 0.22, "high": 0.13}  # how far below its usual a panel's best has to be
DEFAULT_TILT = 35
SIDES_MIN = 75  # minutes between the middles of two sides' days (east and west are two hours or more apart)
FIT_MIN = 150  # clear readings to learn a string's direction from


def _median(v):
    return statistics.median(v) if v else None


def _q(v, q):
    """The value a share q of them are below."""
    if not v:
        return None
    s = sorted(v)
    return s[min(len(s) - 1, int(q * len(s)))]


def _usual_best(v: list) -> Optional[float]:
    """What a panel's best days are when it's well: the middle of its best months, so that one that's been
    failing for a while isn't taken as being like that."""
    v = [x for x in v if x > 0.4]
    if len(v) < 5:
        return None
    n = max(1, len(v) // 25)
    months = sorted((_median(v[k * len(v) // n:(k + 1) * len(v) // n]) for k in range(n)), reverse=True)
    return months[1] if len(months) >= 6 else months[0]


def _locked(f):
    @wraps(f)
    def call(self, *args, **kwargs):
        with self.lock:
            return f(self, *args, **kwargs)
    return call


def _mins(ts: str) -> int:
    return int(ts[11:13]) * 60 + int(ts[14:16])


class Site:
    """The system: its panels in their strings, where it is and which way each string faces."""

    def __init__(self, panels: list, place: Optional[tuple] = None, zone=None, planes: Optional[dict] = None) -> None:
        self.panels = [p for p in panels if p.get("id") is not None]
        self.ids = [int(p["id"]) for p in self.panels]
        self.watts = [float(p.get("watts") or 400.0) for p in self.panels]
        self.group = [str(p.get("string") or "All") for p in self.panels]
        self.groups = list(dict.fromkeys(self.group))
        self.of = {g: [i for i, x in enumerate(self.group) if x == g] for g in self.groups}
        self.kw = {g: sum(self.watts[i] for i in ix) / 1000.0 for g, ix in self.of.items()}
        self.place, self.zone = place, zone
        self.set_planes = {g: (float(v["facing"]), float(v["tilt"])) for g, v in (planes or {}).items() if g in self.of}
        self.planes: dict = dict(self.set_planes)

    def key(self) -> str:
        return repr((self.ids, self.watts, self.group, self.place, str(self.zone), sorted(self.planes.items())))

    def utc(self, day: str, minute: int) -> float:
        d = datetime.datetime.fromisoformat(day) + datetime.timedelta(minutes=minute)
        return (d.replace(tzinfo=self.zone) if self.zone else d.astimezone()).timestamp()


def sides(panels: list, days: dict, one=()) -> list:
    """The panels with a string over two (or three) sides of a roof made into that many: `days` is each
    panel's middle of the day and its power through it, as by day_middles.
    `one`: the strings known to be on one side."""
    out, by = [dict(p) for p in panels], {}
    middles, shapes = {i: d[0] for i, d in days.items()}, {i: d[1] for i, d in days.items()}
    for p in out:
        by.setdefault(p.get("string"), []).append(p)
    for name, group in by.items():
        have = sorted((p for p in group if middles.get(p["id"]) is not None), key=lambda p: middles[p["id"]])
        cuts = [n for n in range(1, len(have)) if middles[have[n]["id"]] - middles[have[n - 1]["id"]] > SIDES_MIN]
        if name in one or not cuts or len(cuts) > 2 or len(have) < len(group):
            continue
        parts = [have[x:y] for x, y in zip([0, *cuts], [*cuts, len(have)])]
        if not all(_each_leads(x, y, shapes) for x, y in zip(parts, parts[1:])):
            continue
        words = ("morning side", "afternoon side") if len(cuts) == 1 else ("morning side", "midday side", "afternoon side")
        for n, p in enumerate(have):
            p["string"] = f"{name or 'Panels'}, {words[sum(n >= c for c in cuts)]}"
    return out


def _each_leads(a: list, b: list, shapes: dict) -> bool:
    """Do the first panels make clearly more than the others at some times, and less at others? Two sides of a
    roof do; shade only ever makes some panels lower."""
    def mean(group, slot):
        v = [shapes[p["id"]].get(slot, 0.0) / (p.get("watts") or 400.0) for p in group]
        return sum(v) / len(v)

    slots = sorted({s for p in a + b for s in shapes[p["id"]]})
    pairs = [(mean(a, s), mean(b, s)) for s in slots]
    return sum(x > 0.05 and x > 1.25 * y for x, y in pairs) >= 3 and sum(y > 0.05 and y > 1.25 * x for x, y in pairs) >= 3


def day_middles(store, days: int = 40) -> dict:
    """{panel ID: (the middle of its day (minutes), {half an hour: its usual W then})} over its string's best days with readings through the day."""
    energy: dict = {}
    marks = store.day_marks()
    for day, _p, wh in store.panel_energy("0000", "9999"):
        if marks.get(day, "").count("/") > 1:
            energy[day] = energy.get(day, 0.0) + (wh or 0.0)
    out: dict = {}
    shape: dict = {}
    for day in sorted(energy, key=energy.get, reverse=True)[:days]:
        got: dict = {}
        for t, p, power, _r in store.panel_power(day):
            a = got.setdefault(p, [0.0, 0.0, 0])
            a[0] += power or 0.0
            a[1] += (power or 0.0) * _mins(t)
            a[2] += 1
            shape.setdefault(p, {}).setdefault(_mins(t) // 30, []).append(power or 0.0)
        for p, (total, moment, n) in got.items():
            if total > 0 and n >= 20:
                out.setdefault(p, []).append(moment / total)
    return {p: (_median(v), {s: sum(x) / len(x) for s, x in shape[p].items()}) for p, v in out.items() if len(v) >= 5}


class Day:
    """One day worked out. n: each reading's panels, one after another, as a share of their rated watts."""

    __slots__ = ("day", "wh", "expected", "minutes", "sky", "clear", "light", "n", "cold", "total", "system")

    def __init__(self, day: str) -> None:
        self.day = day
        self.wh: dict = {}  # panel's place -> Wh
        self.expected: Optional[dict] = None  # string -> Wh, or None (no weather)
        self.minutes = array("h")
        self.sky = array("f")  # azimuth, elevation at each reading
        self.clear = array("b")
        self.light = array("f")  # what each string should make at each reading (share of its rated watts), or nan
        self.n = array("f")
        self.cold = False
        self.total: Optional[float] = None  # the system's energy, where Tigo hasn't each panel's
        self.system = array("f")  # and its power every 15 minutes: minute, azimuth, elevation, clear?, what it should be, what it was (W)

    @property
    def made(self) -> float:
        return sum(self.wh.values()) if self.wh else self.total or 0.0


def work_out(store, site: Site, day: str, until: Optional[float] = None) -> Day:
    """The day from the store. until: only expected up to then (today)."""
    out = Day(day)
    place_of = {p: i for i, p in enumerate(site.ids)}
    for _d, p, wh in store.panel_energy(day, day):
        if p in place_of and wh is not None:
            out.wh[place_of[p]] = max(0.0, wh)
    if not out.wh:
        out.total = next((tot for _d, tot, *_ in store.system_energy(day, day) if tot is not None), None)
    start = site.utc(day, 0)
    hours = store.weather(start, start + 26 * 3600) if site.place else {}

    def weather_at(ts: float):
        return hours.get(int(-(-ts // 3600) * 3600))

    if hours and site.place and all(g in site.planes for g in site.groups):  # (a guess would only mislead)
        exp, known, sunny = {g: 0.0 for g in site.groups}, True, 0
        temps = []
        for m in range(0, 1440, STEP_MIN):
            ts = site.utc(day, m) + STEP_MIN * 30
            if until and ts > until:
                break
            az, el = sun.position(ts, *site.place)
            if el <= 0:
                continue
            w = weather_at(ts)
            if w is None:
                known = known and el < LOW_SUN  # (an hour missing while the sun's up: the day can't be compared)
                continue
            sunny += 1
            if w[3] is not None:
                temps.append(w[3])
            for g in site.groups:
                facing, tilt = site.planes[g]
                light, _ = sun.on_panel(az, el, w[0], w[1], w[2], facing, tilt)
                exp[g] += sun.per_watt(light, w[3]) * site.kw[g] * 1000.0 * STEP_MIN / 60.0
        if known and sunny:
            out.expected = exp
        out.cold = bool(temps) and _median(temps) < 2.0
    readings: dict = {}
    for t, p, power, _rec in store.panel_power(day):
        if p in place_of and power is not None:
            readings.setdefault(t, {})[place_of[p]] = power
    for t in sorted(readings):
        vals = readings[t]
        if len(vals) * 2 < len(site.ids) and sum(vals.values()) <= 0:
            continue
        m = _mins(t)
        out.minutes.append(m)
        ts = site.utc(day, m)
        w = weather_at(ts)
        if site.place:
            az, el = sun.position(ts, *site.place)
        else:
            az = el = NAN
        out.sky.extend((az, el))
        out.clear.append(1 if w and w[1] >= CLEAR_DNI and el >= LOW_SUN else -1 if w and el > 3 and w[1] * math.sin(el * sun.RAD) < DULL * w[0] else 0)
        for g in site.groups:
            if w and el > 0 and g in site.planes:
                facing, tilt = site.planes[g]
                light, beam = sun.on_panel(az, el, w[0], w[1], w[2], facing, tilt)
                # (with the sun behind the panels there's nothing for it to be shaded from)
                out.light.append(sun.per_watt(light, w[3]) if beam > 0.4 * light else -sun.per_watt(light, w[3]))
            else:
                out.light.append(NAN)
        for i, watts in enumerate(site.watts):
            v = vals.get(i)
            out.n.append(NAN if v is None else max(0.0, v) / watts)
    if len(out.minutes) < 8 and hours and site.place and all(g in site.planes for g in site.groups):
        rated = sum(site.watts)
        for m, power in store.system_quarters(day):
            ts = site.utc(day, m)
            w = weather_at(ts)
            az, el = sun.position(ts, *site.place)
            if not w or el < LOW_SUN:
                continue
            want = sum(sun.per_watt(sun.on_panel(az, el, w[0], w[1], w[2], *site.planes[g])[0], w[3]) * site.kw[g] * 1000 for g in site.groups)
            if want > 0.08 * rated:
                out.system.extend((m, az, el, 1 if w[1] >= CLEAR_DNI else 0, want, power))
    return out


def usual_plane(site: Site) -> tuple[float, float]:
    """A guess to show until it's known: towards the midday sun."""
    return (0.0 if site.place and site.place[0] < 0 else 180.0), float(DEFAULT_TILT)


def learn_plane(samples: list) -> Optional[tuple]:
    """(facing, tilt, how well it fits 0-1) for [(az, el, ghi, dni, dhi, temp, share of rated watts)] in clear
    weather: the slope whose light goes up and down as the string's power did."""
    if len(samples) < FIT_MIN:
        return None
    step = max(1, len(samples) // 1200)
    use = samples[::step]

    def error(facing, tilt, pts):
        xs = [sun.per_watt(sun.on_panel(s[0], s[1], s[2], s[3], s[4], facing, tilt)[0], s[5]) for s in pts]
        xx = sum(x * x for x in xs)
        if xx <= 0:
            return 1e9, 0.0, xs
        k = sum(x * s[6] for x, s in zip(xs, pts)) / xx
        # (over a few weeks, several slopes can fit nearly as well: rather the one that has the panels making a
        # usual share of what they should)
        return sum((s[6] - k * x) ** 2 for x, s in zip(xs, pts)) * (1 + 0.2 * ((k - 0.88) / 0.1) ** 2), k, xs

    best = None
    pts = use
    for turn in range(2):
        coarse = [(error(f, t, pts)[0], f, t) for f in range(0, 360, 20) for t in (10, 25, 40, 55, 75)]
        _, f0, t0 = min(coarse)
        fine = [(error((f0 + a) % 360, t0 + b, pts)[0], (f0 + a) % 360, t0 + b) for a in range(-15, 20, 5) for b in range(-10, 15, 5) if 5 <= t0 + b <= 90]
        _, f1, t1 = min(fine)
        _, k, xs = error(f1, t1, pts)
        best = (f1, t1, k, xs, pts)
        # (the times it's in shade say nothing about its slope: once more without those far below)
        keep = [s for x, s in zip(xs, pts) if s[6] >= 0.7 * k * x]
        if len(keep) < FIT_MIN / 2 or len(keep) == len(pts):
            break
        pts = keep
    f1, t1, k, xs, pts = best
    mean = sum(s[6] for s in pts) / len(pts)
    spread = sum((s[6] - mean) ** 2 for s in pts) or 1e-9
    fit = 1 - sum((s[6] - k * x) ** 2 for x, s in zip(xs, pts)) / spread
    return float(f1), float(t1), max(0.0, min(1.0, fit))


def _fit(xs: list, ys: list) -> float:
    """How far k * xs is from ys with the best k, a usual k being likelier."""
    xx = sum(x * x for x in xs)
    if xx <= 0:
        return 1e9
    k = sum(x * y for x, y in zip(xs, ys)) / xx
    return sum((y - k * x) ** 2 for x, y in zip(xs, ys)) * (1 + 0.2 * ((k - 0.88) / 0.1) ** 2)


def _shine(s: list, facing: float, tilt: float) -> list:
    return [sun.per_watt(sun.on_panel(p[0], p[1], p[2], p[3], p[4], facing, tilt)[0], p[5]) for p in s]


def plane_error(samples: list, facing: float, tilt: float) -> float:
    s = samples[::max(1, len(samples) // 500)]
    return _fit(_shine(s, facing, tilt), [p[6] for p in s]) / max(1, len(s))


def learn_two(samples: list, parts: list) -> Optional[tuple]:
    """(facing, facing, tilt, how well it fits 0-1, error) for a system on two sides of a roof of the same slope, from its
    whole power; parts: each side's share of the rated watts."""
    s = samples[::max(1, len(samples) // 500)]
    best = None
    for turn in range(2):
        ys, shine = [p[6] for p in s], {}

        def light(f, t):
            f %= 360
            if (f, t) not in shine:
                shine[f, t] = _shine(s, f, t)
            return shine[f, t]

        def error(a, b, t):
            return _fit([parts[0] * x + parts[1] * y for x, y in zip(light(a, t), light(b, t))], ys)

        even = abs(parts[0] - parts[1]) < 0.02
        found = min((error(a, b, t), a, b, t) for t in (15, 30, 45) for a in range(0, 360, 20) for b in range(a if even else 0, 360, 20))
        for step in (10, 5):
            _e, a, b, t = found
            found = min((error(a + x, b + y, t + z), a + x, b + y, t + z) for x in (-step, 0, step) for y in (-step, 0, step) for z in (-step, 0, step) if 5 <= t + z <= 80)
        e, a, b, t = found
        xs = [parts[0] * x + parts[1] * y for x, y in zip(light(a, t), light(b, t))]
        k = sum(x * y for x, y in zip(xs, ys)) / (sum(x * x for x in xs) or 1)
        mean = sum(ys) / len(ys)
        fit = 1 - sum((y - k * x) ** 2 for x, y in zip(xs, ys)) / (sum((y - mean) ** 2 for y in ys) or 1)
        best = (a % 360, b % 360, t, max(0.0, min(1.0, fit)), e / len(s))
        keep = [p for p, x in zip(s, xs) if p[6] >= 0.7 * k * x]  # (once more without the times in shade)
        if len(keep) < FIT_MIN / 2 or len(keep) == len(s):
            break
        s = keep
    return tuple(float(v) for v in best)


class Insights:
    """All the days, worked out and kept. update() does what's changed (in a thread: it takes a while the
    first time); the rest read it."""

    def __init__(self, store, today: Callable[[], str]) -> None:
        self.store, self._today = store, today
        self.site: Optional[Site] = None
        self.days: dict = {}  # day -> Day
        self._marks: dict = {}
        self._key = ""
        self.fits: dict = {}  # string -> (facing, tilt, fit)
        self.version = 0
        self.result: dict = {}  # what second() found
        self.progress: Optional[tuple] = None  # (days done, days) while it's working
        self._cache: dict = {}
        self._learned: tuple = ("", 0)  # when, and from how many days
        self._day = ""
        self._system_scale: Optional[float] = None
        self.lock = threading.RLock()  # (what's below is read from the page's threads while this one works)

    # --- the first pass: each day by itself ---------------------------------------------

    def update(self, site: Site, stop: Callable[[], bool] = lambda: False) -> bool:
        """Works out the days that are new or have changed. True if anything has."""
        today = self._today()
        marks = {d: m for d, m in self.store.day_marks().items() if d <= today}
        weather = self._weather_marks() if site.place else {}
        same = self.site is not None and (self.site.place, self.site.ids, self.site.group) == (site.place, site.ids, site.group)
        if site.place and any(g not in site.set_planes for g in site.groups):
            # (learned once there's enough, and again when there's a good deal more to learn from)
            # (days with each panel's readings say more than those with only the system's)
            much = sum(3 if m.count("/") > 1 else 1 for d, m in marks.items() if d in weather)
            missing = any(g not in self.fits for g in site.groups)
            if not same or much >= 1.3 * self._learned[1] + 1 or missing and (self._learned[0] != today or much >= self._learned[1] + 9):
                if not same:
                    self.fits = {}
                self.fits.update(self._learn(site, sorted(marks)))
                self._learned = (today, much)
        site.planes = {**{g: v[:2] for g, v in self.fits.items() if g in site.of}, **site.set_planes}
        key = site.key()
        fresh = key != self._key
        days, done = ({}, {}) if fresh else (dict(self.days), dict(self._marks))
        todo = [d for d in sorted(marks) if done.get(d) != (marks[d], weather.get(d)) or d == today]
        gone = [d for d in days if d not in marks]
        for d in gone:
            del days[d]
        changed = bool(gone)
        for n, d in enumerate(todo):
            if stop():
                break
            if len(todo) > 20:
                self.progress = (n, len(todo))
            days[d] = work_out(self.store, site, d, until=time.time() if d == today and site.place else None)
            done[d] = (marks[d], weather.get(d))
            changed = changed or d != today
            time.sleep(0.001)  # (the page and the readings come first)
        self.progress = None
        with self.lock:
            new_day = self._day != today
            self.days, self._marks, self._key, self.site, self._day = days, done, key, site, today
            if changed or fresh or new_day or not self.result:
                self._second()
                self.version += 1
                self._cache = {}
        return changed or fresh or new_day

    def _weather_marks(self) -> dict:
        out: dict = {}
        for day, n, s in self.store._read("SELECT DATE(ts - 1, 'unixepoch'), COUNT(*), ROUND(SUM(ghi) + SUM(kind) * 1000, 0) FROM weather GROUP BY 1"):
            out[day] = f"{n}/{s}"
        return out

    def _learn(self, site: Site, days: list) -> dict:
        """Each string's facing and tilt from its clear readings."""
        samples: dict = {g: [] for g in site.groups}
        span: dict = {g: [] for g in site.groups}
        place_of = {p: i for i, p in enumerate(site.ids)}
        for d in days[-500:]:
            rows: dict = {}
            for t, p, power, _r in self.store.panel_power(d):
                if p in place_of and power is not None:
                    rows.setdefault(t, {})[place_of[p]] = power
            if not rows:
                continue
            start = site.utc(d, 0)
            hours = self.store.weather(start, start + 26 * 3600)
            if not hours:
                continue
            for t, vals in rows.items():
                ts = site.utc(d, _mins(t))
                w = hours.get(int(-(-ts // 3600) * 3600))
                if not w or w[1] < CLEAR_DNI:
                    continue
                az, el = sun.position(ts, *site.place)
                if el < 10:
                    continue
                for g, ix in site.of.items():
                    have = sorted(vals[i] / site.watts[i] for i in ix if i in vals)
                    if have and have[-1] > 0.02:
                        span[g] = [span[g][0] if span[g] else d, d]
                        samples[g].append((az, el, w[0], w[1], w[2], w[3], have[-2] if len(have) > 3 else have[-1]))
            time.sleep(0.001)
        out = {}
        # (a few weeks of one season leave the slope open: the system's power has all of them)
        wide = all(x and (datetime.date.fromisoformat(x[1]) - datetime.date.fromisoformat(x[0])).days >= 120 for x in span.values())
        whole = {} if wide else self._learn_whole(site, days, samples)
        for g, s in samples.items():
            fit = whole.get(g) or learn_plane(s)
            if fit and fit[2] >= 0.35:
                out[g] = fit
                logger.info("%s faces about %d degrees at a tilt of about %d (fit %.0f%%)", g, *fit[:2], fit[2] * 100)
        return out

    def _learn_whole(self, site: Site, days: list, samples: dict) -> dict:
        """Each string's facing and tilt from the whole system's power, which Tigo has from the first day: one way
        for all of them, or two for two strings. `samples`: each string's own, to tell which is which."""
        rated, all_ = sum(site.watts), []
        for d in days[-400:]:
            start = site.utc(d, 0)
            hours = self.store.weather(start, start + 26 * 3600)
            for m, power in self.store.system_quarters(d) if hours else ():
                ts = site.utc(d, m)
                w = hours.get(int(-(-ts // 3600) * 3600))
                if w and w[1] >= CLEAR_DNI:
                    az, el = sun.position(ts, *site.place)
                    if el >= 8:
                        all_.append((az, el, w[0], w[1], w[2], w[3], power / rated, d))
            time.sleep(0.001)
        if len(all_) < FIT_MIN or (datetime.date.fromisoformat(all_[-1][7]) - datetime.date.fromisoformat(all_[0][7])).days < 60:
            return {}
        one = learn_plane(all_)
        if not one:
            return {}
        if len(site.groups) == 2:
            two = learn_two(all_, [site.kw[g] / sum(site.kw.values()) for g in site.groups])
            if two and two[4] < 0.7 * plane_error(all_, one[0], one[1]):
                a, b = site.groups
                ways = [((two[0], two[2]), (two[1], two[2])), ((two[1], two[2]), (two[0], two[2]))]
                if len(samples[a]) < 4 or len(samples[b]) < 4:
                    return {}  # (which is which isn't known yet)
                p = min(ways, key=lambda w: plane_error(samples[a], *w[0]) + plane_error(samples[b], *w[1]))
                return {a: (*p[0], two[3]), b: (*p[1], two[3])}
        return {g: one for g in site.groups} if one[2] >= 0.6 else {}

    # --- keeping it over a restart ------------------------------------------------------------

    @staticmethod
    def _code() -> str:
        """Changes when what's worked out could: the kept days are only good for the same code."""
        import hashlib
        import os

        here = os.path.dirname(os.path.abspath(__file__))
        return hashlib.sha256(b"".join(open(os.path.join(here, f), "rb").read() for f in ("insights.py", "sun.py"))).hexdigest()

    def save(self, path: str) -> None:
        import os
        import pickle

        with self.lock:
            data = pickle.dumps({"code": self._code(), "days": self.days, "marks": self._marks, "key": self._key, "fits": self.fits,
                                 "learned": self._learned, "site": self.site}, protocol=4)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)

    def load(self, path: str) -> bool:
        """The days worked out before the restart (in the add-on's own folder). False: work them out again."""
        import pickle

        try:
            with open(path, "rb") as f:
                data = pickle.load(f)
            if data["code"] != self._code():
                return False
            self.days, self._marks, self._key, self.fits = data["days"], data["marks"], data["key"], data["fits"]
            self._learned, self.site = data["learned"], data["site"]
            return True
        except FileNotFoundError:
            return False
        except Exception:
            logger.info("What was worked out before the restart is unreadable: working it out again")
            self.days, self._marks, self._key, self.fits, self.site = {}, {}, "", {}, None
            return False

    # --- the second pass: what a panel can do, and where shade comes from --------------------

    def _reference(self, d: Day, r: int, ix: list, can: Optional[list] = None) -> Optional[float]:
        """What the best of a string's panels make at reading r: the second best where there are enough (one
        odd reading mustn't set the mark for the rest)."""
        k = len(self.site.ids)
        vals = []
        for i in ix:
            v = d.n[r * k + i]
            if v == v:
                vals.append(v / can[i] if can else v)
        if len(vals) < 2:
            return vals[0] if vals else None
        vals.sort()
        return vals[-2] if len(vals) >= 4 else vals[-1]

    def _second(self) -> dict:
        site = self.site
        k, G = len(site.ids), len(site.groups)
        today = self._today()
        past = [self.days[d] for d in sorted(self.days) if d < today]
        high = [d.system[n + 5] / d.system[n + 4] for d in past for n in range(0, len(d.system), 6)
                if d.system[n + 3] and d.system[n + 2] >= 15 and d.system[n + 4] > 0]
        self._system_scale = min(1.3, max(0.5, _q(high, 0.6))) if len(high) >= 40 else None
        # Each panel's best part of each day, next to its string's
        best: dict = {}  # day -> [ratio or None for each panel]
        dull: dict = {}  # day -> [its ratios while it was cloudy, for each panel]
        for d in past:
            row: list = [None] * k
            cloudy: list = [[] for _ in range(k)]
            for ix in site.of.values():
                if len(ix) < 2:
                    continue
                ratios: list = [[] for _ in ix]
                refs = [self._reference(d, r, ix) or 0.0 for r in range(len(d.minutes))]
                bright = min(0.12, max(0.03, 0.4 * max(refs, default=0.0)))  # (the best of a dull winter's day counts too)
                for r in range(len(d.minutes)):
                    ref = self._reference(d, r, ix)
                    if ref is not None and ref >= 0.03 and d.clear[r] == -1:
                        for i in ix:
                            v = d.n[r * k + i]
                            if v == v:
                                cloudy[i].append(v / ref)
                    if ref is None or ref < bright:
                        continue
                    for j, i in enumerate(ix):
                        v = d.n[r * k + i]
                        if v == v:
                            ratios[j].append(v / ref)
                for j, i in enumerate(ix):
                    if len(ratios[j]) >= 6:
                        row[i] = _q(ratios[j], 0.85)
            best[d.day] = row
            dull[d.day] = cloudy
        can = []
        for i in range(k):
            v = _usual_best([row[i] for row in best.values() if row[i] is not None])
            can.append(min(1.1, max(0.6, v)) if v else 1.0)
        # Where, in clear weather, a whole string never makes what it should
        scale, blocked = {}, {}
        for gi, g in enumerate(site.groups):
            ix = site.of[g]
            pts = []
            for d in past:
                for r in range(len(d.minutes)):
                    m = d.light[r * G + gi]
                    if d.clear[r] != 1 or not m > 0.08:
                        continue
                    ref = self._reference(d, r, ix, can)
                    if ref is not None:
                        pts.append((d.sky[2 * r], d.sky[2 * r + 1], ref / m))
            high = [p[2] for p in pts if p[1] >= 15]
            scale[g] = min(1.3, max(0.55, _q(high, 0.7))) if len(high) >= 40 else None
            bins: dict = {}
            if scale[g]:
                for az, el, v in pts:
                    bins.setdefault((int(az // BIN_AZ), int(el // BIN_EL)), []).append(v / scale[g])
            blocked[g] = {b: _q(v, 0.8) for b, v in bins.items() if len(v) >= BIN_MIN}
        self._can, self._scale, self._blocked = can, scale, blocked
        self.result = {"best": best, "dull": dull, "order": [d.day for d in past]}
        # Each panel's day: what it lost to shade
        faults = self._faults(best)
        self.result["days"] = {d.day: self._losses(d, faults[d.day]) for d in past}
        return self.result

    def _cloudy(self, i: int, day: str, back: int = 10, on: int = 0) -> Optional[float]:
        """A panel next to its string while it was cloudy, over the days up to `day`: None without enough readings."""
        order, dull = self.result["order"], self.result["dull"]
        at = bisect.bisect_right(order, day)
        v = [x for d in order[max(0, at - back):at + on] for x in dull[d][i]]
        return _median(v) if len(v) >= 12 else None

    def _failing(self, i: int, day: str, best: Optional[float], below: float, on: int = 0) -> Optional[bool]:
        """Is a panel this low that day (its best part, next to its string's) because of the panel, not shade?
        None: it can't be told from the days around it."""
        if best is None or best >= below:
            return False
        c = self._cloudy(i, day, on=on)
        if c is not None:
            return c < below
        # (no cloudy weather to go by: nothing shades a panel all day with the sun high)
        d = self.days[day]
        if not self.site.place or max((d.sky[2 * r + 1] for r in range(len(d.minutes))), default=0) > 35:
            return True
        return None

    def _faults(self, best: dict) -> dict:
        """{day: the panels failing that day}. Where it can't be told, as on the nearest low day where it can."""
        order = self.result["order"]
        out: dict = {d: set() for d in order}
        for i in range(len(self.site.ids)):
            below = 0.75 * self._can[i]
            low = [n for n, d in enumerate(order) if best[d][i] is not None and best[d][i] < below]
            said = {n: self._failing(i, order[n], best[order[n]][i], below, on=7) for n in low}
            known = [n for n in low if said[n] is not None]
            for n in low:
                v = said[n]
                if v is None and known:
                    near = min(known, key=lambda k: abs(k - n))
                    v = said[near] if abs(near - n) <= 30 else None
                if v:
                    out[order[n]].add(i)
        return out

    def _open(self, d: Day, r: int, gi: int, g: str, ix: list) -> Optional[float]:
        """What the string's panels would make at reading r with nothing in the way."""
        ref = self._reference(d, r, ix, self._can)
        if ref is None:
            return None
        m = d.light[r * len(self.site.groups) + gi]
        if d.clear[r] == 1 and m > 0.08 and self._scale.get(g):
            f = self._blocked[g].get((int(d.sky[2 * r] // BIN_AZ), int(d.sky[2 * r + 1] // BIN_EL)))
            if f is not None and f < 0.8:
                ref = max(ref, min(m * self._scale[g], 1.2))
        return ref

    def _losses(self, d: Day, faults: set) -> dict:
        """{"shade": [Wh or None for each panel], "fault": [...]}: None without enough readings that day."""
        site, k = self.site, len(self.site.ids)
        shade, fault = [None] * k, [None] * k
        n = len(d.minutes)
        if n < 8 or not d.made:
            return {"shade": shade, "fault": fault}
        # (each reading stands for the time to halfway to the ones next to it, 15 minutes at the most)
        span = []
        for r in range(n):
            a = d.minutes[r] - d.minutes[r - 1] if r else STEP_MIN
            b = d.minutes[r + 1] - d.minutes[r] if r + 1 < n else STEP_MIN
            span.append((min(a, STEP_MIN * 1.5) + min(b, STEP_MIN * 1.5)) / 2 / 60.0)
        read = [0.0] * k
        lost = [0.0] * k
        for gi, (g, ix) in enumerate(site.of.items()):
            for r in range(n):
                u = self._open(d, r, gi, g, ix)
                if u is None or u <= 0:
                    continue
                for i in ix:
                    v = d.n[r * k + i]
                    if v != v:
                        continue
                    read[i] += v * site.watts[i] * span[r]
                    gap = u * self._can[i] - v
                    if gap > 0.06 * u:
                        lost[i] += gap * site.watts[i] * span[r]
        have, all_ = sum(read), d.made
        if have < 0.6 * all_:
            return {"shade": shade, "fault": fault}  # (only part of the day's been read)
        for i in range(k):
            bad = i in faults or d.wh and not d.wh.get(i) and lost[i] > 50
            shade[i], fault[i] = (0.0, lost[i]) if bad else (lost[i], 0.0)
        return {"shade": shade, "fault": fault, "read": read}

    # --- performance ------------------------------------------------------------------------

    @_locked
    def day_rows(self, start: str, end: str) -> list[dict]:
        """Each day: what was made, what the weather allowed, and what was lost to what (Wh)."""
        out = []
        kwp = sum(self.site.kw.values()) if self.site else 0
        for day in sorted(self.days):
            if not start <= day <= end or not kwp:
                continue
            d = self.days[day]
            if not d.wh and d.total is None:
                continue
            r = (self.result.get("days") or {}).get(day) or {}
            total = lambda k: None if not r or any(v is None for v in r[k]) else sum(r[k])  # noqa: E731
            exp = sum(d.expected.values()) if d.expected else None
            out.append({"day": day, "made": d.made, "expected": exp, "shade": total("shade"), "fault": total("fault")})
        return out

    @_locked
    def usual(self, before: Optional[str] = None, days: int = 60) -> Optional[float]:
        """The share of what the weather allowed that's usually made: the middle of the last days."""
        end = before or self._today()
        start = (datetime.date.fromisoformat(end) - datetime.timedelta(days=days)).isoformat()
        kwp = sum(self.site.kw.values()) if self.site else 0
        v = [r["made"] / r["expected"] for r in self.day_rows(start, end) if r["day"] < end and r["expected"] and r["expected"] > 700 * kwp]
        return _median(v) if len(v) >= 5 else None

    @staticmethod
    def _sum(rows: list, kwp: float) -> dict:
        both = [r for r in rows if r["expected"]]
        known = [r for r in both if r["shade"] is not None]
        made, exp = sum(r["made"] for r in both), sum(r["expected"] for r in both)
        out = {"made": round(sum(r["made"] for r in rows)), "days": len(rows), "yield": round(sum(r["made"] for r in rows) / 1000 / kwp, 1) if kwp else None,
               "expected": round(exp) if both else None, "performance": round(made / exp, 4) if exp > 0 else None, "compared": len(both),
               "shade": None, "fault": None, "other": None, "shade_days": len(known)}
        if known:
            e, m = sum(r["expected"] for r in known), sum(r["made"] for r in known)
            sh, fa = sum(r["shade"] for r in known), sum(r["fault"] or 0 for r in known)
            # (as shares of what the weather allowed over the days that are known)
            out.update(shade=round(sh), fault=round(fa), other=round(e - m - sh - fa), known_expected=round(e))
        elif any(r["shade"] is not None for r in rows):
            known = [r for r in rows if r["shade"] is not None]
            out.update(shade=round(sum(r["shade"] for r in known)), fault=round(sum(r["fault"] or 0 for r in known)), shade_days=len(known))
        return out

    @_locked
    def performance(self, start: str, end: str) -> dict:
        """The page's Performance tab for a time: in total, by the month and by the day."""
        key = ("perf", start, end)
        if key in self._cache:
            return self._cache[key]
        kwp = sum(self.site.kw.values()) if self.site else 0
        rows = [r for r in self.day_rows(start, end) if r["day"] < self._today()]
        months: dict = {}
        for r in rows:
            months.setdefault(r["day"][:7], []).append(r)
        out = {"start": start, "end": end, "kwp": round(kwp, 3), "total": self._sum(rows, kwp),
               "months": [{"month": m, **self._sum(v, kwp)} for m, v in sorted(months.items())],
               "days": [{k: (round(v) if isinstance(v, float) else v) for k, v in r.items()} for r in rows],
               "usual": self.usual()}
        if rows:
            top = max(rows, key=lambda r: r["made"])
            out["best_day"] = {"day": top["day"], "made": round(top["made"])}
        self._cache[key] = out
        return out

    @_locked
    def years(self) -> list[dict]:
        """Each year's running total by the day of the year, and the change from the same days a year before,
        allowing for the weather."""
        today = self._today()
        rows = [r for r in self.day_rows("0000", "9999") if r["day"] < today]
        by: dict = {}
        for r in rows:
            by.setdefault(r["day"][:4], {})[r["day"][5:]] = r
        out = []
        for y, days in sorted(by.items()):
            run, line = 0.0, []
            for md in sorted(days):
                run += days[md]["made"]
                line.append([md, round(run)])
            old, change, same = by.get(str(int(y) - 1)) or {}, None, 0
            pairs = [(days[md], old[md]) for md in days if md in old and days[md]["expected"] and old[md]["expected"]]
            if len(pairs) >= 45:
                now = sum(a["made"] for a, _ in pairs) / sum(a["expected"] for a, _ in pairs)
                was = sum(b["made"] for _, b in pairs) / sum(b["expected"] for _, b in pairs)
                change, same = round(now / was - 1, 4), len(pairs)
            out.append({"year": y, "line": line, "made": round(run), "days": len(days), "change": change, "same_days": same})
        return out

    @_locked
    def today_so_far(self) -> dict:
        d = self.days.get(self._today())
        if not d or not self.site:
            return {"made": None, "expected": None, "usual": self.usual() if self.site else None}
        return {"made": round(d.made), "expected": round(sum(d.expected.values())) if d.expected else None, "usual": self.usual()}

    @_locked
    def forecast(self, days: int = 7) -> list[dict]:
        """Today and the next days: what the weather to come should bring, going by how the panels usually do."""
        site = self.site
        if not site or not site.place:
            return []
        usual = self.usual() or 0.8
        out = []
        for n in range(days):
            day = (datetime.date.fromisoformat(self._today()) + datetime.timedelta(days=n)).isoformat()
            d = work_out(_NoReadings(self.store), site, day)
            if d.expected is None:
                break
            out.append({"day": day, "wh": round(sum(d.expected.values()) * usual)})
        return out

    # --- shade ---------------------------------------------------------------------------------

    @_locked
    def shading(self, start: str, end: str, chosen: Optional[list] = None) -> dict:
        """Shade over a time for the panels chosen (all by default): the map of the sky, the time of day by the
        month, and what each panel lost."""
        site = self.site
        if not site or not self.result:
            return {"days": 0, "of": 0, "panels": [], "sky": [], "grid": [], "paths": [], "lost": None, "share": None, "has_sky": False}
        key = ("shade", start, end, tuple(sorted(chosen)) if chosen else None)
        if key in self._cache:
            return self._cache[key]
        k, G = len(site.ids), len(site.groups)
        pick = {i for i, p in enumerate(site.ids) if not chosen or p in chosen}
        rows = self.result.get("days") or {}
        lost, made, known, base = [0.0] * k, [0.0] * k, 0, 0
        sky: dict = {}
        grid: dict = {}
        for day in sorted(self.days):
            if not start <= day <= end or day >= self._today():
                continue
            d = self.days[day]
            base += 1
            res = rows.get(day)
            if not res or any(v is None for v in res["shade"]):
                continue
            known += 1
            for i in range(k):
                lost[i] += res["shade"][i]
                made[i] += (d.wh.get(i) or 0.0) if d.wh else res["read"][i]
            for gi, (g, ix) in enumerate(site.of.items()):
                use = [i for i in ix if i in pick and not res["fault"][i]]
                if not use:
                    continue
                for r in range(len(d.minutes)):
                    u = self._open(d, r, gi, g, ix)
                    if u is None or u < 0.04:
                        continue
                    a = b = 0.0
                    for i in use:
                        v = d.n[r * k + i]
                        if v == v:
                            a += min(v, u * self._can[i]) * site.watts[i]
                            b += u * self._can[i] * site.watts[i]
                    if b <= 0:
                        continue
                    cell = grid.setdefault((day[:7], d.minutes[r] // 30), [0.0, 0.0])
                    cell[0] += a
                    cell[1] += b
                    if d.clear[r] == 1 and d.light[r * G + gi] > 0:
                        b_ = (int(d.sky[2 * r] // BIN_AZ), int(d.sky[2 * r + 1] // BIN_EL))
                        c = sky.setdefault(b_, [0.0, 0.0, 0])
                        c[0] += a
                        c[1] += b
                        c[2] += 1
        coarse = 0
        if not chosen:
            coarse = self._system_shade(start, end, sky, grid)
        out = {"start": start, "end": end, "days": known, "of": base, "coarse": coarse,
               "panels": [{"id": site.ids[i], "lost": round(lost[i]), "made": round(made[i]),
                           "share": round(lost[i] / (lost[i] + made[i]), 4) if lost[i] + made[i] > 0 else None} for i in range(k)],
               "sky": [[az * BIN_AZ, el * BIN_EL, round(1 - c[0] / c[1], 3), c[2], *c[3:]] for (az, el), c in sorted(sky.items()) if c[2] >= 2],
               "bin": [BIN_AZ, BIN_EL], "has_sky": bool(site.place and self.store.weather_span()),
               "grid": [[m, s * 30, round(1 - c[0] / c[1], 3), round((c[1] - c[0]) / 4), *c[2:]] for (m, s), c in sorted(grid.items())]}
        s = [i for i in range(k) if i in pick]
        L, M = sum(lost[i] for i in s), sum(made[i] for i in s)
        out["lost"], out["share"] = round(L), round(L / (L + M), 4) if L + M > 0 else None
        out["paths"] = self._paths() if site.place else []
        self._cache[key] = out
        return out

    def _system_shade(self, start: str, end: str, sky: dict, grid: dict) -> int:
        """Fills in the parts of the sky and the months without each panel's readings from the whole system's power
        against the weather, on clear days: coarser, so it's by the middle of many readings, and small losses are
        left out. Marked with a 1 at the end. Returns how many days it went by."""
        scale = self._system_scale
        if not scale:
            return 0
        months = {m for m, _ in grid}
        bins, slots, days = {}, {}, 0
        for day in sorted(self.days):
            x = self.days[day].system
            if not start <= day <= end or not x or day >= self._today():
                continue
            days += 1
            for n in range(0, len(x), 6):
                minute, az, el, clear, want, got = x[n:n + 6]
                if clear and want > 0:
                    v = (got / (want * scale), want * scale)
                    bins.setdefault((int(az // BIN_AZ), int(el // BIN_EL)), []).append(v)
                    if day[:7] not in months:
                        slots.setdefault((day[:7], int(minute) // 30), []).append(v)
        for found, into, tail in ((bins, sky, True), (slots, grid, False)):
            for key, v in found.items():
                if key in into or len(v) < BIN_MIN:
                    continue
                lost = 1 - _median([a for a, _ in v])
                lost, all_ = (lost if lost >= 0.15 else 0.0), sum(b for _, b in v)
                into[key] = [all_ * (1 - lost), all_, *([len(v)] if tail else []), 1]
        return days

    def _paths(self) -> list:
        """The sun's way across the sky on the longest day, at the equinoxes and on the shortest."""
        year = self._today()[:4]
        out = []
        for name, md in (("June", "06-21"), ("March / September", "03-20"), ("December", "12-21")):
            line = []
            for m in range(0, 1440, 20):
                ts = self.site.utc(f"{year}-{md}", m)
                az, el = sun.position(ts, *self.site.place)
                if el > -1:
                    line.append([round(az, 1), round(max(0, el), 1), f"{m // 60:02d}:{m % 60:02d}"])
            line.sort()
            out.append({"name": name, "line": line})
        return out

    # --- health ---------------------------------------------------------------------------------

    @_locked
    def health(self, sensitivity: str = "normal") -> list[dict]:
        """Each panel: {"id", "status", "text", "since", "best" (now), "usual", "trend": [[day, best]...]}.
        status: ok, weak (low all day), stopped (nothing), silent (no readings), shade (nearly all day, or more than usual),
        watch (low, not known yet why), unknown."""
        site, today = self.site, self._today()
        if not site or not self.result:
            return []
        drop = SENSITIVITY.get(sensitivity, SENSITIVITY["normal"])
        best = self.result.get("best") or {}
        days = [d for d in sorted(best) if d < today]
        mid = {}  # day -> each string's middle energy per kWp
        for day in days[-400:]:
            d = self.days[day]
            for g, ix in site.of.items():
                v = [(d.wh.get(i) or 0.0) / site.watts[i] * 1000 for i in ix]
                mid[day, g] = _median(v)
        live = self._live_zero()
        out = []
        for i, pid in enumerate(site.ids):
            g = site.group[i]
            ix = site.of[g]
            row = {"id": pid, "status": "ok", "text": "Working as it should", "since": None, "best": None, "usual": None, "trend": []}
            out.append(row)
            use = [d for d in days if best[d][i] is not None]
            row["trend"] = [[d, round(best[d][i], 3)] for d in use[-365:]]
            if len(ix) < 2:
                row.update(status="unknown", text="It's the only panel in its string, so there's nothing beside it to compare it with")
                continue
            last = use[-5:]
            # What it usually does: the days before the last two weeks, or all of them while there are few
            older = [best[d][i] for d in use[:-14]]
            usual = _usual_best(older) if len(older) >= 10 else None
            row["usual"] = round(usual, 3) if usual else None
            level = usual if usual else 0.97
            row["best"] = round(_median([best[d][i] for d in last]), 3) if last else None
            sunny = [d for d in days[-40:] if (mid.get((d, g)) or 0) >= 250]  # (days its string made something)
            dead = lambda d: (self.days[d].wh.get(i) or 0.0) / site.watts[i] * 1000 < 0.05 * mid[d, g]  # noqa: E731
            ever = [(self.days[d].wh.get(i) or 0.0) / site.watts[i] * 1000 / mid[d, g] for d in days[-400:] if (mid.get((d, g)) or 0) >= 250]
            usually = _q(ever, 0.9)
            hardly = usually is not None and usually < 0.15  # (never did much: in shade, or never reported)
            old = bool(sunny) and dead(sunny[-1]) and not hardly
            if live.get(i) == "zero" and not old:
                row.update(status="stopped", text="Nothing from it today for 2 hours while the panels beside it are making power", since=today)
                continue
            if live.get(i) == "silent" and not old:
                row.update(status="silent", text="No readings from it today for 2 hours while the others are reporting", since=today)
                continue
            if hardly:
                row.update(status="shade", text="It hardly ever makes much next to the panels beside it")
                continue
            if old:
                since = sunny[-1]
                for d in reversed([d for d in days[-400:] if (mid.get((d, g)) or 0) >= 250]):
                    if not dead(d):
                        break
                    since = d
                gone = i not in self.days[sunny[-1]].wh
                row.update(status="silent" if gone else "stopped", since=since,
                           text="Tigo has no energy for it" if gone else "It made next to nothing while the panels beside it did")
                continue
            low = lambda d: best[d][i] < level * (1 - drop)  # noqa: E731
            if len(last) >= 3 and low(last[-1]) and sum(low(d) for d in last) >= 3:
                run = []  # the days it's been low, back to the first (one better day in between doesn't end it)
                for d in reversed(use):
                    if not low(d) and (len(run) < 2 or run[-1] != d and not low(use[max(0, use.index(d) - 1)])):
                        break
                    run.append(d)
                while run and not low(run[-1]):
                    run.pop()
                since, n = run[-1], len(run)
                order = self.result["order"]
                back = min(60, order.index(last[-1]) - order.index(since) + 1)
                c = self._cloudy(i, last[-1], back=back)
                if c is not None:
                    status = "weak" if c < level * (1 - drop) else "shade"
                elif n < 14:
                    status = "watch"
                else:  # (no cloudy weather to go by, or no weather at all)
                    status = "weak" if self._failing(i, last[-1], best[last[-1]][i], level * (1 - drop)) and all(low(d) for d in use[-14:]) else "watch"
                text = {"weak": f"Even at its best it makes {round(row['best'] * 100)}% of what the panels beside it do" + (f" (usually {round(usual * 100)}%)" if usual else ""),
                        "shade": "In shade for nearly all of the day, but fine when it's cloudy: nothing's wrong with the panel",
                        "watch": "Lower than usual lately: it isn't clear yet whether it's shade or the panel (cloudy weather will tell)"}[status]
                row.update(status=status, since=since, text=text)
                continue
            if len(use) < 5:
                row.update(self._by_energy(i, g, days, mid, drop))
                continue
            # Its best is fine, but its day isn't: something's in the way for longer than it was
            share = lambda d: (self.days[d].wh.get(i) or 0.0) / site.watts[i] * 1000 / mid[d, g]  # noqa: E731
            recent = [share(d) for d in sunny[-5:]]
            before = [share(d) for d in sunny[:-10]]
            if not (last and low(last[-1])) and len(recent) >= 4 and len(before) >= 10 and _median(recent) < 0.75 * _median(before):
                row.update(status="shade", since=sunny[-5], text="It's fine at its best, but in shade for more of the day than it was")
        return out

    def _by_energy(self, i: int, g: str, days: list, mid: dict, drop: float) -> dict:
        """A panel's health by each day's energy (which Tigo has from the start), while its readings through the
        day aren't in: coarser, as a shaded day looks like a weak one."""
        w = self.site.watts[i]
        pts = [(d, (self.days[d].wh.get(i) or 0.0) / w * 1000 / mid[d, g]) for d in days[-400:] if (mid.get((d, g)) or 0) >= 100]
        out = {"by": "energy", "trend": [[d, round(v, 3)] for d, v in pts]}
        if len(pts) < 5:
            return {**out, "status": "unknown", "text": "Not enough readings yet"}
        now = _median([v for _d, v in pts[-10:]])
        before = [v for _d, v in pts[:-10]][-60:]
        usual = _median(before) if len(before) >= 10 else None
        out.update(best=round(now, 3), usual=round(usual, 3) if usual else None, text="Judged by each day's energy, until its readings through the day are in")
        if usual and now < usual * (1 - drop):
            out.update(status="watch", since=pts[-10][0], text="Its share of the string's energy has dropped: its readings through the day will tell if that's shade")
        return out

    def _live_zero(self) -> dict:
        """The panels with nothing, or no readings, for the last 2 hours of today with the rest of their string working."""
        d = self.days.get(self._today())
        if not d or len(d.minutes) < 8:
            return {}
        k, out = len(self.site.ids), {}
        for ix in self.site.of.values():
            if len(ix) < 3:
                continue
            rs = [r for r in range(len(d.minutes)) if (self._reference(d, r, ix) or 0) >= 0.12][-8:]
            if len(rs) < 8 or d.minutes[rs[-1]] - d.minutes[rs[0]] < 100:
                continue
            for i in ix:
                v = [d.n[r * k + i] for r in rs]
                if all(x != x for x in v):
                    out[i] = "silent"
                elif all(x == x and x < 0.01 for x in v) and not self._usual_zero(i, ix, [d.minutes[r] for r in rs]):
                    out[i] = "zero"
        return out

    def _usual_zero(self, i: int, ix: list, minutes: list) -> bool:
        """Has a panel often made nothing at these times lately? (In deep shade its optimiser can let it drop out.)"""
        k, seen, none = len(self.site.ids), 0, 0
        for day in sorted(self.days)[-15:-1]:
            d = self.days[day]
            for r, m in enumerate(d.minutes):
                if minutes[0] <= m <= minutes[-1] and (self._reference(d, r, ix) or 0) >= 0.12:
                    seen += 1
                    none += d.n[r * k + i] < 0.01
        return seen >= 8 and none > 0.4 * seen

    @_locked
    def whole(self) -> list[dict]:
        """The system, or a string, making far less than the weather and its usual say: [{"id", "text", "since"}]."""
        site, today = self.site, self._today()
        if not site or not site.place:
            return []
        days = [self.days[d] for d in sorted(self.days) if d < today and self.days[d].expected]
        many = len(site.groups) > 1
        low: dict = {}
        for g in [*site.groups, None] if many else [None]:
            ix = site.of[g] if g else range(len(site.ids))
            kw = site.kw[g] if g else sum(site.kw.values())
            pts = []
            for d in days:
                if g and not d.wh:
                    continue
                e = d.expected[g] if g else sum(d.expected.values())
                if e >= 900 * kw:
                    pts.append((d.day, (sum(d.wh.get(i) or 0.0 for i in ix) if g else d.made) / e, d.cold))
            if len(pts) < 14:
                continue
            # (days already far below don't count towards what's usual, however long it lasts)
            well: list = []
            for p in pts[:-3]:
                if len(well) < 10 or p[1] >= 0.6 * _median(well[-60:]):
                    well.append(p[1])
            usual, last = _median(well[-60:]), pts[-3:]
            if not usual or any(p[1] >= 0.6 * usual for p in last) or (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(last[-1][0])).days > 5:
                continue
            since = last[0][0]
            for p in reversed(pts):
                if p[1] >= 0.6 * usual:
                    break
                since = p[0]
            low[g] = {"id": f"string:{g}" if g else "system", "since": since,
                      "text": f"{g or 'The whole system'} made {round(_median([p[1] for p in last]) / usual * 100)}% of what it usually does in such weather, on the last 3 bright days"
                      + (". It's been cold: could there be snow on it?" if last[-1][2] else "")}
        # (one string down is that string; all of them, the system)
        out = [v for g, v in low.items() if g]
        if None in low and len(out) != 1 or many and len(out) == len(site.groups):
            out = [low[None]] if None in low else out
        return out


class _NoReadings:
    """The store, with only the weather to be read (for days to come)."""

    def __init__(self, store) -> None:
        self.weather = store.weather

    def panel_energy(self, *_):
        return []

    def system_energy(self, *_):
        return []

    def system_quarters(self, *_):
        return []

    def panel_power(self, *_):
        return []
