"""A made-up solar system with things known to be wrong with it, for the tests: two strings of six 480 W
panels, facing east and west at 30 degrees, near London, in made-up weather."""
import datetime
import random
from zoneinfo import ZoneInfo

from src import sun
from src.insights import Insights, Site
from src.store import Store

PLACE, ZONE = (51.5, -0.6), ZoneInfo("Europe/London")
PLANES = {"String A": (90.0, 30.0), "String B": (270.0, 30.0)}


def panels(strings=("String A", "String B"), each=6):
    return [{"id": 100 * s + n + 1, "label": f"{'ABCDEF'[s]}{n + 1}", "string": name, "watts": 480.0, "left": 50.0 + 60 * n, "top": 110.0 + 90 * s}
            for s, name in enumerate(strings) for n in range(each)]


def clear_sky(el):
    """(dni, dhi) with no clouds."""
    s = max(0.02, __import__("math").sin(el * sun.RAD))
    return 1361 * 0.72 ** ((1 / s) ** 0.678), 0.12 * 1361 * s * 0.75


def fill(store, start, days, shade=None, health=None, soiling=None, noise=0.03, seed=3, planes=PLANES, weather=True, weather_error=0.06, system=0.93, watts_minute=False, group=None):
    """shade(panel, az, el) -> 0-1 of the sun's own light getting through; health(panel, day) -> 0-1 (None: no
    readings); soiling(day) -> 0-1 for all. Returns {(day, panel ID): Wh lost to shade}."""
    rnd = random.Random(seed)
    group = group or panels()
    lost = {}
    first = datetime.date.fromisoformat(start)
    for n in range(days):
        date = first + datetime.timedelta(days=n)
        day = date.isoformat()
        midnight = datetime.datetime.combine(date, datetime.time(), ZONE).timestamp()
        kind = rnd.choice("sssccoo")
        hours, temp = {}, 8 - 10 * __import__("math").cos((date.timetuple().tm_yday - 20) / 365 * 6.283)
        for h in range(26):
            end = int(midnight // 3600 * 3600 + 3600 * (h + 1))
            az, el = sun.position(end - 1800, *PLACE)
            cloud = {"s": rnd.uniform(0.9, 1), "c": rnd.uniform(0.2, 1), "o": rnd.uniform(0, 0.15)}[kind]
            dni, dhi = clear_sky(el) if el > 0 else (0.0, 0.0)
            dni *= cloud
            dhi *= 1 + (1 - cloud) * 1.2 if cloud > 0.2 else 1.1
            hours[end] = (dni, dhi)
            if weather:
                f = 1 + rnd.gauss(0, weather_error)
                ghi = dni * max(0, __import__("math").sin(el * sun.RAD)) + dhi
                store.put_weather([(end, ghi * f, dni * f, dhi * f, temp + 4 * __import__("math").sin(max(0, el) * sun.RAD), 2)])
        energy = {p["id"]: 0.0 for p in group}
        rows = []
        for m in range(0, 1440, 15):
            ts = midnight + m * 60
            az, el = sun.position(ts, *PLACE)
            if el <= 0:
                continue
            dni, dhi = hours[int(-(-ts // 3600) * 3600)]
            ghi = dni * __import__("math").sin(el * sun.RAD) + dhi
            power, back = {}, {}
            for p in group:
                facing, tilt = planes[p["string"]]
                light, beam = sun.on_panel(az, el, ghi, dni, dhi, facing, tilt)
                through = shade(p, az, el) if shade else 1.0
                good = health(p, day) if health else 1.0
                if good is None:
                    continue
                k = p["watts"] * system * (soiling(day) if soiling else 1.0) * good * (1 + rnd.gauss(0, noise))
                w = max(0.0, k * sun.per_watt(light - beam * (1 - through), temp))
                lost[day, p["id"]] = lost.get((day, p["id"]), 0.0) + max(0.0, k * sun.per_watt(light, temp) - w) / 4
                power[p["id"]] = round(w, 1)
                back[p["id"]] = round(w * 0.05, 1)
                energy[p["id"]] += w / 4
            if sum(power.values()) > 5:
                rows.append((f"{day} {m // 60:02d}:{m % 60:02d}", power, back))
        for t, power, back in rows:
            store.put_panel_power(t, power, back)
        if watts_minute:
            store.put_system_power((t, sum(pw.values()), sum(pw.values()) * 0.95, sum(pw.values()) * 0.05) for t, pw, _ in rows)
        if health:
            energy = {p: wh for p, wh in energy.items() if health(next(q for q in group if q["id"] == p), day) is not None}
        store.put_panel_energy(day, energy)
        tot = sum(energy.values())
        store.put_system_energy([(day, tot, tot * 0.95, tot * 0.05)])
        store.mark_done(day, "day")
        store.mark_done(day, "panels")
    return lost


def ready(store, today, group=None, planes=None, place=PLACE):
    ins = Insights(store, lambda: today)
    ins.update(Site(group or panels(), place, ZONE, planes))
    return ins


def tree(p, az, el):
    """A tree to the south-east, in front of the first three of string A."""
    return 0.0 if p["label"] in ("A1", "A2", "A3") and 100 <= az <= 135 and el < 30 else 1.0
