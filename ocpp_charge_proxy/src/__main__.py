from __future__ import annotations

import asyncio
import datetime
import inspect
import logging
import os
import signal
import sys
import time
from typing import Optional

import websockets
import websockets.exceptions
import aiohttp
from aiohttp import web

from src.api import create_api_app
from src.auth_key import AuthKey, refused_status
from src.client import ChargePoint, ChargePointOffline
from src.debug_tools import DebugTools, install_log_buffer
from src.app_settings import AppSettings
from src.config import load_config, starting_current_amps
from src.gui_data import GuiSources, Health, PowerHistory, sample_loop
from src.ha_history import ChartHistory
from src.automation import AUTO_SOURCE, CAR_PLUGGED_SOURCE, CHARGE_NOW_SOURCE, Automation, charge_shown, auto_plug_charge, automation_loop, SLOT_LEAD_MIN
from src.ha_link import READ_WARN_S, HaLink
from src import auto_schedule, jsonfile, log_filters, log_notify, migrate, schedule_notify, suppliers
from src.persistence import Persistence
from src.shared_state import SharedState
from src.activity import ActivityLog, LogEvents
from src.ready_nudge import ReadyNudge
from src.stop_watch import StopWatch, slots_text

logger = logging.getLogger("ocpp_charge_proxy")

SAVING_READ_S = 300  # the saving sessions calendar is read this often
SAVING_TICK_S = 30  # and the schedule checked against it this often
# Plug-ins and unplugs done by hand: they still happen in read only mode (Settings)
HAND_SOURCES = ("web page", "Home Assistant", "charge now", "charge now cancelled")
AUTO_READ_S = 120  # the automatic schedule's rates are read this often
AUTO_TICK_S = 15  # and it's checked (planned again if they or the schedule changed) this often
POPULATE_TICK_S = 300  # Populate schedule from load › Update automatically: how often it looks whether it's due
POPULATE_HOUR = 12  # ...once a day from this hour (local): charging's usually over by midday
POPULATE_RETRY_S = 3600  # ...and after it couldn't, tries again this long after
AUTO_WAIT_SUPPLIER_S = 180  # after a start, how long it waits for the supplier's integration before planning without it
# No User-Agent on the connection: the library's own ("Python/3.x websockets/x")
# isn't what a charger sends, and chargers usually send none. Only passed if this
# websockets version has the option (otherwise it couldn't connect at all).
_NO_USER_AGENT: dict = {}
try:
    if "user_agent_header" in inspect.signature(websockets.connect).parameters:
        _NO_USER_AGENT["user_agent_header"] = None
except (TypeError, ValueError):
    pass
BACKOFF_STEPS = [5, 10, 30, 60]  # then every 60 s: back soon after an outage
# The simulated car: wait after StartTransaction, then ramp up (Settings tab)
DEFAULT_START_DELAY_S = 3.0
DEFAULT_RAMP_UP_S = 5.0

# s6-overlay gives services ~3s after SIGTERM before SIGKILL, so the goodbye
# messages to the server must fit comfortably inside that window.
SHUTDOWN_STOP_TX_TIMEOUT = 1.5
SHUTDOWN_STATUS_TIMEOUT = 1.0


def _http_error(err: Exception) -> str:
    """A short reason for a failed request to Home Assistant, e.g. "502 Bad Gateway"."""
    if isinstance(err, aiohttp.ClientResponseError):
        return f"{err.status} {err.message}".strip()
    return "timed out" if isinstance(err, asyncio.TimeoutError) else (str(err) or type(err).__name__)


def cycle_failed(what: str, err: Exception, ha_link) -> None:
    """A loop's round failed: a warning with where, unless it's only Home Assistant not answering while it restarts."""
    away = isinstance(err, (aiohttp.ClientError, asyncio.TimeoutError, ConnectionError))
    if away and ha_link.settling:
        logger.info("%s: Home Assistant isn't answering (%s): trying again", what, _http_error(err))
    else:
        logger.warning("%s failed", what, exc_info=err)


async def _graceful_shutdown(cp: ChargePoint) -> None:
    """Tell the server we're going away, while the socket is still open."""
    from ocpp.v16.enums import ChargePointStatus as CPS, Reason

    if cp.suspend_for_restart():
        # Like a charger losing its connection: no StopTransaction and no
        # Unavailable, so the server can carry on with the session after
        # the restart (src/client.py)
        return
    online = cp.is_online
    logger.info(
        "Shutting down: %s",
        "notifying OCPP server" if online
        else "offline, StopTransaction will be held and sent on next connection",
    )
    if cp._transaction_id is not None:
        try:
            await asyncio.wait_for(
                cp._do_stop_transaction(
                    final_state=CPS.unavailable, reason=Reason.reboot,
                ),
                SHUTDOWN_STOP_TX_TIMEOUT,
            )
        except Exception:
            logger.warning("Could not stop transaction during shutdown", exc_info=True)
    if not cp.is_online:
        return
    try:
        await asyncio.wait_for(cp.send_status_unavailable(), SHUTDOWN_STATUS_TIMEOUT)
        logger.info("Sent Unavailable status to server")
    except Exception:
        logger.warning("Could not send Unavailable status during shutdown", exc_info=True)


async def _cancel_all(tasks) -> None:
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def run() -> None:
    config = load_config()

    data_dir = os.environ.get("IO_DATA_DIR", "/data")
    os.makedirs(data_dir, exist_ok=True)
    # Settings imported from another install (Diagnostics › Move to another install), used
    # before anything reads /data (src/migrate.py); logged once logging is set up, below
    imported = migrate.apply_pending(data_dir, suppliers.OVERRIDE_PATH)
    if imported:
        suppliers.refresh(force=True)
    # Saving /data's files from now on: in a background thread, so a slow disk (an SD card)
    # never holds up the charger's messages or Home Assistant (src/jsonfile.py)
    jsonfile.start_background()
    persistence = Persistence(data_dir=data_dir)
    # Log level and continue session: set on the web page, no longer add-on options
    app_settings = AppSettings(persistence)
    if not app_settings.data["setup_done"] and persistence.load_energy_register_wh() > 0:
        app_settings.data["setup_done"] = True  # it's charged before: not new, so no Getting started card

    log_level = getattr(logging, app_settings.log_level.upper(), logging.INFO)
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

    logging.basicConfig(
        level=log_level,
        format=log_format,
        stream=sys.stdout,
    )
    log_filters.install()  # Heartbeat and periodic MeterValues lines at DEBUG, not INFO
    for line in imported:
        logger.info("Settings from another install: %s", line)
    log_buffer = install_log_buffer(log_format)  # recent lines for Diagnostics › Debug
    # Warnings and errors, for their notifications (Settings › Notifications; src/log_notify.py)
    log_notifier = log_notify.LogNotifier()
    logging.getLogger().addHandler(log_notify.LogNotifyHandler(log_notifier, time.monotonic))

    if config.missing:
        logger.warning("Not set up yet: enter your supplier's %s on the add-on's Configuration tab in Home "
                       "Assistant, then restart it", ", ".join(config.missing))
    else:
        logger.info("Starting OCPP Charge Proxy, connecting to %s", config.redacted_url)
    # What it did and why (src/activity.py): the Overview's and Sessions tab's list; warnings too
    activity = ActivityLog(data_dir)
    logging.getLogger().addHandler(LogEvents(activity))
    activity.add("Started", f"Version {os.environ.get('ADDON_VERSION') or 'dev'}: after an update, a restart "
                 "or Home Assistant starting", cat=("other",), who="The add-on")
    # The supplier defaults, to copy your changes from (src/suppliers.py)
    if suppliers.write_example():
        logger.debug("Supplier defaults copied to %s/suppliers.example.json", os.path.dirname(suppliers.OVERRIDE_PATH))

    # Seed energy register if initial_energy_wh is set (cleared by s6 run script)
    if config.initial_energy_wh > 0:
        if persistence.seed_energy_register_wh(config.initial_energy_wh):
            logger.info("Energy register set to %d Wh from config", config.initial_energy_wh)
        else:
            logger.warning(
                "initial_energy_wh=%d ignored: stored energy register is already "
                "%d Wh and the meter must never go backwards.",
                config.initial_energy_wh, persistence.load_energy_register_wh(),
            )

    shared_state = SharedState()
    # Report the stored energy register from the start. The API comes up
    # before the first meter reading; serving the default 0 meant HA's
    # total_increasing Energy sensor saw stored -> 0 -> stored on every restart
    # and recorded the whole register as new consumption.
    shared_state.energy_kwh = persistence.load_energy_register_wh() / 1000.0

    # SIGTERM/SIGINT are handled inside the event loop so shutdown runs as
    # normal async code (a plain signal.signal handler raising SystemExit
    # fires outside our coroutines and kills the process before we can
    # notify the server).
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _on_signal(sig: signal.Signals) -> None:
        logger.info("%s received", sig.name)
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _on_signal, sig)
        except (NotImplementedError, RuntimeError):
            pass  # e.g. Windows dev runs — fall back to default behaviour

    stop_task = asyncio.create_task(stop_event.wait())

    # --- Command callbacks for the API ---
    def read_only(action: str, source: str) -> bool:
        """Settings › Read only: nothing plugs in or unplugs by itself (the schedule, auto
        re-plug, auto plug-in, the car plugged in sensor, off-peak times...). What you do by
        hand (the page, the Plugged In helper, Charge now) still does. Logged, not done."""
        if source in HAND_SOURCES or not ha_link.settings.get("read_only"):
            return False
        logger.info("Read only: would %s now (%s), but doesn't", action, source)
        return True

    async def ready_time_guarded(unplug, note: bool = True):
        """Your supplier's ready time: not changed in read only mode. note: in What it did and why
        (the ready time nudge notes its own)."""
        if ha_link.settings.get("read_only"):
            logger.info("Read only: would set the ready time to %s, but doesn't", unplug.strftime("%a %H:%M"))
            return {"unplug": unplug.isoformat(timespec="minutes"), "error": "Read only: not set", "permanent": True}
        out = await ha_link.set_ready_time(unplug)
        if note and out.get("ready"):
            activity.add(f"Ready time set to {out['ready']}",
                         f"So {supplier_name()} plans the charge to finish by the schedule's unplug at {unplug.strftime('%H:%M')}"
                         + ("" if unplug.date() == datetime.date.today() else f" on {unplug.strftime('%a')}") + ".",
                         cat=("schedule", "supplier"), who="Your schedule",
                         details=[["Entity", out.get("entity_id")]], go="settings:ready")
        return out

    def supplier_name() -> str:
        try:
            return ha_link.smart_charging().get("provider") or "your supplier"
        except Exception:
            return "your supplier"

    # Who plugged in or unplugged, and why, for What it did and why
    WHO = {"web page": "You (this page)", "Home Assistant": "You (the Plugged In helper)",
           "charge now": "Charge now", "charge now cancelled": "Charge now", "auto re-plug": "Auto re-plug",
           "off-peak time": "An off-peak time", "schedule off": "Your schedule", "schedule": "Your schedule"}

    def note_plug(plugged: bool, source: str) -> None:
        try:
            now = automation._now()
            why, title, who = "", "Plugged in" if plugged else "Unplugged", WHO.get(source) or (source[:1].upper() + source[1:])
            if source == "schedule" and plugged:
                last = automation.last_event(now)
                kind = ((last or (None, {}))[1] or {}).get("source")
                end = automation.next_unplug(now)
                what = {"auto_schedule": "the automatic schedule's block", "charge_now": "Charge now",
                        "auto_plug": "auto plug-in", "car_plugged": "the car plugged in sensor",
                        "saving_session": "the charge before a saving session"}.get(kind, "your slot")
                title = "Plugged in for " + ("the automatic schedule" if kind == "auto_schedule" else what)
                who = "Automatic schedule" if kind == "auto_schedule" else who
                why = (f"The start of {what}" + (f", until {end.strftime('%H:%M')}" if end else "") + ".")
            elif source == "schedule":
                why = f"The schedule's unplug at {now.strftime('%H:%M')}."
            elif source == "schedule off":
                why = "The schedule was turned off while it had the car plugged in."
            elif source == "auto re-plug":
                why = (f"Nothing planned by {supplier_name()} since it was plugged in: plugged back in so it "
                       "sees a new car" if plugged else "Unplugged for a moment, to plug back in.")
            elif source == "off-peak time":
                why = "Not charged in an off-peak time: plugged in again when it ends."
            elif source in ("web page", "Home Assistant"):
                why = "By hand."
            activity.add(title, why, cat=("charging", "schedule") if source.startswith("schedule") else ("charging",),
                         who=who)
        except Exception:
            logger.debug("Activity: plug not noted", exc_info=True)

    async def do_plug(source: str = "web page"):
        from ocpp.v16.enums import ChargePointStatus as CPS
        if cp is None or read_only("plug in", source):
            return
        # Already plugged in (or charging): nothing to do
        if cp.state in (CPS.preparing, CPS.charging, CPS.suspended_ev, CPS.suspended_evse):
            return
        cp.state = CPS.preparing
        shared_state.state = cp.state
        cp.set_plugged_in(True, source)
        note_plug(True, source)
        try:
            await cp.send_status()
        except Exception:
            logger.warning("Failed to send status after plug", exc_info=True)

    async def do_unplug(source: str = "web page"):
        from ocpp.v16.enums import ChargePointStatus as CPS
        if cp is None or read_only("unplug", source):
            return
        # Unplugged straight away, so the page and Home Assistant see it
        cp.set_plugged_in(False, source)
        note_plug(False, source)
        shared_state.state = CPS.available
        if cp._transaction_id is not None:
            # final_state, so the stop doesn't put the connector back to Preparing
            from ocpp.v16.enums import Reason
            await cp._do_stop_transaction(
                final_state=CPS.available, reason=Reason.ev_disconnected,
            )
        # (plugged in again while it was stopping: that stands)
        cp.state = CPS.preparing if cp._plugged_in else CPS.available
        shared_state.state = cp.state
        try:
            await cp.send_status()
        except Exception:
            logger.warning("Failed to send status after unplug", exc_info=True)

    async def do_set_current(amps: int):
        if cp is not None:
            cp.set_max_current(amps)

    async def do_set_power(power_kw: float | None):
        if cp is not None:
            cp.set_power_override(power_kw)

    async def do_set_soc(soc: float | None):
        if cp is not None:
            cp.set_soc(soc)
            try:
                await cp._apply_profile_state()  # car full / no longer full
            except Exception:
                logger.warning("Failed to apply SoC change", exc_info=True)

    # One ChargePoint for the life of the process: like a real charger it
    # keeps charging (and its transaction) across a dropped connection, and
    # holds transaction messages until it can send them.
    cp = ChargePoint(
        id=config.chargepoint_id,
        connection=None,
        persistence=persistence,
        current_amps=starting_current_amps(persistence),
        resume_on_restart=app_settings.continue_session,
        shared_state=shared_state,
        start_delay_s=DEFAULT_START_DELAY_S,  # until set on the Settings tab
        ramp_up_s=DEFAULT_RAMP_UP_S,
    )
    # The connection password, as your supplier may change it (src/auth_key.py)
    auth = AuthKey(persistence, config.password)
    cp.on_auth_key = auth.set_new
    cp.auth_status = lambda: {"rotated": auth.rotated}

    # Something new from your supplier: a notification, if they're on (Settings › Notifications)
    def announce_news(item: dict) -> None:
        if not (ha_link.settings.get("notify_supplier") and ha_link.settings.get("notify_service")):
            return
        text = f"{item['what']}: {item['name']}" + (f" ({item['detail']})" if item.get("detail") else "")
        asyncio.get_running_loop().create_task(
            ha_link.notify("Something new from your supplier", text + "\nDiagnostics › Health › Supplier", force=True))
    cp.news.on_new = announce_news
    health = Health()
    history = PowerHistory()  # the chart's last hour; older comes from HA's history
    automation = Automation(data_dir)  # the schedule and auto re-plug: Automations tab
    automation.on_activity = lambda title, why, details: activity.add(
        title, why, cat=("schedule",), who="Automatic schedule", details=details)
    automation.publish(shared_state)
    # Your HA sensors (power, SoC, car plugged in: Settings tab; auto
    # plug-in: Automations tab) and the add-on's own HA entities (Plugged In helper, Power, Energy,
    # Current)
    ha_link = HaLink(
        data_dir, shared_state,
        set_power=cp.set_power_override,
        set_soc=do_set_soc,
        plug=do_plug,
        unplug=do_unplug,
    )
    cp.set_voltage_source(ha_link.voltage)  # Settings › Voltage: a sensor, a set value, or 230 V
    # Settings › Next slot sensors: each slot dropped this long before it starts
    automation.slot_lead = lambda: int(ha_link.settings.get("slot_lead_min", SLOT_LEAD_MIN))

    # Supplier stops (src/stop_watch.py): each RemoteStop, with the supplier's plan and the schedule
    # then, watched if its plan was still charging; in the diagnostics bundle
    def stop_snapshot() -> dict:
        now = automation._now()
        since = automation.in_plug_window(now)
        unplug = automation.next_unplug(now) if since else None
        return {"charger": {"state": str(getattr(shared_state.state, "value", shared_state.state)),
                            "plugged_in": bool(shared_state.plugged_in)},
                "schedule": {"plugged_in_since": since.isoformat() if since else None,
                             "next_unplug": unplug.isoformat() if unplug else None,
                             "ready_time": automation.ready_status},
                "supplier": ha_link.dispatch_slots()}
    stop_watch = StopWatch(data_dir, snapshot=stop_snapshot)
    # Settings › Move the ready time after a stop (src/ready_nudge.py): after a mid-plan stop, the
    # supplier's ready time 30 min later until its plan changes
    def nudge_note(f: dict) -> None:
        """Each step of the ready time nudge: on the stop's record, and in What it did and why."""
        stop_watch.note(f)
        text = str(f.get("ready_time") or "")
        if text.startswith("moved from "):
            a, _, b = text[len("moved from "):].partition(" to ")
            activity.add(f"Ready time moved to {b}", f"{supplier_name()[:1].upper() + supplier_name()[1:]} stopped with its own "
                         f"plan still charging: {b} instead of {a} makes it plan again. It's put back once its plan changes.",
                         cat=("supplier", "schedule"), who="Ready time nudge", go="settings:ready-nudge")
        elif text.startswith("put back to "):
            to, _, why = text[len("put back to "):].partition(" (")
            activity.add(f"Ready time put back to {to}", (why.rstrip(")") or "").capitalize() + ".",
                         cat=("supplier", "schedule", "problems"), who="Ready time nudge", level="ok", go="settings:ready-nudge")
        elif text:
            activity.add("Ready time " + text.split(":")[0], text, cat=("supplier", "schedule"), who="Ready time nudge",
                         go="settings:ready-nudge")

    nudge = ReadyNudge(
        data_dir, set_ready=lambda unplug: ready_time_guarded(unplug, note=False), current=ha_link.ready_time_value,
        plan_sig=lambda: [(s.get("start"), s.get("end"), s.get("source"))
                          for s in (ha_link.dispatch_slots().get("slots") or [])],
        plugged=lambda: bool(shared_state.plugged_in),
        enabled=lambda: bool(ha_link.settings.get("nudge_ready", True)),
        note=nudge_note)
    stop_watch.nudge_info = nudge.info

    async def ready_again() -> dict:
        """The plan check's "Set it back": the ready time set again as at the plug-in (the schedule's next unplug)."""
        from src.automation.loop import apply_ready_time
        if (automation.in_plug_window() or automation.in_charge_window()) is None:
            return {"error": "The schedule doesn't have the car plugged in now"}
        return await apply_ready_time(automation, ready_time_guarded)

    def supplier_stopped(session: dict) -> dict:
        ev = stop_watch.supplier_stopped(session)
        if ev.get("kind") == "mid-plan":
            asyncio.get_running_loop().create_task(nudge.stopped())
        try:
            who = supplier_name()[:1].upper() + supplier_name()[1:]
            ses = ev.get("session") or {}
            took = (f"{ses['minutes']:.0f} min" if isinstance(ses.get("minutes"), (int, float)) else None)
            kwh = (f"{ses['energy_kwh']:.2f} kWh" if isinstance(ses.get("energy_kwh"), (int, float)) else None)
            slots = (ev.get("supplier") or {}).get("slots") or []
            details = [["Session", " · ".join(x for x in (took, kwh) if x)], ["Its plan then", slots_text(slots)]]
            if ev.get("kind") == "mid-plan":
                ends = [datetime.datetime.fromisoformat(str(x["end"]).replace("Z", "+00:00")) for x in slots if x.get("end")]
                until = max(ends).astimezone().strftime("%H:%M") if ends else "later"
                activity.add(f"{who} stopped mid-plan", f"Its own plan was still charging until {until}, and the schedule "
                             "had the car plugged in" + (": the ready time is moved 30 min later so it plans again."
                                                         if ha_link.settings.get("nudge_ready", True) else "."),
                             cat=("supplier", "charging", "problems"), who="Your supplier", level="warn", details=details,
                             go="settings:ready-nudge")
            else:
                activity.add(f"{who} stopped charging", ("After " + ", ".join(x for x in (took, kwh) if x) + ".") if took or kwh
                             else "", cat=("supplier", "charging"), who="Your supplier", details=details)
        except Exception:
            logger.debug("Activity: stop not noted", exc_info=True)
        return ev

    def supplier_started() -> None:
        stop_watch.supplier_started()
        try:
            who = supplier_name()[:1].upper() + supplier_name()[1:]
            now = datetime.datetime.now(datetime.timezone.utc)
            at = lambda t: datetime.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
            slots = [s for s in ha_link.dispatch_slots().get("slots") or [] if s.get("start") and s.get("end")]
            slot = next((s for s in slots if at(s["start"]) <= now < at(s["end"])), None)
            hm = lambda t: at(t).astimezone().strftime("%H:%M")
            why = (f"Its smart slot {hm(slot['start'])}–{hm(slot['end'])}." if slot
                   else "Not in a slot of its plan the add-on knows of (its plan may not have updated yet, or a boost).")
            activity.add(f"{who} started charging", why, cat=("supplier", "charging"), who="Your supplier")
        except Exception:
            logger.debug("Activity: start not noted", exc_info=True)
    cp.on_supplier_stop = supplier_stopped
    cp.on_supplier_start = supplier_started

    def supplier_plan() -> dict:
        """For the schedule's plan check: while the ready time's moved, the one it was, and the
        supplier's slots planned to the moved time as if to that one (until it plans again)."""
        return nudge.shown_plan(ha_link.supplier_plan())

    async def stop_watch_loop() -> None:
        while True:
            stop_watch.tick()
            try:
                await nudge.tick()
            except Exception as err:
                cycle_failed("Ready time nudge", err, ha_link)
            await asyncio.sleep(30)

    def _health_info() -> dict:
        info = health.snapshot()
        info["held_messages"] = cp.held_messages_info()
        info["last_heartbeat"] = shared_state.last_heartbeat
        info["connected_to_server"] = shared_state.connected_to_server
        info["server"] = config.server_hostname
        info["chargepoint_id"] = config.chargepoint_id
        info["missing"] = config.missing  # (your supplier's details not entered yet)
        info["setup_done"] = app_settings.data["setup_done"]
        info["home_assistant"] = {"available": ha_link.available, "connected": ha_link.connected, "error": ha_link.error}
        info["smart_charging"] = ha_link.smart_charging_health()
        return info

    charts = ChartHistory(ha_link, soc_entity=lambda: ha_link.settings.get("soc_entity") or None, recent=history)
    gui = GuiSources(
        message_log=cp.message_log,
        history=charts,
        sessions=cp.sessions_info,
        provider=cp.provider_info,
        health=_health_info,
    )
    async def plan_charge(hours: float, source: str = AUTO_SOURCE, dry_run: bool = False) -> dict:
        sc = ha_link.smart_charging()
        automation.limit_reset = sc.get("limit_reset")  # e.g. Octopus: 12:00
        # (Automations › Auto plug-in, also for Charge now; the car plugged in sensor has its own)
        automation.trim_from = ha_link.settings.get("plug_trim_from" if source == CAR_PLUGGED_SOURCE else "trim_from") or "start"
        plan = await auto_plug_charge(
            automation, hours,
            set_ready_time=ready_time_guarded if sc.get("found") else None,
            ready_times=ha_link.ready_times,
            # Your supplier's daily limit (Octopus: 6 hours, or as set on the
            # Settings tab): kept to only while Force schedule on supplier is
            # on, as for the schedule
            cap_min=(sc.get("limit_min") if automation.ready_time and not automation.override_guards else None),
            provider=sc.get("provider") or "your supplier",
            source=source,
            dry_run=dry_run,
        )
        if not dry_run:
            automation.publish(shared_state)
        return plan

    async def charge(hours: float, source: str, plug_source: str, confirm: bool = True,
                     expect: Optional[dict] = None) -> dict:
        """Plug in and add the charge to the schedule (auto plug-in, the car
        plugged in sensor, Charge now). Not plugged in during an off-peak
        time: it plugs in when that ends, if the charge still has time left.
        Charge now asks first (confirm) if it would go over the daily limit. expect: what the
        page showed when it asked ({over, moved}): changed since (e.g. the automatic schedule
        planned again), it asks again."""
        preview = await plan_charge(hours, source, dry_run=True)
        over = preview.get("over")
        if not confirm and over and over["added"] > 0:
            return {"needs_confirm": True, "plan": preview}
        if confirm and isinstance(expect, dict) and over and over["added"] > 0 \
                and charge_shown(expect) != charge_shown({"over": over, "moved": preview.get("moved")}):
            return {"needs_confirm": True, "changed": True, "plan": preview}
        if preview.get("plug_now"):
            await do_plug(source=plug_source)
        elif shared_state.plugged_in:
            await do_unplug(source="off-peak time")
        return {"plan": await plan_charge(hours, source)}

    async def on_auto_plug(hours: float, source: str = AUTO_SOURCE, plug_source: str = "auto plug-in (low SoC)") -> None:
        await charge(hours, source, plug_source)

    async def charge_now(hours: float, confirm: bool = False, expect: Optional[dict] = None) -> dict:
        """The Charge now button: as auto plug-in, but asks first if it would
        take any 24 hours over the daily limit (the page shows what'd happen)."""
        return await charge(hours, CHARGE_NOW_SOURCE, "charge now", confirm, expect)

    async def cancel_charge_now() -> dict:
        """Charge now's Cancel: out of the schedule, and unplugged unless a slot (or
        another charge) has the car plugged in now."""
        removed = automation.cancel_charge(CHARGE_NOW_SOURCE)
        unplugged = False
        if removed and shared_state.plugged_in and automation.in_plug_window() is None \
                and automation.in_charge_window() is None:
            await do_unplug(source="charge now cancelled")
            unplugged = True
        automation.publish(shared_state)
        return {"removed": removed, "unplugged": unplugged}

    ha_link.on_auto_plug = on_auto_plug

    async def saving_sessions_loop() -> None:
        """Saving sessions, free electricity sessions and Axle Energy's events (Automations
        tab): read every few minutes (and straight after a setting changes), keep the schedule
        clear of them, and add a charge before each saving session if that's on."""
        from src.saving_sessions import merge as merge_sessions
        # each source: [last read (monotonic), the settings it was read with, what it found
        # (None: not read yet, or couldn't be)]
        got = {k: [0.0, None, None] for k in ("saving", "free", "axle")}
        readers = {"saving": ha_link.read_saving_sessions, "free": ha_link.read_free_sessions,
                   "axle": ha_link.read_axle_sessions}
        while True:
            try:
                s = ha_link.settings
                on = {"saving": bool(s.get("saving_on")), "free": bool(s.get("free_on")),
                      "axle": bool(s.get("axle_on"))}
                wants = {"saving": (s.get("saving_entity"), s.get("saving_block"), s.get("saving_plug"), s.get("saving_plug_hours")),
                         "free": s.get("free_entity"), "axle": (s.get("axle_export", True), s.get("axle_import"))}
                for k in got:
                    if not on[k]:
                        got[k] = [0.0, None, None]
                if not on["saving"]:
                    automation.saving_past = []
                if not any(on.values()):
                    if automation.clear_saving_sessions():
                        automation.publish(shared_state)
                else:
                    for k, g in got.items():
                        if on[k] and (wants[k] != g[1] or time.monotonic() - g[0] >= SAVING_READ_S):
                            found = await readers[k]()
                            g[0], g[1] = time.monotonic(), wants[k]
                            if found is not None:
                                g[2] = [{**x, "kind": "free"} for x in found] if k == "free" else found
                                if k == "saving":
                                    automation.saving_past = ha_link.saving_past
                    # (one that's on but couldn't be read: its sessions aren't taken as cancelled.
                    # The calendars by kind; Axle's by its name, as its events can be either kind)
                    unread = tuple({"saving": "saving", "free": "free", "axle": "Axle Energy"}[k]
                                   for k in got if on[k] and got[k][2] is None)
                    every = [x for k in got if on[k] for x in got[k][2] or []]
                    # (overlapping ones of a kind are one session, e.g. from a calendar and from Axle)
                    both = None if len(unread) == sum(on.values()) else \
                        merge_sessions([x for x in every if x.get("kind") != "free"]) + \
                        merge_sessions([x for x in every if x.get("kind") == "free"])
                    sc = ha_link.smart_charging()
                    automation.limit_reset = sc.get("limit_reset")
                    cap = sc.get("limit_min") if automation.ready_time and not automation.override_guards else None
                    plug_hours = float(s.get("saving_plug_hours") or 2) if s.get("saving_plug") and on["saving"] else None
                    if automation.sync_saving_sessions(both, bool(s.get("saving_block")), ha_link.ready_times,
                                                       cap, sc.get("provider") or "your supplier", plug_hours, unread,
                                                       s.get("free_move") or "before"):
                        automation.publish(shared_state)
            except Exception as err:
                cycle_failed("Saving sessions cycle", err, ha_link)
            await asyncio.sleep(SAVING_TICK_S)
    async def auto_schedule_loop() -> None:
        """The automatic schedule (Automations tab): read the import and export rates
        every few minutes (and straight after a setting changes), and plan again when
        they, the number of half hours or the rest of the schedule change."""
        last_read, last_settings, imp, exp, info = 0.0, None, [], [], {}
        started = time.monotonic()
        ha_down = None  # when Home Assistant stopped answering (monotonic), and if that's been a warning yet
        ha_warned = had_supplier = False
        from src.future_rates import FutureRates
        future = FutureRates()  # (tomorrow's export rates estimated from the wholesale prices)
        web_session = None
        from src import house_load
        load_read = (None, 0.0, None, {})  # (the house load sensor read, when (monotonic), its profile and status)
        size_read = (None, 0.0, None)  # (the battery size sensor read, when, and its kWh)
        try:
            while True:
                try:
                    s = ha_link.settings
                    on = bool(s.get("auto_sched_on"))
                    if not on and automation.clear_auto_schedule():
                        automation.publish(shared_state)
                    # (the rates are read on or off: off, the page shows what it would do)
                    wanted = (s.get("auto_import_entity"), s.get("auto_export_entity"))
                    asked, automation.replan_asked = automation.replan_asked, False  # (Plan again: rates read again too)
                    if asked or wanted != last_settings or time.monotonic() - last_read >= AUTO_READ_S:
                        states = await ha_link.all_states()
                        if ha_down is not None:
                            logger.info("Automatic schedule: Home Assistant answering again")
                            ha_down, ha_warned = None, False
                        if states:
                            found = auto_schedule.find_rate_entities(states)
                            pick = lambda key, kind: (auto_schedule.entities_for(s[key], states) if s.get(key)
                                                      else found[kind])
                            ids = {"import": pick("auto_import_entity", "import"), "export": pick("auto_export_entity", "export")}
                            by_id = {st.get("entity_id"): st for st in states}
                            new_imp = auto_schedule.merge(*(auto_schedule.parse_rates(by_id.get(e)) for e in ids["import"]))
                            new_exp = auto_schedule.merge(*(auto_schedule.parse_rates(by_id.get(e)) for e in ids["export"]))
                            if ha_link.settling and wanted == last_settings and (imp and not new_imp or exp and not new_exp):
                                # (Home Assistant's only just back and the rates' integration hasn't started: the plan
                                # stays as it is, and they're read again at the next tick)
                                await asyncio.sleep(AUTO_TICK_S)
                                automation.replan_asked = automation.replan_asked or asked
                                continue
                            imp, exp = new_imp, new_exp
                            info = {**ids, "source": None if (s.get("auto_import_entity") or s.get("auto_export_entity"))
                                    else found["source"]}
                            last_read, last_settings = time.monotonic(), wanted
                    sc = ha_link.smart_charging()
                    if not sc.get("found") and time.monotonic() - started < AUTO_WAIT_SUPPLIER_S:
                        # (just started: not planned until your supplier's integration, and with it
                        # its daily limit, is found, or it's clear there isn't one)
                        await asyncio.sleep(AUTO_TICK_S)
                        continue
                    if had_supplier and not sc.get("found") and ha_link.settling:
                        # (nor without the limit it had, while Home Assistant starts again)
                        await asyncio.sleep(AUTO_TICK_S)
                        automation.replan_asked = automation.replan_asked or asked
                        continue
                    had_supplier = bool(sc.get("found"))
                    automation.limit_reset = sc.get("limit_reset")
                    # Your supplier's daily limit always applies to it (each limit day, e.g.
                    # 12:00 to 12:00), whether or not Force schedule on supplier is on
                    cap = sc.get("limit_min") if not automation.override_guards else None
                    # Tomorrow's day-ahead wholesale prices (Automations › Automatic schedule › Tomorrow's rates
                    # from): its estimate of the export rates not out yet, rather than a copy of today's
                    try:
                        if web_session is None and s.get("auto_future_url"):
                            web_session = aiohttp.ClientSession()
                        if web_session is not None:
                            await future.refresh(s.get("auto_future_url") or None, datetime.datetime.now().astimezone(), web_session)
                    except Exception as err:  # (never the rates from Home Assistant: those go on)
                        logger.debug("Tomorrow's rates: %s", err)
                    automation.wholesale = future.prices
                    # The house's average use (Where it earns the most › House load sensor): read every few
                    # hours, and straight away when the sensor changes
                    # (or, without a sensor or while it can't be used, the average typed in: the same all day)
                    ent = s.get("auto_load_entity") or ""
                    if not ent:
                        load_read = (None, 0.0, None, {})
                    elif ha_link.available and (load_read[0] != ent or time.monotonic() - load_read[1] > house_load.REFRESH_S):
                        try:
                            prof, st = await house_load.read(ha_link, ent, datetime.datetime.now().astimezone())
                        except Exception as err:
                            prof, st = None, {"entity": ent, "error": str(err) or type(err).__name__}
                        if not prof and ha_link.settling:
                            # (only just back: what it was before is kept, and it's read again in a minute)
                            logger.info("House load: %s can't be read yet: %s", ent, st.get("error"))
                            same = load_read[0] == ent
                            load_read = (ent, time.monotonic() - house_load.REFRESH_S + 60, load_read[2] if same else None,
                                         load_read[3] if same and load_read[2] else st)
                        else:
                            load_read = (ent, time.monotonic(), prof, st)
                        if load_read[2] and not prof:
                            pass
                        elif prof:
                            logger.info("House load: %s averages %.2f kW over the last %d days", ent, st["kw"], st["days"])
                        elif not ha_link.settling:
                            logger.warning("House load: %s not used: %s", ent, st.get("error"))
                    automation.house_profile, automation.load_status = house_load.choose(load_read[2], load_read[3], s.get("auto_load_kw"))
                    # The battery's size: from its sensor while that reads, else the size typed in
                    # (read every 5 minutes, and straight away when the sensor changes: HA's states are a big read)
                    typed, bent = s.get("auto_battery_kwh"), s.get("auto_battery_entity") or ""
                    if bent and (size_read[0] != bent or time.monotonic() - size_read[1] > 300):
                        size = None
                        try:
                            size = house_load.battery_kwh(next((x for x in await ha_link.all_states()
                                                                if x.get("entity_id") == bent), None))
                        except Exception as err:
                            logger.debug("Battery size from %s: %s", bent, err)
                        if size is None and size_read[0] == bent and ha_link.settling:
                            size = size_read[2]  # (the sensor isn't there yet: as it was)
                        size_read = (bent, time.monotonic(), size)
                    size = size_read[2] if bent else None
                    automation.battery_kwh = size or typed
                    automation.battery_status = {"kwh": size or typed, "from": "sensor" if size else "typed" if typed else None,
                                                 **({"error": f"{bent} has no size in kWh just now"} if bent and not size else {})}
                    automation.load_drain = bool(s.get("auto_load_drain"))
                    automation.axle_bonus_p = float(s.get("auto_axle_bonus_p", 100.0) if s.get("auto_axle_bonus_p") is not None else 100.0)
                    automation.future_status = dict(future.status)
                    # (shown on the schedule, on or off; the high export half hours for Before the high exports,
                    # and for Where it earns the most, where they're only marked)
                    rates_changed = automation.set_export_rates(
                        exp, info, int(s.get("auto_high_blocks") or 0) if s.get("auto_sched_mode") in ("before", "value") else 0)
                    # (Where it earns the most: how far back it looks for how full the battery is)
                    automation.look_back_h = float(s.get("auto_look_back_h", 6.0) if s.get("auto_look_back_h") is not None else 6.0)
                    plan = automation.sync_auto_schedule if on else automation.preview_auto_schedule
                    if plan(imp, exp, int(s.get("auto_sched_blocks") or 12), cap,
                            sc.get("provider") or "your supplier", info,
                            s.get("auto_sched_mode") if s.get("auto_sched_mode") in ("before", "value") else "cheapest",
                            # (the charge time needed: the most of each charge before or after a high export, in half hours)
                            int(round(s["auto_charge_need_h"] * 2)) if s.get("auto_charge_need_h") else None,
                            # (the discharge time needed: how long a full battery exports for, in half hours)
                            int(round(s["auto_discharge_need_h"] * 2)) if s.get("auto_discharge_need_h") else None) or rates_changed:
                        automation.publish(shared_state)
                except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                    # Home Assistant not answering (e.g. restarting: 502 Bad Gateway): one line, once
                    # until it's back, not a traceback every 15 s; a warning only if it goes on
                    if ha_down is None:
                        ha_down = time.monotonic()
                        logger.info("Automatic schedule: couldn't read the rates from Home Assistant (%s), "
                                    "e.g. while it restarts: trying again", _http_error(err))
                    elif not ha_warned and time.monotonic() - ha_down >= READ_WARN_S:
                        ha_warned = True
                        logger.warning("Automatic schedule: couldn't read the rates from Home Assistant for %d min (%s): "
                                       "still trying", READ_WARN_S // 60, _http_error(err))
                except Exception as err:
                    cycle_failed("Automatic schedule cycle", err, ha_link)
                # (Plan again pressed: straight away, not at the next tick)
                for _ in range(int(AUTO_TICK_S * 4)):
                    if automation.replan_asked:
                        break
                    await asyncio.sleep(0.25)
        finally:
            # (closed as the add-on stops, rather than left for asyncio to complain about)
            if web_session is not None:
                await web_session.close()
    async def populate_loop() -> None:
        """Populate schedule from load › Update automatically: once a day from POPULATE_HOUR (and straight
        away when it's turned on or its sensor, weeks or slots change) the plan is worked out
        again and made your schedule, if it changed. Never while a slot or charge is going: it
        waits for it to end."""
        from src.populate_schedule import apply_plan, result_text
        started, failed_at = time.monotonic(), 0.0
        while True:
            try:
                s = ha_link.settings
                if s.get("populate_auto") and s.get("populate_power_entity") and ha_link.available:
                    key = [s.get("populate_power_entity"), s.get("populate_weeks", 4), s.get("populate_slots", 12)]
                    now = automation._now()
                    last = automation.populate_last or {}
                    due = last.get("key") != key or (last.get("date") != now.date().isoformat()
                                                     and now.hour >= POPULATE_HOUR)
                    sc = ha_link.smart_charging()
                    waiting = (not sc.get("found") and time.monotonic() - started < AUTO_WAIT_SUPPLIER_S) or \
                        time.monotonic() - failed_at < POPULATE_RETRY_S
                    if due and not waiting and not automation.slot_running(now):
                        try:
                            res = await apply_plan(ha_link, automation, sc, only_if_changed=True)
                            ok, text, failed_at = True, result_text(res), 0.0
                        except Exception as err:
                            ok, text, failed_at = False, str(err) or type(err).__name__, time.monotonic()
                        logger.info("Populate schedule from load (updated automatically): %s", text)
                        automation.populate_last = {"date": now.date().isoformat() if ok else last.get("date"),
                                                    "at": now.isoformat(timespec="seconds"), "ok": ok, "text": text,
                                                    "key": key if ok else last.get("key")}
                        automation._save()
                        automation.publish(shared_state)
            except Exception as err:
                cycle_failed("Populate schedule from load cycle", err, ha_link)
            await asyncio.sleep(POPULATE_TICK_S)
    # A Charge now button pressed in HA: an automation can't answer "are you
    # sure?", so it goes ahead over the daily limit, as auto plug-in does
    ha_link.on_charge_now = lambda hours: charge_now(hours, confirm=True)

    async def supplier_marks_loop() -> None:
        """Mark how much of each session was in the supplier's dispatch slots."""
        while True:
            try:
                sc = ha_link.smart_charging()
                if sc.get("found"):
                    cp.sessions.mark_supplier(sc.get("periods") or [], sc.get("provider"))
            except Exception:
                logger.debug("Could not mark sessions against the supplier's slots", exc_info=True)
            await asyncio.sleep(60)

    # --- Diagnostics › Debug -------------------------------------------------
    offline_hold = {"until": 0.0}  # a dropped connection waits until then to reconnect
    debug_tasks: set = set()

    async def debug_drop(seconds: float) -> dict:
        ws = cp._connection
        if ws is None:
            raise ValueError("Not connected to the supplier's server")
        offline_hold["until"] = loop.time() + seconds
        logger.info("Debug: dropping the connection to the OCPP server, reconnecting in %d s (asked on the web page)",
                    max(round(seconds), BACKOFF_STEPS[0]))
        task = asyncio.create_task(ws.close())
        debug_tasks.add(task)
        task.add_done_callback(debug_tasks.discard)
        return {"seconds": seconds}

    async def debug_restart() -> dict:
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            raise ValueError("Can't reach the Supervisor: restart the add-on from Home Assistant")

        async def restart_soon() -> None:
            await asyncio.sleep(1)  # the page gets its answer first
            import aiohttp
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post("http://supervisor/addons/self/restart",
                                            headers={"Authorization": f"Bearer {token}"},
                                            timeout=aiohttp.ClientTimeout(total=60)) as resp:
                        if resp.status >= 400:
                            logger.warning("Debug: the Supervisor refused the restart (HTTP %s): %s",
                                           resp.status, (await resp.text())[:200])
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("Debug: couldn't ask the Supervisor to restart the add-on", exc_info=True)

        logger.info("Debug: restarting the add-on (asked on the web page)")
        task = asyncio.create_task(restart_soon())
        debug_tasks.add(task)
        task.add_done_callback(debug_tasks.discard)
        return {"restarting": True}

    async def supervisor_call(method: str, path: str, body: Optional[dict] = None):
        """A Supervisor API call (src/migrate.py): its reply's data; raises if it fails."""
        token = os.environ.get("SUPERVISOR_TOKEN")
        if not token:
            raise RuntimeError("the Supervisor can't be reached")
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.request(method.upper(), f"http://supervisor{path}", json=body,
                                       headers={"Authorization": f"Bearer {token}"},
                                       timeout=aiohttp.ClientTimeout(total=30)) as resp:
                reply = await resp.json(content_type=None) if resp.content_length != 0 else {}
                if resp.status >= 400 or (reply or {}).get("result") == "error":
                    raise RuntimeError((reply or {}).get("message") or f"HTTP {resp.status}")
                return (reply or {}).get("data") or {}

    mover = migrate.Mover(data_dir, health.version, supervisor_call, debug_restart, suppliers.OVERRIDE_PATH,
                          in_session=lambda: shared_state.transaction_id is not None)

    def on_settings_change(changes: dict) -> None:
        if "log_level" in changes:
            app_settings.apply_log_level()
        if "continue_session" in changes:
            cp.resume_on_restart = changes["continue_session"]
            logger.info("Continue the session after a restart: %s", "on" if changes["continue_session"] else "off")

    app_settings.on_change = on_settings_change
    debug = DebugTools(send=cp.debug_send, drop=debug_drop, restart=debug_restart, config=config,
                       log_buffer=log_buffer, sessions=cp.sessions, messages=cp.message_log,
                       settings=app_settings)

    async def schedule_notify_loop() -> None:
        """Settings › Notifications: tell Home Assistant's notify service when the
        schedule changes, whatever changed it (src/schedule_notify.py)."""
        watcher = schedule_notify.Watcher()
        while True:
            try:
                if not (ha_link.settings.get("notify_on") and ha_link.settings.get("notify_service")):
                    watcher.reset()  # (turned on again: compared from then)
                else:
                    now = automation._now()
                    current = schedule_notify.upcoming(automation.windows(), now)
                    why = schedule_notify.causes(automation.entries, automation.saving_sessions, automation.saving_block)
                    text = watcher.tick(now, time.monotonic(), current, why)
                    if text:
                        await ha_link.notify("Charging schedule changed", text)
            except Exception:
                logger.warning("Schedule notifications cycle failed", exc_info=True)
            await asyncio.sleep(15)

    async def log_notify_loop() -> None:
        """Settings › Notifications › Problems in the log: warnings and errors
        (or errors only) sent through the notify service, gathered and not
        repeated (src/log_notify.py)."""
        while True:
            try:
                setting = ha_link.settings.get("notify_log") if ha_link.settings.get("notify_service") else None
                due = log_notifier.due(time.monotonic(), setting)
                if due:
                    await ha_link.notify(due[0], due[1] + "\nDiagnostics › Debug", force=True)
            except Exception:
                logger.debug("Log notifications cycle failed", exc_info=True)
            await asyncio.sleep(5)

    charger_tasks = [
        asyncio.create_task(log_notify_loop()),
        asyncio.create_task(schedule_notify_loop()),
        asyncio.create_task(supplier_marks_loop()),
        asyncio.create_task(saving_sessions_loop()),
        asyncio.create_task(auto_schedule_loop()),
        asyncio.create_task(populate_loop()),
        asyncio.create_task(cp.meter_values_loop()),
        asyncio.create_task(cp.clock_aligned_loop()),
        asyncio.create_task(sample_loop(
            history, shared_state, refresh=cp.refresh_live_power,
            on_sample=lambda s: cp.sessions.sample(s["power_kw"]),
        )),
        asyncio.create_task(automation_loop(automation, shared_state, do_plug, do_unplug,
                                            scheduled=ha_link.scheduled,
                                            slot_now=ha_link.slot_now,
                                            set_ready_time=ready_time_guarded,
                                            supplier_plan=supplier_plan)),
        asyncio.create_task(ha_link.run()),
        asyncio.create_task(cp.message_log.save_loop()),
        asyncio.create_task(stop_watch_loop()),
    ]
    notified_server = False

    api_app = create_api_app(
        shared_state, do_plug, do_unplug, do_set_current, do_set_power,
        on_refresh=cp.refresh_live_power,
        on_set_soc=do_set_soc,
        gui=gui,
        automation=automation,
        ha_link=ha_link,
        on_set_ramp=cp.set_ramp,
        on_charge_now=charge_now,
        debug=debug,
        on_cancel_charge=cancel_charge_now,
        mover=mover,
        app_settings=app_settings,
        news=cp.news,
        stop_watch=stop_watch,
        on_ready_again=ready_again,
        activity=activity,
    )
    runner = web.AppRunner(api_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8099)
    await site.start()
    logger.info("API server started on port 8099")

    attempt = 0
    drops = Drops()
    try:
      if config.missing:
          await stop_task  # nothing to connect to: the page says what to enter
      while not stop_event.is_set():
        try:
            async with websockets.connect(
                auth.url(config),
                subprotocols=["ocpp1.6"],
                **_NO_USER_AGENT,
            ) as ws:
                auth.connected()
                logger.info("Connected to OCPP server")
                health.connected()
                cp.attach(ws)
                try:
                    await _run_connection(
                        cp, config, persistence, stop_task,
                    )
                finally:
                    if cp.is_online:  # (accepted, not just connected: a server closing each one is left longer)
                        attempt = 0
                        drops.back()
                    cp.detach()
                if stop_event.is_set():
                    notified_server = True
                    break
                # Message loop returned cleanly — server closed with 1000 (OK).
                # Treat as a lost connection and reconnect.
                raise websockets.exceptions.ConnectionClosedOK(None, None)

        except _BootCancelled:
            break
        except Exception as e:
            if not isinstance(e, (websockets.exceptions.WebSocketException, OSError, ChargePointOffline)):
                # Never the end of the add-on (and of a session): connect again, as for a lost connection
                logger.warning("The connection to your supplier's server failed unexpectedly", exc_info=True)
            shared_state.connected_to_server = False
            if refused_status(e):
                auth.refused()  # (the password your supplier set: back to yours next time)
            health.disconnected(str(e) or type(e).__name__)
            backoff = BACKOFF_STEPS[min(attempt, len(BACKOFF_STEPS) - 1)]
            backoff = max(backoff, round(offline_hold["until"] - loop.time()))  # Debug: drop for N s
            # (its server closes a connection now and then, and it's back in seconds: only a warning when it isn't,
            # when it keeps happening, or when it refuses it)
            drops.lost(loop.time())
            logger.log(logging.WARNING if refused_status(e) or drops.serious(loop.time()) else logging.INFO,
                       "Connection lost (%s), reconnecting in %ds...", str(e) or type(e).__name__, backoff)
            attempt += 1
            # Sleep for the backoff, but wake immediately on shutdown
            try:
                await asyncio.wait_for(asyncio.shield(stop_task), backoff)
            except asyncio.TimeoutError:
                pass
      if stop_event.is_set() and not notified_server:
          # Stopped while offline: hold the StopTransaction for next time
          await _graceful_shutdown(cp)
    finally:
        stop_task.cancel()
        try:
            # Power / Energy / Current show as unavailable while stopped
            await asyncio.wait_for(ha_link.shutdown(), 5)
        except Exception:
            logger.debug("Couldn't mark the sensors unavailable", exc_info=True)
        await _cancel_all(charger_tasks)
        cp.message_log.save()  # keep the messages (Diagnostics › Debug) across the restart
        await runner.cleanup()
        await asyncio.to_thread(jsonfile.stop_background)  # everything queued, on disk
        logger.info("OCPP Charge Proxy stopped")


class Drops:
    """Whether losing the connection to your supplier's server is worth a warning: it's been away a minute, or
    it's the fifth time within an hour."""

    AWAY_S, OFTEN, WITHIN_S = 60, 5, 3600

    def __init__(self) -> None:
        self.since: Optional[float] = None  # when it was lost, while it's away
        self.times: list = []  # each time it was lost

    def lost(self, now: float) -> None:
        if self.since is None:
            self.since = now
            self.times = [t for t in self.times if now - t < self.WITHIN_S] + [now]

    def back(self) -> None:
        self.since = None

    def serious(self, now: float) -> bool:
        return self.since is not None and now - self.since >= self.AWAY_S or len(self.times) >= self.OFTEN


class _BootCancelled(Exception):
    """Shutdown requested while waiting for BootNotification."""


async def _run_connection(cp, config, persistence, stop_task) -> None:
    """Boot and run one websocket connection until it ends or shutdown."""
    # Start message loop first so incoming messages are handled
    start_task = asyncio.create_task(cp.start())

    # Use configured serial, or generate/load a persistent one
    serial = config.charger_serial or persistence.load_serial_number()

    boot_task = asyncio.create_task(cp.send_boot_notification(
        model=config.charger_model,
        vendor=config.charger_vendor,
        serial_number=serial,
        firmware_version=config.firmware_version,
    ))
    # (the message loop too: a connection closed while waiting to try a refused boot again)
    await asyncio.wait(
        {boot_task, stop_task, start_task}, return_when=asyncio.FIRST_COMPLETED,
    )
    if not boot_task.done() and not stop_task.done():
        await _cancel_all([boot_task])
        start_task.result()  # raises why it ended
        raise websockets.exceptions.ConnectionClosedOK(None, None)
    if not boot_task.done():
        # Shutdown requested while still booting
        await _cancel_all([boot_task, start_task])
        raise _BootCancelled()
    try:
        interval = boot_task.result()
    except BaseException:
        await _cancel_all([start_task])
        raise

    tasks = [
        start_task,
        asyncio.create_task(cp.heartbeat_loop(interval)),
    ]

    # Wait until ANY task ends (normally the message loop when the
    # socket closes), then cancel the rest. asyncio.gather() does
    # not cancel siblings on failure, which left the old
    # connection's heartbeat/meter loops running forever after a
    # reconnect ("Heartbeat cycle failed ... ConnectionClosedOK").
    try:
        done, _ = await asyncio.wait(
            [*tasks, stop_task], return_when=asyncio.FIRST_COMPLETED,
        )
        if stop_task in done:
            # Message loop is still running here, so the server's
            # replies to our goodbye messages can be received.
            await _graceful_shutdown(cp)
    finally:
        await _cancel_all(tasks)

    if stop_task in done:
        return

    for t in done:
        exc = t.exception()
        if exc is not None:
            raise exc


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
