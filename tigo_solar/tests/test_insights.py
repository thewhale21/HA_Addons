"""How well the panels do, shade, failing panels, the warnings and the weather, on a made-up system (made_up.py)."""
import asyncio
import datetime
import json
import types

import pytest

from src import sun
from src.alerts import CLEAR_S, Alerts
from src.analyst import Analyst
from src.app_settings import AppSettings
from src.ha_entities import sensors
from src.insights import Insights, Site, day_middles, sides
from src.shared_state import SharedState
from src.store import Store
from src.weather import MEASURED, MODEL, SATELLITE, Weather, WeatherError, parse
from tests.made_up import PLACE, ZONE, fill, panels, ready, tree

NAMES = {p["id"]: p["label"] for p in panels()}


def _health(ins, **kw):
    return {NAMES[h["id"]]: h for h in ins.health(**kw)}


def test_the_sun():
    at = lambda *a: datetime.datetime(*a, tzinfo=datetime.timezone.utc).timestamp()  # noqa: E731
    az, el = sun.position(at(2026, 6, 21, 12, 4), 51.5, -0.6)
    assert abs(az - 180) < 1 and abs(el - 61.9) < 0.3
    az, el = sun.position(at(2026, 3, 20, 3, 0), -33.87, 151.21)  # (Sydney: in the north)
    assert 320 < az < 350 and 50 < el < 58
    assert sun.position(at(2026, 12, 21, 0, 0), 51.5, 0)[1] < -50


def test_everything_known_to_be_wrong_is_found():
    def health(p, day):
        return 0.68 if p["label"] == "B4" and day >= "2026-08-10" else 0.0 if p["label"] == "A5" and day >= "2026-09-14" else 1.0

    store = Store(None)
    lost = fill(store, "2026-04-01", 175, shade=tree, health=health)
    ins = ready(store, "2026-09-23")
    # which way they face
    assert ins.fits["String A"][:2] == (90.0, 30.0) and ins.fits["String B"][:2] == (270.0, 30.0)
    # the two failing panels, and no others
    h = _health(ins)
    assert {k: v["status"] for k, v in h.items() if v["status"] != "ok"} == {"A5": "stopped", "B4": "weak"}
    assert h["A5"]["since"] == "2026-09-14" and "2026-08-08" <= h["B4"]["since"] <= "2026-08-12"
    # the shade: how much, on which panels, from where
    sh = ins.shading("2026-04-01", "2026-12-31")
    found = {NAMES[p["id"]]: p for p in sh["panels"]}
    for n in ("A1", "A2", "A3"):
        true = sum(v for (d, p), v in lost.items() if NAMES[p] == n)
        assert abs(found[n]["lost"] - true) < 0.25 * true
    assert all(found[n]["share"] < 0.02 for n in ("A4", "B1", "B2", "B3", "B4"))
    dark = [b for b in sh["sky"] if b[2] > 0.3]
    assert dark and all(95 <= b[0] <= 135 and b[1] < 30 for b in dark)
    # what it should have made: the system's 93% shows
    t = ins.performance("2026-04-01", "2026-07-31")["total"]
    assert 0.88 < t["performance"] < 0.95 and t["shade"] > 0 and t["fault"] == 0
    assert t["made"] + t["shade"] + t["fault"] + t["other"] == pytest.approx(t["expected"], abs=5)


def test_nothing_is_said_of_healthy_panels_even_at_high_sensitivity():
    store = Store(None)
    fill(store, "2026-01-01", 120, shade=tree, noise=0.05, weather_error=0.2)
    ins = ready(store, "2026-05-01")
    assert all(h["status"] == "ok" for h in ins.health("high")) and ins.whole() == []


def test_a_panel_in_winter_shade_all_day_isnt_failing():
    store = Store(None)
    fill(store, "2026-06-01", 200, shade=lambda p, az, el: 0.1 if p["label"] == "A1" and el < 28 else 1.0)
    ins = ready(store, "2026-12-18")
    assert _health(ins)["A1"]["status"] in ("ok", "shade", "watch")
    days = ins.day_rows("2026-12-01", "2026-12-17")
    assert sum(d["fault"] or 0 for d in days) == 0 and sum(d["shade"] or 0 for d in days) > 0


def test_works_without_the_weather():
    store = Store(None)
    fill(store, "2026-04-01", 60, weather=False, shade=tree, health=lambda p, d: 0.0 if p["label"] == "B2" and d >= "2026-05-20" else 1.0)
    ins = ready(store, "2026-05-31", place=None)
    assert _health(ins)["B2"]["status"] == "stopped" and ins.whole() == [] and ins.forecast() == []
    t = ins.performance("2026-04-01", "2026-05-30")["total"]
    assert t["performance"] is None and t["expected"] is None and t["shade"] > 0
    assert ins.shading("2026-04-01", "2026-05-30")["grid"]


def test_a_string_that_goes_down_is_the_string_and_all_of_them_the_system():
    for down, want in ((("String B",), "string:String B"), (("String A", "String B"), "system")):
        store = Store(None)
        fill(store, "2026-04-01", 60, health=lambda p, d: 0.02 if p["string"] in down and d >= "2026-05-15" else 1.0)
        assert [w["id"] for w in ready(store, "2026-05-31").whole()] == [want]


def test_a_string_over_two_sides_of_the_roof_is_taken_as_two():
    store = Store(None)
    fill(store, "2026-05-01", 30)
    one = [{**p, "string": "String 1"} for p in panels()]
    got = sides(one, day_middles(store))
    assert [p["string"] for p in got] == ["String 1, morning side"] * 6 + ["String 1, afternoon side"] * 6
    assert sides(panels(), day_middles(store)) == panels()


def test_the_forecast_and_only_what_changed_is_worked_out_again():
    store = Store(None)
    fill(store, "2026-05-01", 40)
    ins = ready(store, "2026-06-01")
    f = ins.forecast()
    assert [d["day"] for d in f][:2] == ["2026-06-01", "2026-06-02"] and all(1000 < d["wh"] < 45000 for d in f)
    kept = ins.days["2026-05-10"]
    assert ins.update(Site(panels(), PLACE, ZONE)) is False and ins.days["2026-05-10"] is kept
    store.put_panel_energy("2026-05-11", {1: 5.0})
    assert ins.update(Site(panels(), PLACE, ZONE)) is True and ins.days["2026-05-10"] is kept


def test_with_nothing_yet():
    ins = Insights(Store(None), lambda: "2026-05-01")
    assert ins.shading("2026-01-01", "2026-12-31")["days"] == 0 and ins.health() == [] and ins.whole() == [] and ins.forecast() == []
    assert ins.performance("2026-01-01", "2026-12-31")["total"]["made"] == 0 and ins.today_so_far()["made"] is None
    ins.update(Site([], PLACE, ZONE))
    assert ins.performance("2026-01-01", "2026-12-31")["months"] == [] and ins.years() == []


# --- the weather ------------------------------------------------------------------------------


def test_the_weather_is_read_once_and_measured_beats_modelled():
    now = datetime.datetime(2026, 5, 20, 12, tzinfo=datetime.timezone.utc)
    asked = []

    async def get(url, p):
        asked.append((url, p.get("start_date"), p["latitude"], p["longitude"]))
        a = datetime.datetime.fromisoformat((p.get("start_date") or "2026-05-13") + "T00:00:00+00:00").timestamp()
        v = 500 if url == SATELLITE else 100
        h = {"time": [int(a), int(a) + 3600], "shortwave_radiation": [v, None], "direct_normal_irradiance": [v, 1], "diffuse_radiation": [v, 1]}
        return {"hourly": h if url == SATELLITE else {**h, "temperature_2m": [12, 12]}}

    async def go():
        store = Store(None)
        w = Weather(store, get, lambda: now, lambda s: asyncio.sleep(0))
        while await w.update((51.50444, -0.61777), "2026-03-15"):
            pass
        n = len(asked)
        assert await w.update((51.50444, -0.61777), "2026-03-15") is False and len(asked) == n
        assert all(a[2:] == (51.5, -0.62) for a in asked)  # (about a kilometre, no nearer)
        t = int(datetime.datetime(2026, 3, 1, tzinfo=datetime.timezone.utc).timestamp())
        assert store.weather(t, t) == {t: (500.0, 500.0, 500.0, 12.0, MEASURED)}
        store.put_weather([(t, 1.0, 1.0, 1.0, 9.0, MODEL)])
        assert store.weather(t, t)[t] == (500.0, 500.0, 500.0, 9.0, MEASURED)
        while await w.update((40.0, 3.0), "2026-05-01"):  # (moved: the old place's goes)
            pass
        assert t not in store.weather(0, 2e9)

    asyncio.run(go())


def test_the_weather_failing_waits_and_carries_on():
    async def get(url, p):
        raise WeatherError("Open-Meteo answered 429")

    async def go():
        w = Weather(Store(None), get, sleep=lambda s: asyncio.sleep(0))
        assert await w.update(PLACE, "2026-05-01") is False and "429" in w.error
        assert await w.update(PLACE, "2026-05-01") is False

    asyncio.run(go())
    for bad in (None, [], {"error": True, "reason": "x"}):
        with pytest.raises(WeatherError):
            parse(bad, MODEL)
    assert parse({"hourly": {"time": [1, "x", 2], "shortwave_radiation": [1.0]}}, MODEL) == []


# --- warnings ---------------------------------------------------------------------------------


class Link:
    def __init__(self):
        self.calls, self.fail = [], False

    async def call_service(self, domain, service, data=None, target=None):
        if self.fail:
            raise ConnectionError("no")
        self.calls.append((domain, service, data))

    async def query(self, payload, timeout=30):
        return {"latitude": 51.5012, "longitude": -0.6012, "currency": "GBP"}


PROBLEM = {"id": "panel:5", "status": "weak", "title": "Panel A5", "text": "Low", "since": "2026-05-03"}


def test_told_once_and_again_when_its_over(tmp_path):
    async def go():
        now, link, settings = [1000.0], Link(), AppSettings()
        settings.update({"notify": ["mobile_app_phone"]})
        a = Alerts(str(tmp_path), link, settings, lambda: now[0])
        link.fail = True
        await a.update([PROBLEM], "2026-05-05")  # (Home Assistant away: told when it's back)
        assert not a.told("panel:5")
        link.fail = False
        await a.update([PROBLEM], "2026-05-05")
        assert [c[:2] for c in link.calls] == [("persistent_notification", "create"), ("notify", "mobile_app_phone")]
        assert "3 May" in link.calls[1][2]["message"]
        a = Alerts(str(tmp_path), link, settings, lambda: now[0])  # (restarted)
        await a.update([PROBLEM], "2026-05-06")
        assert len(link.calls) == 2
        await a.update([{**PROBLEM, "status": "stopped", "text": "Nothing"}], "2026-05-06")
        assert len(link.calls) == 4  # (worse)
        await a.update([], "2026-05-03")
        assert len(link.calls) == 4  # (not over yet)
        now[0] += CLEAR_S + 1
        await a.update([], "2026-05-08")
        assert "back to normal" in link.calls[-1][2]["title"] and not a.open and a.past[0]["over"] == "2026-05-08"

    asyncio.run(go())


def test_off_or_muted_is_quiet():
    async def go():
        link, settings = Link(), AppSettings()
        settings.update({"alerts": False})
        a = Alerts(None, link, settings)
        await a.update([PROBLEM], "2026-05-05")
        assert link.calls == [] and "panel:5" in a.open
        settings.update({"alerts": True})
        await a.update([PROBLEM], "2026-05-05")
        assert len(link.calls) == 1
        settings.update({"muted": [5]})
        await a.update([], "2026-05-05")  # (gone at once, with its notification)
        assert link.calls[-1][1] == "dismiss" and not a.open

    asyncio.run(go())


def _analyst(store, today, settings=None, link=None, **state):
    st = SharedState(timezone="Europe/London", sunrise="07:00", sunset="19:00", history={"running": False}, **state)
    now = datetime.datetime.fromisoformat(today + "T13:30:00").replace(tzinfo=ZONE)
    col = types.SimpleNamespace(system={"panels": panels()}, today=lambda: today, local_now=lambda: now)
    st.panels = panels()
    settings = settings or AppSettings()
    return Analyst(store, st, settings, col, link or Link(), None), st


def test_the_analyst_sums_it_up_for_the_page_and_the_sensors():
    async def go():
        store = Store(None)
        fill(store, "2026-04-01", 70, health=lambda p, d: 0.0 if p["label"] == "A2" and d >= "2026-05-20" else 1.0)
        a, st = _analyst(store, "2026-06-01", as_of="2026-06-01 13:15")
        await a.step()
        assert st.insights["weather"]["on"] is None and st.insights["performance"] is None  # (not asked: nothing read)
        assert [p["title"] for p in st.insights["problems"]] == ["Panel A2"] and st.insights["problems"][0]["told"]
        a.settings.update({"weather": True, "price": 0.25})

        async def none(*_):
            return False

        a.weather.update = none
        await a.step()
        assert a.place == (51.5, -0.6) and 0.7 < st.insights["performance"] < 1 and len(st.insights["forecast"]) == 7
        json.dumps(st.to_dict(), allow_nan=False)
        ids = {e: v for e, v, _ in sensors(st)}
        assert ids["binary_sensor.tigo_solar_problem"] == "on" and ids["sensor.tigo_solar_panel_a2_health"] == "stopped"
        assert ids["sensor.tigo_solar_forecast_today"] > 0 and 70 < ids["sensor.tigo_solar_performance"] < 100
        text = a.report_text("2026-05")
        assert "kWh made, worth £" in text and "1 panel needs looking at" in text
        assert [s["how"] for s in a.strings()] == ["learned", "learned"]

    asyncio.run(go())


def test_tigo_going_quiet_in_daylight():
    a, st = _analyst(Store(None), "2026-06-01", as_of="2026-06-01 09:00")
    assert a.problems()[0]["id"] == "silent"
    st.as_of = "2026-06-01 11:00"
    assert a.problems() == []
    st.as_of = "2026-05-31 18:00"
    assert a.problems()[0]["id"] == "silent"
    st.sunrise = None
    assert a.problems() == []


def test_the_settings_are_checked(tmp_path):
    s = AppSettings(str(tmp_path))
    for bad in ({"weather": 1}, {"location": [100, 0]}, {"location": "x"}, {"planes": {"A": {"facing": 10}}}, {"notify": ["a b"]}, {"muted": ["1"]},
                {"sensitivity": "x"}, {"price": -1}, {"price": float("nan")}, {"alerts": None}):
        with pytest.raises(ValueError):
            s.update(bad)
    s.update({"weather": True, "location": [51.5, -0.6], "planes": {"A": {"facing": 180, "tilt": 30}}, "muted": [2, 1, 2], "price": "0.3"})
    assert AppSettings(str(tmp_path)).data == s.data and s.data["muted"] == [1, 2] and s.data["price"] == 0.3
    assert AppSettings().data["planes"] == {}


def test_a_long_fault_isnt_taken_as_normal():
    store = Store(None)
    fill(store, "2026-01-01", 300, health=lambda p, d: 0.66 if p["label"] == "B2" and d >= "2026-04-01" else 0.0 if (p["string"] == "String A" or p["label"] == "B5") and d >= "2026-04-01" else 1.0)
    ins = ready(store, "2026-10-27")
    assert _health(ins)["B2"]["status"] == "weak" and _health(ins)["B2"]["since"] <= "2026-04-03"
    assert _health(ins)["B5"]["status"] == "stopped" and _health(ins)["B5"]["since"] == "2026-04-01"
    assert [w["id"] for w in ins.whole()] == ["string:String A"]


def test_nothing_is_expected_until_the_direction_is_known():
    store = Store(None)
    fill(store, "2026-05-01", 2)
    ins = ready(store, "2026-05-03")
    assert ins.fits == {} and ins.performance("2026-05-01", "2026-05-02")["total"]["expected"] is None and ins.forecast() == []
    ins = ready(store, "2026-05-03", planes={"String A": {"facing": 90, "tilt": 30}, "String B": {"facing": 270, "tilt": 30}})
    assert ins.performance("2026-05-01", "2026-05-02")["total"]["performance"] > 0.8


def test_a_shaded_half_of_a_string_isnt_another_side():
    async def go():
        store = Store(None)
        fill(store, "2026-04-01", 40, shade=lambda p, az, el: 0.0 if p["label"] in ("A1", "A2", "A3") and az < 170 else 1.0)
        a, st = _analyst(store, "2026-05-11", as_of="2026-05-11 13:15")
        a.settings.update({"weather": True})

        async def none(*_):
            return False

        a.weather.update = none
        await a.step()
        assert a.insights.site.groups == ["String A", "String B"]
        assert a.insights.shading("2026-04-01", "2026-05-10")["panels"][0]["share"] > 0.2

    asyncio.run(go())


def test_dull_december_and_no_past_readings_still_say_something():
    store = Store(None)
    fill(store, "2026-04-10", 265, soiling=lambda d: 0.55, health=lambda p, d: 0.0 if p["label"] == "A5" and d >= "2026-12-20" else 1.0)
    store._db.execute("DELETE FROM panel_power WHERE ts < '2026-12-08'")
    h = _health(ready(store, "2026-12-31"))
    assert h["A5"]["status"] == "stopped" and all(h[n]["status"] == "ok" and h[n]["best"] for n in h if n != "A5")
    store._db.execute("DELETE FROM panel_power")
    h = _health(ready(store, "2026-12-31"))
    assert h["A5"]["status"] == "stopped" and all(h[n]["status"] == "ok" and h[n]["by"] == "energy" for n in h if n != "A5")


def _months_with_only_the_system(store, panels_from, energy_from):
    """What Tigo has for some systems: the whole system's from the start, each panel's only for the last weeks."""
    store._db.execute("INSERT INTO system_power SELECT STRFTIME('%Y-%m-%d %H:%M', ts, '-8 minutes'), SUM(power), SUM(power), 0 FROM panel_power GROUP BY ts")
    store._db.execute("DELETE FROM panel_power WHERE ts < ?", (panels_from,))
    store._db.execute("DELETE FROM panel_energy WHERE day < ?", (energy_from,))


def test_the_months_with_only_the_systems_figures_count_too():
    store = Store(None)
    fill(store, "2026-04-27", 248, weather_error=0.12, shade=lambda p, az, el: 0.0 if 100 <= az <= 135 and el < 30 else 1.0)
    _months_with_only_the_system(store, "2026-12-14", "2026-11-01")
    ins = ready(store, "2026-12-31")
    a, b = ins.fits["String A"], ins.fits["String B"]
    assert abs(a[0] - 90) <= 15 and abs(b[0] - 270) <= 15 and abs(a[1] - 30) <= 10  # (from the system's power alone)
    p = ins.performance("2026-01-01", "2026-12-31")
    assert len(p["months"]) == 9 and all(0.7 < m["performance"] < 1.05 for m in p["months"]) and p["months"][2]["shade"] is None
    s = ins.shading("2026-01-01", "2026-12-31")
    assert s["days"] < 20 and s["coarse"] > 200 and {g[0] for g in s["grid"]} == {f"2026-{m:02d}" for m in range(4, 13)}
    rough = [x for x in s["sky"] if len(x) > 4]
    wall = [x for x in rough if 100 <= x[0] < 135 and 10 <= x[1] < 25]
    rest = [x for x in rough if not 90 <= x[0] < 145 or x[1] >= 35]
    assert len(wall) > 10 and all(x[2] > 0.25 for x in wall) and sum(x[2] > 0 for x in rest) < 0.05 * len(rest)
    assert all(h["status"] == "ok" for h in ins.health()) and ins.whole() == []
    assert not [x for x in ins.shading("2026-01-01", "2026-12-31", [1])["sky"] if len(x) > 4]  # (one panel: only its own)


def test_what_was_worked_out_is_kept_over_a_restart(tmp_path, monkeypatch):
    store, path = Store(None), str(tmp_path / "insights.bin")
    fill(store, "2026-05-01", 40, shade=tree)
    ins = ready(store, "2026-06-01")
    ins.save(path)
    again, asked = Insights(store, lambda: "2026-06-01"), []
    from src import insights as mod
    real = mod.work_out
    monkeypatch.setattr(mod, "work_out", lambda st, site, day, **k: asked.append(day) or real(st, site, day, **k))
    assert again.load(path)
    again.update(Site(panels(), PLACE, ZONE))
    assert asked == ["2026-06-01"] and again.shading("2026-05-01", "2026-05-31") == ins.shading("2026-05-01", "2026-05-31")
    for bad in (b"", b"junk"):
        open(path, "wb").write(bad)
        assert Insights(store, lambda: "2026-06-01").load(path) is False
    ins.save(path)
    monkeypatch.setattr(mod.Insights, "_code", staticmethod(lambda: "newer"))
    assert Insights(store, lambda: "2026-06-01").load(path) is False
