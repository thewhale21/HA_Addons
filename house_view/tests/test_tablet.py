"""A card on a wall tablet: its settings (src/app_settings.py valid_tablet)."""
import pytest

from src.app_settings import TABLET, AppSettings, valid_tablet
from src.card_data import payload


def test_what_is_not_given_is_as_usual(tmp_path):
    AppSettings(str(tmp_path)).update({"tablet": {"after": 120, "dim": False}})
    data = AppSettings(str(tmp_path)).data
    assert data["tablet"] == {**TABLET, "after": 120, "dim": False}
    assert payload({"floors": []}, data)["tablet"] == data["tablet"] and AppSettings().data["tablet"] == TABLET


@pytest.mark.parametrize("bad", [[], {"spin": True}, {"turn": 1}, {"after": 5}, {"after": "60"}, {"after": True}, {"from": "9:00"}, {"to": "24:00"}])
def test_what_is_refused(bad):
    with pytest.raises(ValueError):
        valid_tablet(bad)
