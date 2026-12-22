"""2.144.0: the supplier's server answering with an error (CALLERROR), refusing the BootNotification, or
asking for a reset or a change of availability. Driven through a real connection's message loop, as the
OCPP library gives None for a CALLERROR rather than raising."""
import asyncio
import json

import pytest
from ocpp.v16.enums import ChargePointStatus as CPS

from src import client as client_mod
from src.client import ChargePoint
from src.persistence import Persistence
from src.shared_state import SharedState


class Server:
    """A connection whose server answers as `answers` says: {action: [reply, ...]} (the last one repeats);
    a reply is a dict (accepted), or the code of a CALLERROR."""

    def __init__(self, **answers):
        self.to_client = asyncio.Queue()
        self.got, self.replies, self.closed = [], [], False
        self.answers = {"BootNotification": [{"currentTime": "2026-12-22T00:00:00Z", "interval": 30, "status": "Accepted"}],
                        "StartTransaction": [{"transactionId": 77, "idTagInfo": {"status": "Accepted"}}],
                        "StopTransaction": [{}], "Authorize": [{"idTagInfo": {"status": "Accepted"}}],
                        "Heartbeat": [{"currentTime": "2026-12-22T00:00:00Z"}], **answers}

    async def send(self, raw):
        msg = json.loads(raw)
        if msg[0] != 2:
            self.replies.append(msg)
            return
        self.got.append(msg[2])
        queue = self.answers.get(msg[2], [{}])
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        await self.to_client.put(json.dumps([4, msg[1], reply, "", {}] if isinstance(reply, str) else [3, msg[1], reply]))

    async def recv(self):
        item = await self.to_client.get()
        if isinstance(item, Exception):
            raise item
        return item

    async def ask(self, action, payload):
        await self.to_client.put(json.dumps([2, f"srv-{action}", action, payload]))

    async def close(self):
        self.closed = True


def _run(tmp_path, server_answers, scenario, plugged=True, monkey=None):
    async def go():
        server = Server(**server_answers)
        shared = SharedState()
        cp = ChargePoint("CP1", None, Persistence(data_dir=str(tmp_path)), shared_state=shared)
        cp._config_store["TransactionMessageRetryInterval"] = ("0", False)
        if plugged:
            cp.set_plugged_in(True, "test")
            cp.state = CPS.preparing
        cp.attach(server)
        loop_task = asyncio.create_task(cp.start())
        try:
            return await asyncio.wait_for(scenario(cp, server, shared), 8)
        finally:
            loop_task.cancel()
    return asyncio.new_event_loop().run_until_complete(go())


async def _until(check, tries=300):
    for _ in range(tries):
        if check():
            return True
        await asyncio.sleep(0.01)
    return False


async def _boot(cp):
    await cp.send_boot_notification("M", "V")


async def _start(cp):
    cp._pending_id_tag = "TAG"
    await cp._do_start_transaction()


def test_a_stop_answered_with_an_error_is_sent_again(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        assert cp._transaction_id == 77
        await cp._do_stop_transaction()
        assert await _until(lambda: server.got.count("StopTransaction") == 2 and not cp._offline_queue)
    _run(tmp_path, {"StopTransaction": ["InternalError", {}]}, scenario)


def test_a_stop_the_server_cant_ever_take_isnt_repeated(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        await cp._do_stop_transaction()
        await asyncio.sleep(0.1)
        assert server.got.count("StopTransaction") == 1 and not cp._offline_queue
    _run(tmp_path, {"StopTransaction": ["FormationViolation"]}, scenario)


def test_a_reading_answered_with_an_error_holds_nothing_up(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        await cp.send_meter_values()
        assert server.got.count("MeterValues") >= 1 and not cp._offline_queue
        await cp._do_stop_transaction()
        assert server.got.count("StopTransaction") == 1
    _run(tmp_path, {"MeterValues": ["InternalError"]}, scenario)


def test_a_start_the_server_refuses_isnt_a_session(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        assert cp._transaction_id is None and cp.state == CPS.preparing and cp.sessions.current is None
        assert shared.transaction_id is None and not cp._charger_sim.is_charging
    _run(tmp_path, {"StartTransaction": ["NotSupported"]}, scenario)


def test_a_start_with_an_error_carries_on_and_gets_its_number_later(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        assert cp.state == CPS.charging
        assert await _until(lambda: cp._transaction_id == 77)
    _run(tmp_path, {"StartTransaction": ["InternalError", {"transactionId": 77, "idTagInfo": {"status": "Accepted"}}]}, scenario)


def test_a_start_given_up_on_ends_the_session_here(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        assert await _until(lambda: cp._transaction_id is None)
        assert server.got.count("StartTransaction") == 3 and cp.state == CPS.preparing and cp.sessions.current is None
        assert "StopTransaction" not in server.got  # (the server never knew of it)
    _run(tmp_path, {"StartTransaction": ["InternalError"]}, scenario)


@pytest.mark.parametrize("first", ["InternalError", {"currentTime": "x", "interval": 1, "status": "Rejected"}])
def test_a_boot_refused_or_answered_with_an_error_is_tried_again(tmp_path, monkeypatch, first):
    monkeypatch.setattr(client_mod, "BOOT_RETRY_S", 0.02, raising=False)
    monkeypatch.setattr(client_mod, "BOOT_RETRY_MIN_S", 0.02, raising=False)

    async def scenario(cp, server, shared):
        task = asyncio.create_task(_boot(cp))
        assert await _until(lambda: shared.registration is not None)
        assert not cp.is_online
        await task
        assert cp.is_online and server.got.count("BootNotification") == 2 and shared.registration is None
    _run(tmp_path, {"BootNotification": [first, {"currentTime": "x", "interval": 30, "status": "Accepted"}]}, scenario)


@pytest.mark.parametrize("kind", ["Soft", "Hard"])
def test_a_reset_is_answered_straight_away(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(client_mod, "HARD_RESET_S", 0.05, raising=False)

    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        await server.ask("Reset", {"type": kind})
        assert await _until(lambda: server.replies, 100)  # (it waited for replies it couldn't read: 30 s each)
        assert server.replies[0][2] == {"status": "Accepted"}
        assert await _until(lambda: "StopTransaction" in server.got and cp._transaction_id is None)
        if kind == "Hard":  # its connection closed, to connect again; still plugged in, as after a real reboot
            assert await _until(lambda: server.closed)
            assert cp.state == CPS.preparing and shared.plugged_in
    _run(tmp_path, {}, scenario)


def test_a_change_of_availability_is_answered_straight_away(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        for kind, state in (("Inoperative", CPS.unavailable), ("Operative", CPS.available)):
            server.replies.clear()
            await server.ask("ChangeAvailability", {"connectorId": 1, "type": kind})
            assert await _until(lambda: server.replies, 100)
            assert server.replies[0][2] == {"status": "Accepted"} and cp.state == state
    _run(tmp_path, {}, scenario, plugged=False)
