"""The weather on the house (src/weather.py), and the clock's setting."""
import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.weather import pick, trimmed, valid_weather


def st(e, s="rainy", **a):
    return {"entity_id": e, "state": s, "attributes": a}


def test_picks_home_assistants_own_or_the_first_that_works():
    assert pick([st("weather.aaa"), st("weather.forecast_home"), st("sensor.x")]) == "weather.forecast_home"
    assert pick([st("weather.zed"), st("weather.bee"), st("weather.aaa", "unavailable")]) == "weather.bee"
    assert pick([st("weather.home", "unknown"), st("sensor.x")]) is None and pick([]) is None


def test_only_what_is_needed_is_sent():
    s = {"weather.home": st("weather.home", temperature=7.6, humidity=90)}
    assert trimmed(s, "weather.home") == {"weather.home": {"state": "rainy", "attributes": {"temperature": 7.6}}}
    assert trimmed(s, None) == {} and trimmed(s, "weather.gone") == {}


def test_settings_are_kept_and_reach_the_card(tmp_path):
    s = AppSettings(str(tmp_path))
    assert (s.data["clock"], s.data["weather"]) == (False, "auto")
    s.update({"clock": True, "weather": "weather.met_office"})
    out = payload({"floors": []}, AppSettings(str(tmp_path)).data)
    assert (out["clock"], out["weather"]) == (True, "weather.met_office")


@pytest.mark.parametrize("bad", [None, True, "", "on", "sensor.rain", "weather.", "weather.A b", ["auto"]])
def test_other_things_are_refused(bad):
    with pytest.raises(ValueError):
        valid_weather(bad)


def test_the_clock_is_on_or_off():
    with pytest.raises(ValueError):
        AppSettings().update({"clock": "yes"})
