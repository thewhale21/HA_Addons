"""Where the sun is, and how much light falls on a sloping panel. Plain sums, no I/O.

Directions are degrees from north, clockwise (90 east, 180 south); a tilt is degrees from flat."""
from __future__ import annotations

import math

SOLAR = 1361.0  # W/m2 above the air
RAD = math.pi / 180


def position(ts: float, lat: float, lon: float) -> tuple[float, float]:
    """(azimuth, elevation) in degrees at a time (seconds since 1970, UTC). Good to about 0.1 degree."""
    d = ts / 86400.0 - 10957.5  # days since noon on 1 January 2000
    g = (357.529 + 0.98560028 * d) * RAD
    q = 280.459 + 0.98564736 * d
    lam = (q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * RAD
    e = (23.439 - 0.00000036 * d) * RAD
    ra = math.atan2(math.cos(e) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(e) * math.sin(lam))
    gmst = (18.697374558 + 24.06570982441908 * d) % 24
    ha = (gmst * 15 + lon) * RAD - ra
    p = lat * RAD
    el = math.asin(math.sin(p) * math.sin(dec) + math.cos(p) * math.cos(dec) * math.cos(ha))
    az = math.atan2(-math.sin(ha), math.tan(dec) * math.cos(p) - math.sin(p) * math.cos(ha))
    return (az / RAD) % 360, el / RAD


def on_panel(az: float, el: float, ghi: float, dni: float, dhi: float, facing: float, tilt: float) -> tuple[float, float]:
    """(all the light on the panel, the part straight from the sun), W/m2. (Hay and Davies' sky: some of
    the sky's light comes from round the sun. Less gets through the glass at a shallow angle.)"""
    if el <= 0:
        return 0.0, 0.0
    b = tilt * RAD
    ce, se, cb, sb = math.cos(el * RAD), math.sin(el * RAD), math.cos(b), math.sin(b)
    cos_in = se * cb + ce * sb * math.cos((az - facing) * RAD)
    beam = 0.0
    round_sun = min(1.0, dni / SOLAR)
    if cos_in > 0.02:
        glass = max(0.0, 1 - 0.05 * (1 / cos_in - 1))
        beam = (dni * cos_in + dhi * round_sun * cos_in / max(se, 0.087)) * glass
    sky = dhi * (1 - round_sun) * (1 + cb) / 2
    ground = ghi * 0.2 * (1 - cb) / 2
    return beam + sky + ground, beam


def per_watt(light: float, temp: float | None) -> float:
    """What a panel should make in this light, as a share of its rated watts: less when it's hot."""
    cell = (15.0 if temp is None else temp) + light / 800.0 * 25.0
    return light / 1000.0 * (1 - 0.0035 * (cell - 25.0))
