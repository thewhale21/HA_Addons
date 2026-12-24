"""The web page (Home Assistant ingress) and its API.

The page (static/index.html) calls these with relative URLs ("./api/..."),
so it works behind ingress and on the add-on's own port (8099). Add an
endpoint: a handler below and a line in create_api_app().
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from aiohttp import web

logger = logging.getLogger(__name__)

EVENTS_CHECK_INTERVAL = 0.3  # how often the event stream looks for changes
EVENTS_KEEPALIVE = 10.0  # ...and sends the state at least this often anyway
# Fields that change all the time: a change in only these isn't pushed at once
LIVE_FIELDS: set = set()


def create_api_app(shared_state, *, ha_link=None, health=None, debug=None, app_settings=None,
                   store=None, card_data=None, changed=None, controllable=None) -> web.Application:
    app = web.Application()
    app["shared_state"] = shared_state  # src.shared_state.SharedState
    app["ha_link"] = ha_link  # src.ha_link.HaLink, or None
    app["health"] = health  # src.health.Health, or None
    app["debug"] = debug  # src.debug_tools.DebugTools, or None
    app["app_settings"] = app_settings  # src.app_settings.AppSettings, or None
    app["store"] = store  # src.house.HouseStore
    app["card_data"] = card_data  # src.card_data.CardData: the dashboard card's house file, or None
    app["changed"] = changed or (lambda: None)  # called when the house or a setting changes
    app["controllable"] = controllable or set  # -> the entities that may be controlled from here
    app["events_stop"] = asyncio.Event()
    app["event_clients"] = {"gui": 0}
    app["static_dir"] = Path(__file__).parent / "static"
    app.on_shutdown.append(_close_event_streams)

    app.router.add_get("/", handle_index)
    app.router.add_get("/api/state", handle_get_state)
    app.router.add_get("/api/events", handle_events)
    app.router.add_get("/api/health", handle_health)
    # The house, drawn by the page and the dashboard card
    app.router.add_get("/card.js", handle_card_js)
    app.router.add_get("/editor.js", handle_editor_js)
    app.router.add_get("/api/house", handle_get_house)
    app.router.add_post("/api/house", handle_set_house)
    app.router.add_post("/api/house/sample", handle_sample_house)
    app.router.add_post("/api/house/previous", handle_previous_house)
    app.router.add_get("/api/rooms", handle_get_rooms)
    app.router.add_get("/api/rooms/suggest", handle_suggest_rooms)
    app.router.add_get("/api/pages", handle_pages)
    app.router.add_post("/api/control", handle_control)
    app.router.add_get("/api/camera", handle_camera)
    app.router.add_post("/api/card/token", handle_card_token)
    # Your Home Assistant entities (Settings tab)
    app.router.add_get("/api/sensors", handle_get_sensors)
    app.router.add_post("/api/sensors", handle_set_sensors)
    app.router.add_get("/api/sensors/entities", handle_sensor_entities)
    # Settings made on the web page (src/app_settings.py)
    app.router.add_get("/api/settings", handle_get_settings)
    app.router.add_post("/api/settings", handle_set_settings)
    # Diagnostics › Debug
    app.router.add_get("/api/debug/info", handle_debug_info)
    app.router.add_post("/api/debug/log_level", handle_debug_log_level)
    app.router.add_post("/api/debug/restart", handle_debug_restart)
    return app


def _dumps(data) -> str:
    return json.dumps(data, default=str)


def _unavailable() -> web.Response:
    return web.json_response({"status": "error", "message": "Not available"}, status=501)


def _bad_request(err) -> web.Response:
    return web.json_response({"status": "error", "message": str(err)}, status=400)


async def handle_index(request: web.Request) -> web.Response:
    index = request.app["static_dir"] / "index.html"
    # Never cached: after an update the browser (or HA's ingress) must not
    # keep showing the old page
    return web.Response(body=index.read_bytes(), content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-store, max-age=0"})


async def handle_get_state(request: web.Request) -> web.Response:
    return web.json_response(request.app["shared_state"].to_dict(), dumps=_dumps)


async def handle_events(request: web.Request) -> web.StreamResponse:
    """The state as Server-Sent Events: once straight away, then on every
    change (within ~1 s), and at least every EVENTS_KEEPALIVE seconds."""
    app = request.app
    stop: asyncio.Event = app["events_stop"]
    resp = web.StreamResponse(headers={
        "Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
    })
    await resp.prepare(request)
    last_sig, last_sent = None, 0.0
    app["event_clients"]["gui"] += 1
    try:
        while not stop.is_set():
            data = app["shared_state"].to_dict()
            sig = {k: v for k, v in data.items() if k not in LIVE_FIELDS}
            now = time.monotonic()
            if sig != last_sig or now - last_sent >= EVENTS_KEEPALIVE:
                await resp.write(f"data: {_dumps(data)}\n\n".encode())
                last_sig, last_sent = sig, now
            try:
                await asyncio.wait_for(stop.wait(), EVENTS_CHECK_INTERVAL)
            except asyncio.TimeoutError:
                pass
    except (ConnectionResetError, ConnectionError):
        pass  # page closed
    finally:
        app["event_clients"]["gui"] -= 1
    return resp


async def _close_event_streams(app: web.Application) -> None:
    """End open event streams so shutting down isn't held up by them."""
    app["events_stop"].set()


async def handle_health(request: web.Request) -> web.Response:
    app = request.app
    out = app["health"].snapshot() if app["health"] is not None else {}
    link = app["ha_link"]
    out["home_assistant"] = None if link is None else {
        "available": link.available, "connected": link.connected, "error": link.error,
    }
    out["event_streams"] = dict(app["event_clients"])
    return web.json_response(out, dumps=_dumps)


# --- The house (src/house.py) and its rooms' lights (src/lights.py) -----------------


async def handle_card_js(request: web.Request) -> web.Response:
    """The drawing and the dashboard card (static/house-view-card.js), for this page."""
    from src.card_install import card_js
    health = request.app["health"]
    return web.Response(text=card_js(health.version if health is not None else "dev"), content_type="application/javascript",
                        charset="utf-8", headers={"Cache-Control": "no-store, max-age=0"})


async def handle_editor_js(request: web.Request) -> web.Response:
    """The Edit tab's own script, read when it's first opened."""
    return web.Response(text=(request.app["static_dir"] / "editor.js").read_text(encoding="utf-8"), content_type="application/javascript",
                        charset="utf-8", headers={"Cache-Control": "no-store, max-age=0"})


def _house(app: web.Application) -> dict:
    from src.card_data import payload
    store = app["store"]
    return {**payload(store.house, app["app_settings"].data), "sample": store.sample, "previous": store.has_previous}


async def handle_get_house(request: web.Request) -> web.Response:
    """What the page draws: {"house", "rooms", "view", "sample"}, as in the card's file."""
    return web.json_response(_house(request.app))


async def handle_set_house(request: web.Request) -> web.Response:
    """A house file, checked and kept (Settings › Your house)."""
    from src.house import check, too_new
    app = request.app
    try:
        data, health = await request.json(), app["health"]
        only = isinstance(data, dict) and set(data) == {"check"}  # (looked at, not kept: the page draws it first)
        data = data["check"] if only else data
        needs = too_new(data, health.version if health is not None else None)
        if needs:
            return _bad_request(f"This house file needs House View {needs}, and this is {health.version}: update the add-on first")
        if only:
            check(data)
            return web.json_response({"status": "ok"})
        app["store"].save(data)
    except json.JSONDecodeError:
        return _bad_request("This isn't a house file")
    except (ValueError, TypeError, KeyError) as err:
        return _bad_request(err)
    except OSError as err:
        return web.json_response({"status": "error", "message": f"Couldn't keep it: {err}"}, status=500)
    app["changed"]()
    return web.json_response({"status": "ok"})


async def handle_previous_house(request: web.Request) -> web.Response:
    """The house file before this one, back in use."""
    try:
        request.app["store"].previous()
    except (OSError, ValueError) as err:
        return _bad_request(err)
    request.app["changed"]()
    return web.json_response({"status": "ok"})


async def handle_sample_house(request: web.Request) -> web.Response:
    request.app["store"].use_sample()
    request.app["changed"]()
    return web.json_response({"status": "ok"})


async def handle_get_rooms(request: web.Request) -> web.Response:
    """The house's floors and rooms, and the lights chosen for each."""
    from src.house import cameras, cars, decorated, floors, places
    from src.links import PART_DOMAINS, aircon, parts
    app = request.app
    chosen = app["app_settings"].data
    return web.json_response({"floors": floors(app["store"].house), "places": places(app["store"].house), "rooms": app["app_settings"].data["rooms"],
                              "climate": app["app_settings"].data["climate"], "aircon": aircon(app["store"].house), "control": app["app_settings"].data["control"],
                              "cars": cars(app["store"].house), "home": app["app_settings"].data["cars"], "carStats": app["app_settings"].data["car_stats"],
                              "cameras": cameras(app["store"].house), "cams": chosen["cameras"],
                              "pages": app["app_settings"].data["pages"], "tap": chosen["tap"],
                              "things": chosen["things"], "energy": chosen["energy"], "linked": chosen["parts"],
                              "parts": [{"key": p["key"], "name": p["name"], "t": p["t"], "rooms": p["rooms"]} for p in parts(app["store"].house)
                                        if not p.get("spare") or p["key"] in chosen["parts"]],
                              "decorIn": decorated(app["store"].house), "partDomains": PART_DOMAINS})


async def handle_suggest_rooms(request: web.Request) -> web.Response:
    """Lights that look like they're in a room, by their area or name (src/lights.py suggest);
    ?what=things: its other sensors, blinds and so on (src/links.py)."""
    from src.house import floors, places
    from src.lights import suggest
    app = request.app
    link = app["ha_link"]
    if link is None or not link.available:
        return web.json_response({"status": "error", "message": "Not connected to Home Assistant"}, status=502)
    try:
        entities = await link.list_entities()
    except Exception as err:
        return web.json_response({"status": "error", "message": f"Couldn't list your lights: {err}"}, status=502)
    try:
        areas = await link.areas()
    except Exception as err:
        logger.info("Home Assistant's areas couldn't be read (%s): suggesting by name only", err)
        areas = {}
    entities, chosen = [{**e, "area": areas.get(e["entity_id"])} for e in entities], app["app_settings"].data
    if request.query.get("what") == "things":
        from src.links import worth_suggesting
        found = suggest(floors(app["store"].house), entities, chosen["things"], worth_suggesting)
    else:
        found = suggest(places(app["store"].house), entities, chosen["rooms"])
    return web.json_response({"rooms": found})


async def handle_pages(request: web.Request) -> web.Response:
    """Your dashboards and their views, for the rooms to open (src/pages.py)."""
    from src.pages import find
    link = request.app["ha_link"]
    if link is None or not link.connected:
        return web.json_response({"status": "error", "message": "Not connected to Home Assistant"}, status=502)
    try:
        return web.json_response({"pages": await find(link.query)})
    except Exception as err:
        return web.json_response({"status": "error", "message": f"Couldn't list your dashboards: {err}"}, status=502)


async def handle_camera(request: web.Request) -> web.Response:
    """?id=: the picture from one of the house's cameras just now, for the page (the dashboard card
    asks Home Assistant itself). Only a camera chosen in Settings."""
    app = request.app
    link = app["ha_link"]
    feed = (app["app_settings"].data["cameras"].get(request.query.get("id", "")) or {}).get("feed")
    if not feed:
        return web.json_response({"status": "error", "message": "No camera is chosen for this one (Settings)"}, status=404)
    if link is None or not link.available:
        return web.json_response({"status": "error", "message": "Not connected to Home Assistant"}, status=502)
    try:
        body, kind = await link.camera_picture(feed)
    except Exception as err:
        logger.debug("No picture from %s: %s", feed, err)
        return web.json_response({"status": "error", "message": "The camera didn't give a picture"}, status=502)
    return web.Response(body=body, content_type=kind, headers={"Cache-Control": "no-store"})


async def handle_control(request: web.Request) -> web.Response:
    """{"domain", "service", "data"}: a light turned on or off, or the heating set (src/controls.py).
    The dashboard card asks Home Assistant itself, as whoever's signed in."""
    from src.controls import request as wanted
    app = request.app
    link = app["ha_link"]
    try:
        domain, service, data, ids = wanted(await request.json(), app["controllable"]())
    except (ValueError, TypeError, json.JSONDecodeError) as err:
        return _bad_request(err)
    if link is None or not link.connected:
        return web.json_response({"status": "error", "message": "Not connected to Home Assistant"}, status=502)
    try:
        await link.call_service(domain, service, data, {"entity_id": ids})
    except Exception as err:
        logger.info("%s.%s for %s didn't work: %s", domain, service, ", ".join(ids), err)
        return web.json_response({"status": "error", "message": str(err) or "Home Assistant didn't answer"}, status=502)
    return web.json_response({"status": "ok"})


async def handle_card_token(request: web.Request) -> web.Response:
    """A new private name for the card's house file (src/card_data.py): the old one stops working."""
    cd = request.app["card_data"]
    if cd is None:
        return _unavailable()
    cd.new_token()
    request.app["changed"]()
    return web.json_response({"status": "ok"})


# --- Your Home Assistant entities (src/ha_link.py) -------------------------------


async def handle_get_sensors(request: web.Request) -> web.Response:
    link = request.app["ha_link"]
    if link is None:
        return _unavailable()
    return web.json_response(link.snapshot(), dumps=_dumps)


async def handle_set_sensors(request: web.Request) -> web.Response:
    link = request.app["ha_link"]
    if link is None:
        return _unavailable()
    try:
        await link.update_settings(await request.json())
    except (ValueError, TypeError, json.JSONDecodeError) as err:
        return _bad_request(err)
    return web.json_response({"status": "ok", **link.snapshot()}, dumps=_dumps)


async def handle_sensor_entities(request: web.Request) -> web.Response:
    link = request.app["ha_link"]
    if link is None:
        return _unavailable()
    try:
        entities = await link.list_entities()
    except Exception as err:
        return web.json_response({"status": "error", "message": f"Couldn't list entities: {err}"}, status=502)
    return web.json_response({"entities": entities, "available": link.available}, dumps=_dumps)


# --- Settings made on the web page (src/app_settings.py) --------------------------


async def handle_get_settings(request: web.Request) -> web.Response:
    settings = request.app["app_settings"]
    if settings is None:
        return _unavailable()
    return web.json_response(dict(settings.data))


async def handle_set_settings(request: web.Request) -> web.Response:
    settings = request.app["app_settings"]
    if settings is None:
        return _unavailable()
    try:
        out = settings.update(await request.json())
    except (ValueError, TypeError, json.JSONDecodeError) as err:
        return _bad_request(err)
    return web.json_response({"status": "ok", **out})


# --- Diagnostics › Debug (src/debug_tools.py) ---------------------------------------


async def handle_debug_info(request: web.Request) -> web.Response:
    """The log level, the add-on's options (secrets hidden) and the last ?lines= log lines."""
    debug = request.app["debug"]
    if debug is None:
        return _unavailable()
    try:
        lines = int(request.query.get("lines", 200))
    except ValueError:
        lines = 200
    return web.json_response(debug.info(lines), dumps=_dumps)


async def _debug_call(request: web.Request, apply) -> web.Response:
    debug = request.app["debug"]
    if debug is None:
        return _unavailable()
    try:
        body = await request.json() if request.can_read_body else {}
        if not isinstance(body, dict):
            raise ValueError("Send a JSON object")
        out = apply(debug, body)
        if asyncio.iscoroutine(out):
            out = await out
    except (ValueError, TypeError, json.JSONDecodeError) as err:
        return _bad_request(err)
    return web.json_response({"status": "ok", **(out or {})}, dumps=_dumps)


async def handle_debug_log_level(request: web.Request) -> web.Response:
    """{"level": "debug"|"info"|"warning"|"error"}, saved (src/app_settings.py)."""
    return await _debug_call(request, lambda d, b: d.set_log_level(b.get("level")))


async def handle_debug_restart(request: web.Request) -> web.Response:
    return await _debug_call(request, lambda d, b: d.restart())
