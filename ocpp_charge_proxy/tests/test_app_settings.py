import logging

from src.app_settings import AppSettings
from src.config import starting_current_amps
from src.persistence import Persistence


def test_defaults_saved_and_reloaded(tmp_path):
    p = Persistence(data_dir=str(tmp_path))
    s = AppSettings(p)
    assert s.log_level == "info" and s.continue_session is True
    seen = []
    s.on_change = seen.append
    out = s.update({"continue_session": False, "log_level": "DEBUG"})
    assert {k: out[k] for k in ("log_level", "continue_session")} == {"log_level": "debug", "continue_session": False}
    assert seen == [{"log_level": "debug", "continue_session": False}]
    again = AppSettings(Persistence(data_dir=str(tmp_path)))
    assert again.log_level == "debug" and again.continue_session is False
    for bad in ({"log_level": "loud"}, {"continue_session": "yes"}, {}, []):
        try:
            s.update(bad)
            raise AssertionError("should have refused %r" % (bad,))
        except ValueError:
            pass


def test_seasons_checked_saved_and_defaulted(tmp_path):
    """2.123.0: Settings › Seasonal look: on, each theme in its own month by default; a month 0-12
    (0 off) for a known theme; any not given keep their default; kept over a restart."""
    from src.app_settings import SEASON_DEFAULTS
    s = AppSettings(Persistence(data_dir=str(tmp_path)))
    assert s.data["seasons"] == {"on": True, "months": SEASON_DEFAULTS, "cards": True, "now": True, "scene": True}
    assert sorted(SEASON_DEFAULTS.values()) == list(range(1, 13))
    out = s.update({"seasons": {"on": False, "months": {"christmas": 11, "halloween": 0}}})
    assert out["seasons"]["on"] is False and out["seasons"]["months"]["christmas"] == 11
    assert out["seasons"]["months"]["halloween"] == 0 and out["seasons"]["months"]["easter"] == 4
    assert AppSettings(Persistence(data_dir=str(tmp_path))).data["seasons"] == out["seasons"]
    for bad in ({"seasons": []}, {"seasons": {"on": "yes"}}, {"seasons": {"months": {"diwali": 11}}},
                {"seasons": {"months": {"christmas": 13}}}, {"seasons": {"months": {"christmas": True}}},
                {"seasons": {"scene": "no"}}, {"seasons": {"cards": 0}}):
        try:
            s.update(bad)
            raise AssertionError("should have refused %r" % (bad,))
        except ValueError:
            pass


def test_log_level_applied():
    root = logging.getLogger()
    old = root.level
    try:
        s = AppSettings()
        s.update({"log_level": "warning"})
        s.apply_log_level()
        assert root.level == logging.WARNING
    finally:
        root.setLevel(old)


def test_max_current_kept_from_the_web_page(tmp_path):
    from src.client import ChargePoint
    p = Persistence(data_dir=str(tmp_path))
    assert starting_current_amps(p) == 32  # fresh install
    cp = ChargePoint(id="CP", connection=None, persistence=p, current_amps=32)
    cp.set_max_current(16)
    assert starting_current_amps(p) == 16  # restart: kept
    p.save_current_setting({"amps": 99})
    assert starting_current_amps(p) == 32  # not a valid setting


def test_seasonal_extras_each_switch_off_and_older_settings_keep_them_on(tmp_path):
    """2.128.0: the seasonal extras (cards, by Now, the scene) each have their own switch, on unless
    false; settings saved before them (no switches) load with all three on."""
    s = AppSettings(Persistence(data_dir=str(tmp_path)))
    out = s.update({"seasons": {"on": True, "months": {}, "scene": False}})["seasons"]
    assert (out["cards"], out["now"], out["scene"]) == (True, True, False)
    assert AppSettings(Persistence(data_dir=str(tmp_path))).data["seasons"]["scene"] is False

    class Old:  # settings saved before the switches
        def load_app_settings(self):
            return {"seasons": {"on": True, "months": {"christmas": 12}}}
    assert AppSettings(Old()).data["seasons"]["now"] is True


def test_setup_done_is_kept(tmp_path):
    """2.144.0: the Overview's Getting started card, finished with or hidden."""
    import pytest
    s = AppSettings(Persistence(data_dir=str(tmp_path)))
    assert s.data["setup_done"] is False
    s.update({"setup_done": True})
    assert AppSettings(Persistence(data_dir=str(tmp_path))).data["setup_done"] is True
    with pytest.raises(ValueError):
        s.update({"setup_done": 1})
