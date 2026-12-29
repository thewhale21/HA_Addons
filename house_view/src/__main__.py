"""The add-on: starts the web page, the Home Assistant link and the dashboard card's set-up, and
stops them cleanly when Home Assistant stops the add-on."""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import time
from typing import Optional

from aiohttp import web

from src import appliances, card_data, card_install, controls, lights, links, log_filters, weather
from src.api import create_api_app
from src.app_settings import AppSettings
from src.config import load_config
from src.debug_tools import DebugTools, install_log_buffer
from src.ha_link import HaLink
from src.health import Health
from src.house import HouseStore, cameras, cars, floors, places
from src.shared_state import SharedState

logger = logging.getLogger("house_view")

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
DATA_DIR = os.environ.get("ADDON_DATA", "/data")
PORT = 8099  # ingress_port in config.yaml defaults to 8099
APPLIANCES_S = 30  # a machine that's gone quiet is looked at this often, besides whenever something changes
CARD_DATA_S = 60  # the card's house file is checked this often, besides whenever something changes


async def card_data_loop(state: SharedState, settings: AppSettings, store: HouseStore, cd: card_data.CardData,
                         wake: asyncio.Event, version: str) -> None:
    """Keeps the dashboard card's house file up to date (src/card_data.py), for any user."""
    while True:
        wake.clear()
        try:
            err = cd.write({**card_data.payload(store.house, settings.data), "version": version})
        except Exception as e:
            logger.warning("The card's house file couldn't be written", exc_info=True)
            err = str(e)
        state.house_url, state.card_file_error = (None, err) if err else (cd.url, None)
        try:
            await asyncio.wait_for(wake.wait(), CARD_DATA_S)
        except asyncio.TimeoutError:
            pass


async def card_setup(state: SharedState, link: HaLink, version: str) -> None:
    """Puts the dashboard card in place and adds it to your dashboards' resources, once Home
    Assistant's connected (src/card_install.py)."""
    err = card_install.write_card(version)
    if err:
        state.card = {"status": "manual", "url": card_install.URL, "detail": err}
        logger.warning("Dashboard card: %s", err)
        return
    if not link.available:
        state.card = {"status": "manual", "url": card_install.URL, "detail": "Not running under Home Assistant"}
        return
    for _ in range(120):  # (up to 2 minutes for the link)
        if link.connected:
            break
        await asyncio.sleep(1)
    state.card = await card_install.register(link.query, version)
    if state.card["status"] == "manual":
        logger.warning("Dashboard card: %s", state.card.get("detail"))


async def run() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    log_filters.install()
    log_buffer = install_log_buffer(LOG_FORMAT)
    data_dir: Optional[str] = DATA_DIR if os.path.isdir(DATA_DIR) else None

    settings = AppSettings(data_dir)  # applies a new log level itself
    settings.apply_log_level()
    config = load_config()
    state = SharedState(status="Running")
    health = Health()
    store = HouseStore(data_dir)
    cdata = card_data.CardData(data_dir, card_install.HA_CONFIG)
    wake = asyncio.Event()

    def in_use() -> dict:
        """The lights chosen, for the rooms this house has."""
        have = {r["id"] for f in places(store.house) for r in f["rooms"]}
        return {r: ids for r, ids in settings.data["rooms"].items() if r in have}

    def thermostats() -> set:
        have = {r["id"] for f in floors(store.house) for r in f["rooms"]} | {controls.WHOLE_HOUSE}
        return {e for e, place in settings.data["climate"].items() if place in have}

    def car_sensors() -> set:
        have = {c["id"] for c in cars(store.house)}
        return {e for car, e in settings.data["cars"].items() if car in have}

    def car_stats() -> set:
        return links.car_entities(settings.data, {c["id"] for c in cars(store.house)})

    def senses() -> set:
        return links.camera_entities(settings.data, {c["id"] for c in cameras(store.house)})

    found = {"weather": None}  # the weather entity it picked, when none's chosen

    def sky() -> Optional[str]:
        """The weather entity in use, if any."""
        chosen = settings.data["weather"]
        return None if chosen == "off" else found["weather"] if chosen == "auto" else chosen

    def others() -> set:
        """Everything else shown: in the rooms, moving the parts, and the energy readings."""
        return links.entities(settings.data, store.house, {r["id"] for f in places(store.house) for r in f["rooms"]})

    def controllable() -> set:
        """What the page may turn on and off or set: only what's chosen, and nothing if that's off."""
        return {e for ids in in_use().values() for e in ids} | thermostats() | others() | appliances.robots(store.house, settings.data) if settings.data["control"] else set()

    watch = appliances.Watch(data_dir)

    def show_appliances() -> None:
        """What's running and what's finished, and for the sensor, their names."""
        have = appliances.chosen(store.house, settings.data)
        now = watch.update(have, link.states, time.time())
        cleaning = {m["key"] for m in have if (link.states.get(m["e"].get("robot")) or {}).get("state") in ("cleaning", "returning")}
        state.appliances = now
        state.running = [m["name"] for m in have if m["key"] in cleaning or (now.get(m["key"]) or {}).get("run")]
        state.finished = [m["name"] for m in have if (now.get(m["key"]) or {}).get("done")]

    async def appliances_loop() -> None:
        while True:
            await asyncio.sleep(APPLIANCES_S)
            try:
                show_appliances()
            except Exception:
                logger.warning("The appliances couldn't be looked at", exc_info=True)

    def show_lights() -> None:
        rooms = in_use()
        names = {r["id"]: r["name"] for f in floors(store.house) for r in f["rooms"]}
        others_lit = {f["id"]: {r["id"]: r["name"] for r in f["rooms"]} for f in places(store.house) if f["id"].startswith("*")}
        state.lights = lights.trimmed(link.states, sorted({e for ids in rooms.values() for e in ids}))
        state.climate = controls.trimmed(link.states, sorted(thermostats()))
        state.cars = {e: {"state": link.states[e].get("state")} for e in sorted(car_sensors()) if e in link.states}
        lit = lights.lit(rooms, link.states)
        state.things = links.trimmed(link.states, sorted(others() | car_stats() | senses() | appliances.entities(store.house, settings.data)),
                                     senses() | appliances.entities(store.house, settings.data))
        show_appliances()
        state.lit = [names[r] for r in names if r in lit]
        state.lit_outside, state.lit_decor = ([n for r, n in others_lit.get(k, {}).items() if r in lit] for k in ("*outside", "*decor"))
        state.weather = weather.trimmed(link.states, sky())
        sun = (link.states.get("sun.sun") or {}).get("attributes") or {}
        state.sun = {k: sun[k] for k in ("azimuth", "elevation") if k in sun}

    def changed(_changes: Optional[dict] = None) -> None:
        """The house or a setting changed: follow its lights and thermostats, and tell the page and the card."""
        link.watch({e for ids in in_use().values() for e in ids} | thermostats() | car_sensors() | others() | car_stats() | senses() | appliances.entities(store.house, settings.data) | {e for e in [sky()] if e})
        show_lights()
        state.house_version += 1
        wake.set()

    async def entity_changed(entity_id: str, st: Optional[dict]) -> None:
        """A light, a thermostat, a car or the sun changed in Home Assistant (src/ha_link.py)."""
        show_lights()

    async def find_weather() -> None:
        """Picks Home Assistant's weather while none's chosen, once it's connected."""
        while True:
            if settings.data["weather"] == "auto" and link.connected:
                try:
                    e = weather.pick(await link.all_states())
                    if e and e != found["weather"]:
                        found["weather"] = e
                        changed()
                except Exception:
                    logger.debug("Couldn't look for the weather", exc_info=True)
            await asyncio.sleep(600 if found["weather"] else 20)

    link = HaLink(data_dir, state, on_entity_changed=entity_changed)
    changed()
    settings.on_change = changed
    debug = DebugTools(config=config, log_buffer=log_buffer, settings=settings)

    app = create_api_app(state, ha_link=link, health=health, debug=debug, app_settings=settings,
                         store=store, card_data=cdata, changed=changed, controllable=controllable)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logger.info("Web page and API on port %d (version %s)", PORT, health.version)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows, when run by hand
            pass

    tasks = [asyncio.create_task(link.run()), asyncio.create_task(card_setup(state, link, health.version)),
             asyncio.create_task(card_data_loop(state, settings, store, cdata, wake, health.version)),
             asyncio.create_task(find_weather()), asyncio.create_task(appliances_loop())]
    try:
        await stop.wait()
        logger.info("Stopping")
    finally:
        state.status = "Stopped"
        try:
            await asyncio.wait_for(link.shutdown(), 5)  # its sensors show unavailable while stopped
        except Exception:
            logger.debug("Couldn't mark the sensors unavailable", exc_info=True)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await runner.cleanup()
        logger.info("Stopped")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
