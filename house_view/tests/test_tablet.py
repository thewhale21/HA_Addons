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


def test_the_cards_file_says_the_version(tmp_path):
    """So a card that was open before an update knows it's the old one."""
    import asyncio
    import json

    from src.__main__ import card_data_loop
    from src.card_data import CardData
    from src.house import HouseStore
    from src.shared_state import SharedState
    cd = CardData(None, str(tmp_path))

    async def go():
        task = asyncio.create_task(card_data_loop(SharedState(), AppSettings(None), HouseStore(None), cd, asyncio.Event(), "1.2.3"))
        await asyncio.sleep(0.05)
        task.cancel()
    asyncio.run(go())
    assert json.loads((tmp_path / "www" / "house-view" / cd.name).read_text())["version"] == "1.2.3"
