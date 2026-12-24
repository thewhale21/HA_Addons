"""The web page's API (needs aiohttp and pytest-aiohttp: requirements-dev.txt)."""

import pytest
import pytest_asyncio

from src.api import create_api_app
from src.app_settings import AppSettings
from src.debug_tools import DebugTools
from src.ha_link import HaLink
from src.health import Health
from src.house import HouseStore
from src.shared_state import SharedState


@pytest.fixture
def state():
    return SharedState(status="Running")


@pytest_asyncio.fixture
async def client(aiohttp_client, state, tmp_path):
    settings = AppSettings(str(tmp_path))
    app = create_api_app(state, ha_link=HaLink(str(tmp_path), state, token=""), health=Health("1.2.3"),
                         debug=DebugTools(settings=settings), app_settings=settings,
                         store=HouseStore(str(tmp_path)), changed=lambda: state.__setattr__("house_version", state.house_version + 1))
    return await aiohttp_client(app)


@pytest.mark.asyncio
async def test_page_and_state(client):
    resp = await client.get("/")
    assert resp.status == 200 and "House View" in await resp.text()
    data = await (await client.get("/api/state")).json()
    assert data["status"] == "Running" and "house_url" not in data


@pytest.mark.asyncio
async def test_big_files_are_sent_again_only_when_they_change(client):
    for path in ("/", "/card.js", "/editor.js"):
        resp = await client.get(path)
        tag = resp.headers["ETag"]
        assert resp.status == 200 and resp.headers["Cache-Control"] == "no-cache" and len(await resp.read()) > 10_000
        again = await client.get(path, headers={"If-None-Match": tag})
        assert again.status == 304 and not await again.read()
        assert (await client.get(path, headers={"If-None-Match": '"old"'})).status == 200


@pytest.mark.asyncio
async def test_health(client):
    data = await (await client.get("/api/health")).json()
    assert data["version"] == "1.2.3" and data["home_assistant"]["available"] is False


@pytest.mark.asyncio
async def test_house_and_rooms(client, state):
    data = await (await client.get("/api/house")).json()
    assert data["sample"] is True and data["view"]["daylight"] == "sun"
    house = {"name": "Tiny", "floors": [{"id": "ground", "rooms": [{"id": "den", "poly": [[0, 0], [4, 0], [4, 3]]}]}]}
    assert (await client.post("/api/house", json=house)).status == 200 and state.house_version == 1
    assert (await client.post("/api/house", json={"floors": 1})).status == 400
    assert (await client.post("/api/house", data="{nope")).status == 400
    assert (await client.post("/api/settings", json={"rooms": {"den": ["light.a"]}})).status == 200
    data = await (await client.get("/api/rooms")).json()
    assert data["rooms"] == {"den": ["light.a"]} and data["floors"][0]["rooms"] == [{"id": "den", "name": "den"}]
    assert (await client.get("/api/rooms/suggest")).status == 502  # not under Home Assistant here
    await client.post("/api/house/sample")
    data = await (await client.get("/api/house")).json()
    assert data["sample"] is True and data["rooms"] == {"den": ["light.a"]}  # kept, for when it's back
    assert (await client.post("/api/card/token")).status == 501
    assert "house-view-card" in await (await client.get("/card.js")).text()


@pytest.mark.asyncio
async def test_settings_and_log_level(client):
    resp = await client.post("/api/settings", json={"log_level": "warning"})
    assert resp.status == 200 and (await resp.json())["log_level"] == "warning"
    assert (await client.post("/api/settings", json={"log_level": "loud"})).status == 400
    resp = await client.post("/api/debug/log_level", json={"level": "info"})
    assert resp.status == 200
    data = await (await client.get("/api/debug/info?lines=5")).json()
    assert data["log_level"] == "info"


@pytest.mark.asyncio
async def test_control(client):
    ask = {"domain": "light", "service": "turn_on", "data": {"entity_id": "light.a"}}
    assert (await client.post("/api/control", json=ask)).status == 400  # not one of the house's
    assert (await client.post("/api/control", data="{nope")).status == 400
