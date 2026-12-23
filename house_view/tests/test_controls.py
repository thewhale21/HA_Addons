"""What may be asked of Home Assistant from the house, and where the thermostats are."""
import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.controls import request, trimmed, valid_climate

OK = {"light.a", "light.b", "switch.c", "climate.hall"}


def ask(domain, service, **data):
    return request({"domain": domain, "service": service, "data": data}, OK)


def test_what_is_allowed():
    assert ask("light", "turn_on", entity_id="light.a", brightness_pct=40) == ("light", "turn_on", {"brightness_pct": 40}, ["light.a"])
    assert ask("light", "turn_off", entity_id=["light.a", "light.b"]) == ("light", "turn_off", {}, ["light.a", "light.b"])
    assert ask("switch", "turn_on", entity_id="switch.c")[2] == {}
    assert ask("climate", "set_hvac_mode", entity_id="climate.hall", hvac_mode="heat_cool")[2] == {"hvac_mode": "heat_cool"}
    assert ask("climate", "set_temperature", entity_id="climate.hall", temperature=20.5)[2] == {"temperature": 20.5}
    both = {"target_temp_low": 18, "target_temp_high": 23}
    assert ask("climate", "set_temperature", entity_id="climate.hall", **both)[2] == both


@pytest.mark.parametrize("domain, service, data", [
    ("light", "turn_on", {"entity_id": "light.other"}),  # not one of the house's
    ("light", "turn_on", {"entity_id": ["light.a", "light.other"]}),
    ("light", "turn_on", {"entity_id": "switch.c"}),
    ("light", "toggle", {"entity_id": "light.a"}),
    ("light", "turn_on", {"entity_id": "light.a", "brightness_pct": 0}),
    ("light", "turn_on", {"entity_id": "light.a", "flash": "long"}),
    ("light", "turn_on", {}),
    ("lock", "unlock", {"entity_id": "light.a"}),
    ("climate", "set_temperature", {"entity_id": "climate.hall"}),
    ("climate", "set_temperature", {"entity_id": "climate.hall", "temperature": float("nan")}),
    ("climate", "set_temperature", {"entity_id": "climate.hall", "temperature": True}),
    ("climate", "set_hvac_mode", {"entity_id": "climate.hall", "hvac_mode": "He at"}),
    ("climate", "turn_on", {"entity_id": "climate.hall"}),
])
def test_what_is_not(domain, service, data):
    with pytest.raises(ValueError):
        request({"domain": domain, "service": service, "data": data}, OK)


def test_nothing_when_it_is_off():
    with pytest.raises(ValueError):
        request({"domain": "light", "service": "turn_on", "data": {"entity_id": "light.a"}}, set())
    for bad in (None, [], {"domain": "light", "service": "turn_on", "data": None}):
        with pytest.raises(ValueError):
            request(bad, OK)


def test_where_the_thermostats_are(tmp_path):
    assert valid_climate({"climate.hall": "*", "climate.loft_ac": "loft"}) == {"climate.hall": "*", "climate.loft_ac": "loft"}
    for bad in ([], {"light.a": "*"}, {"climate.a": ""}, {"climate.a": "Not a room"}, {"climate.a": None}):
        with pytest.raises(ValueError):
            valid_climate(bad)
    s = AppSettings(str(tmp_path))
    assert s.data["control"] is True and s.data["climate"] == {}
    s.update({"climate": {"climate.hall": "*"}, "control": False})
    with pytest.raises(ValueError):
        s.update({"control": "no"})
    again = AppSettings(str(tmp_path)).data
    assert again["climate"] == {"climate.hall": "*"} and again["control"] is False
    out = payload({"floors": []}, again)
    assert out["climate"] == {"climate.hall": "*"} and out["control"] is False


def test_only_what_is_needed_is_sent():
    states = {"climate.a": {"state": "heat", "attributes": {"temperature": 20, "current_temperature": 19, "secret": 1, "hvac_action": None}}}
    assert trimmed(states, ["climate.a", "climate.gone"]) == {"climate.a": {"state": "heat", "attributes": {"temperature": 20, "current_temperature": 19}}}
