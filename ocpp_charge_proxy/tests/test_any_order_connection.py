"""2.148.0: your supplier's messages and your plugging in, unplugging and restarts landing on top of
each other: nothing left charging, stuck, or answered late."""
import asyncio

from ocpp.v16.enums import ChargePointStatus as CPS, Reason

from tests.test_server_errors import _boot, _run, _start, _until

OK = {"idTagInfo": {"status": "Accepted"}}


def _pause(limit):
    return {"connectorId": 1, "csChargingProfiles": {
        "chargingProfileId": 1, "stackLevel": 0, "chargingProfilePurpose": "TxProfile", "chargingProfileKind": "Relative",
        "chargingSchedule": {"chargingRateUnit": "A", "chargingSchedulePeriod": [{"startPeriod": 0, "limit": limit}]}}}


def test_a_profile_that_pauses_a_session_is_answered_straight_away(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)
        for limit, state in ((0, CPS.suspended_evse), (16, CPS.charging)):
            server.replies.clear()
            await server.ask("SetChargingProfile", _pause(limit))
            assert await _until(lambda: server.replies, 100)  # (it waited for its own status's reply: 30 s)
            assert server.replies[0][2] == {"status": "Accepted"} and cp.state == state
        await cp.on_set_charging_profile(1, {"charging_profile_id": 1, "stack_level": 0, "charging_profile_purpose": "TxProfile",
                                             "charging_profile_kind": "Relative", "charging_schedule": {
                                                 "charging_rate_unit": "A", "charging_schedule_period": [{"start_period": 0, "limit": 0}]}})
        server.replies.clear()
        await server.ask("ClearChargingProfile", {})
        assert await _until(lambda: server.replies, 100) and cp.state == CPS.charging
    _run(tmp_path, {}, scenario)


def test_available_again_with_the_car_plugged_in_is_preparing(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await server.ask("ChangeAvailability", {"connectorId": 1, "type": "Inoperative"})
        assert await _until(lambda: cp.state == CPS.unavailable)
        await server.ask("ChangeAvailability", {"connectorId": 1, "type": "Operative"})
        assert await _until(lambda: cp.state == CPS.preparing)
        await server.ask("RemoteStartTransaction", {"connectorId": 1, "idTag": "A"})  # (it was refused)
        assert await _until(lambda: cp.state == CPS.charging)
    _run(tmp_path, {}, scenario)


def test_unplugged_as_your_supplier_starts_it(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        real = cp._cache_tag

        def unplugged_meanwhile(*args):  # (as the ID tag's answer comes)
            cp.set_plugged_in(False, "schedule")
            cp.state = shared.state = CPS.available
            return real(*args)
        cp._cache_tag = unplugged_meanwhile
        await server.ask("RemoteStartTransaction", {"connectorId": 1, "idTag": "A"})
        assert await _until(lambda: "Authorize" in server.got and not cp._starting)
        assert "StartTransaction" not in server.got and cp.state == CPS.available and not cp._charger_sim.is_charging
    _run(tmp_path, {}, scenario)


def test_unplugged_while_the_start_is_sent_stops_it(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        real = cp._send_tx

        async def send(request, **kwargs):
            out = await real(request, **kwargs)
            if "Start" in type(request).__name__:
                cp.set_plugged_in(False, "schedule")
            return out
        cp._send_tx = send
        await server.ask("RemoteStartTransaction", {"connectorId": 1, "idTag": "A"})
        assert await _until(lambda: "StopTransaction" in server.got and cp._transaction_id is None)
        assert cp.state == CPS.available and cp.sessions.current is None and not cp._charger_sim.is_charging
    _run(tmp_path, {}, scenario)


def test_two_starts_at_once_are_one_session(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        for _ in range(3):
            await server.ask("RemoteStartTransaction", {"connectorId": 1, "idTag": "A"})
        assert await _until(lambda: cp.state == CPS.charging)
        await asyncio.sleep(0.05)
        assert server.got.count("StartTransaction") == 1
    _run(tmp_path, {}, scenario)


def test_your_unplug_and_your_suppliers_stop_together(tmp_path):
    async def scenario(cp, server, shared):
        await _boot(cp)
        await _start(cp)

        async def unplug():
            cp.set_plugged_in(False, "web page")
            await cp._do_stop_transaction(final_state=CPS.available, reason=Reason.ev_disconnected)
        await asyncio.gather(unplug(), cp._do_stop_transaction(announce=True))
        assert server.got.count("StopTransaction") == 1 and cp.state == CPS.available and shared.state == CPS.available
        assert cp._transaction_id is None and cp.sessions.current is None
    _run(tmp_path, {}, scenario)
