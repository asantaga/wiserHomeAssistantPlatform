"""Private, in-process Wiser REST simulator for developer testing."""

import asyncio
from datetime import datetime, timezone
from hmac import compare_digest
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory

from aiohttp import web

from .demo_data import DAYS, DEMO_HOSTNAME, DEMO_MAC, demo_fixtures, demo_smart_plan, demo_tariff

DEMO_LISTEN_HOST = "127.0.0.1"
BASE_PATH = "/data/v2/"


class DemoHub:
    """Serve synthetic state over an authenticated, ephemeral loopback port."""

    def __init__(self, profile):
        self.domain, self.schedules, self.boiler = demo_fixtures(profile)
        self.secret = token_hex(24)
        self.port = None
        self._runner = None
        self._directory = None
        self.network = {"Station": {"NetworkInterface": {
            "HostName": DEMO_HOSTNAME,
            "MacAddress": DEMO_MAC,
            "IPAddress": DEMO_LISTEN_HOST,
            "SSID": "Wiser Demo",
        }}}

    async def async_start(self):
        """Start the simulator without binding a public address or a fixed port."""
        app = web.Application(client_max_size=128 * 1024)
        app.router.add_route("*", "/{path:.*}", self._handle)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self._runner = runner
        try:
            self._directory = await asyncio.to_thread(TemporaryDirectory, prefix="wiser-demo-")
            await web.TCPSite(runner, DEMO_LISTEN_HOST, 0).start()
        except BaseException:
            await self.async_close()
            raise
        self.port = runner.addresses[0][1]

    @property
    def extra_config_file(self):
        """Keep API preferences away from the real hubs' shared settings file."""
        return str(Path(self._directory.name) / "settings")

    async def async_close(self):
        """Close the listener and discard runtime state."""
        runner, self._runner = self._runner, None
        directory, self._directory = self._directory, None
        self.port = None
        try:
            if runner is not None:
                await runner.cleanup()
        finally:
            if directory is not None:
                await asyncio.to_thread(directory.cleanup)

    async def _handle(self, request):
        if not compare_digest(request.headers.get("SECRET", "").encode(), self.secret.encode()):
            raise web.HTTPUnauthorized()
        path = request.path.rstrip("/")
        if request.method == "GET":
            return web.json_response(self._read(path))
        if request.method not in {"PATCH", "POST", "DELETE"}:
            raise web.HTTPMethodNotAllowed(request.method, ("GET", "PATCH", "POST", "DELETE"))
        resource, _, subresource = path.removeprefix(BASE_PATH).partition("/")
        try:
            payload = await request.json() if request.can_read_body else {}
            if path.startswith(BASE_PATH + "schedules/"):
                if not isinstance(payload, dict):
                    raise ValueError("Expected an object")
                result = self._schedule_command(path[len(BASE_PATH + "schedules/"):], request.method, payload)
            elif path.startswith(BASE_PATH + "domain/"):
                result = self._domain_command(path[len(BASE_PATH + "domain/"):], request.method, payload)
            elif resource.lower() == "opentherm" and request.method == "PATCH":
                if not isinstance(payload, dict):
                    raise ValueError("Expected an object")
                target = self.boiler.get(subresource) if subresource else self.boiler
                if not isinstance(target, dict):
                    raise web.HTTPNotFound()
                target.update(payload)
                result = target
            else:
                raise web.HTTPNotFound()
        except (ValueError, TypeError) as error:
            raise web.HTTPBadRequest(text=str(error)) from error
        return web.json_response(result)

    def _read(self, path):
        now = datetime.now(timezone.utc)
        if path == BASE_PATH + "domain":
            self.domain["System"]["UnixTime"] = int(now.timestamp())
            self.domain["Tariffs"] = demo_tariff(now)
            return self.domain
        if path == BASE_PATH + "network":
            return self.network
        if path == BASE_PATH + "schedules":
            self.schedules["Smart"]["Overview"] = [demo_smart_plan(901, now), demo_smart_plan(902, now)]
            for kind in ("Heating", "OnOff", "Level"):
                for schedule in self.schedules[kind]:
                    self._set_next(schedule, kind, now)
            return self.schedules
        if path == BASE_PATH + "status":
            return {}
        if path.lower() == BASE_PATH + "opentherm":
            return self.boiler
        if path == BASE_PATH + "Tariffs/EnergyTariffs":
            return demo_tariff(now)
        if path.startswith("/Automation/"):
            return self._domain_target(path.removeprefix("/"))[1]
        if path.startswith(BASE_PATH + "domain/"):
            return self._domain_target(path[len(BASE_PATH + "domain/"):])[1]
        raise web.HTTPNotFound()

    @staticmethod
    def _set_next(schedule, kind, now):
        current_time = now.hour * 100 + now.minute
        for offset in range(8):
            day = DAYS[(now.weekday() + offset) % 7]
            periods = schedule.get(day)
            if kind == "OnOff":
                entries = [(abs(slot), {"State": "Off" if slot < 0 else "On"}) for slot in periods or []]
            else:
                field = "DegreesC" if kind == "Heating" else "Level"
                periods = periods or {}
                entries = [(time, {field: value}) for time, value in
                           zip(periods.get("Time", []), periods.get(field, []), strict=False)]
            for time, values in entries:
                if 0 <= time < 2400 and (offset or time > current_time):
                    schedule["Next"] = {"Day": day, "Time": time, **values}
                    return
        schedule.pop("Next", None)

    def _domain_target(self, path):
        kind, _, identifier = path.partition("/")
        records = self.domain.get(kind)
        if kind == "System" and not identifier:
            return kind, records
        if kind == "System" and isinstance(records.get(identifier), dict):
            return identifier, records[identifier]
        if not isinstance(records, list) or not identifier.isdecimal():
            raise web.HTTPNotFound()
        record = next((item for item in records if item["id"] == int(identifier)), None)
        if record is None:
            raise web.HTTPNotFound()
        return kind, record

    def _domain_command(self, path, method, payload):
        segments = path.split("/")
        kind, record = self._domain_target("/".join(segments[:2]))
        if len(segments) == 3:
            field = segments[2]
            if kind == "Automation" and method == "PATCH" and isinstance(payload, bool):
                if field in {"Enabled", "EnableNotification"}:
                    record[field] = payload
                    return record
            if kind == "Equipment" and method == "DELETE":
                if field in {"UnderPowerNotification", "OverPowerNotification"}:
                    record.pop(field, None)
                    return record
            raise web.HTTPNotFound()
        if method == "DELETE" and kind == "Automation":
            self.domain[kind].remove(record)
            return record
        if method != "PATCH":
            raise web.HTTPMethodNotAllowed(method, ("PATCH",))
        if not isinstance(payload, dict):
            raise ValueError("Expected an object")
        record.update({key: value for key, value in payload.items() if key not in {"id", "DeviceId"}})
        override = payload.get("RequestOverride")
        if kind in {"Room", "HotWater", "Light"} and isinstance(override, dict):
            self._apply_override(kind, record, override)
        if kind == "SmartPlug" and "RequestOutput" in payload:
            state = payload["RequestOutput"]
            record.update(OutputState=state, ManualState=state,
                          InstantaneousDemand=350 if state == "On" else 0)
        if kind == "Equipment" and "ControlState" in payload:
            allowed = payload["ControlState"] == "selfManagement"
            record.update(LoadStateStatus="Normal" if allowed else "Shedding",
                          TotalActivePower=7200 if allowed else 0,
                          RMSCurrent=31.3 if allowed else 0)
        if kind == "System" and payload.get("TriggerMoment") == 1:
            self.domain["Light"][0].update(OutputState="On", CurrentLevel=40, CurrentPercentage=40)
        action = payload.get("RequestAction")
        if kind == "Shutter" and isinstance(action, dict):
            position = action.get("Percentage")
            if action.get("Action") == "LiftTo" and isinstance(position, (int, float)):
                record.update(CurrentLift=position, TargetLift=position)
            if action.get("Action") == "TiltTo" and isinstance(position, (int, float)):
                record.update(CurrentTilt=position, TargetTilt=position)
        return record

    @staticmethod
    def _apply_override(kind, record, override):
        mode = override.get("Type", "Manual")
        state = override.get("State")
        if kind == "Room":
            target = override.get("SetPoint")
            if target is None and mode == "Boost":
                target = record.get("DisplayedSetPoint", 190) + override.get("IncreaseSetPointBy", 0)
            if target is not None:
                record.update(DisplayedSetPoint=target, CurrentSetPoint=target)
            record["OverrideType"] = mode
        elif kind == "HotWater":
            record["OverrideType"] = mode
            if state is not None:
                record["WaterHeatingState"] = state
            record["HotWaterDescription"] = "FromBoost" if mode == "Boost" else "FromSchedule"
        elif state is not None:
            level = override.get("Percentage", record.get("CurrentPercentage", 65)) if state == "On" else 0
            record.update(OutputState=state, CurrentLevel=level, CurrentPercentage=level,
                          ManualLevel=level, TargetLevel=level)

    def _schedule_command(self, path, method, payload):
        if path == "Assign" and method in {"POST", "PATCH"}:
            kind = next((key for key in ("Heating", "OnOff", "Level") if key in payload), None)
            if kind is None or not isinstance(payload[kind], dict):
                raise web.HTTPBadRequest()
            fields = payload[kind]
            if kind == "Level" and fields.get("Type") in (1, 2):
                fields["Type"] = "Lighting" if fields["Type"] == 1 else "Shutters"
            entries = self.schedules[kind]
            if method == "POST":
                schedule_id = max((item["id"] for item in entries), default=0) + 1
                schedule = {**fields, "id": schedule_id}
                entries.append(schedule)
            else:
                schedule_id = fields.get("id")
                schedule = next((item for item in entries if item["id"] == schedule_id), None)
                if schedule is None:
                    raise web.HTTPNotFound()
                schedule.update(fields)
            if "Assignments" in payload:
                self._assign_schedule(kind, schedule, payload["Assignments"])
            return schedule

        kind, _, identifier = path.partition("/")
        if kind not in {"Heating", "OnOff", "Level"} or not identifier.isdecimal():
            raise web.HTTPNotFound()
        entries = self.schedules[kind]
        schedule = next((item for item in entries if item["id"] == int(identifier)), None)
        if schedule is None:
            raise web.HTTPNotFound()
        if method == "DELETE":
            self._assign_schedule(kind, schedule, [])
            entries.remove(schedule)
        elif method == "PATCH":
            schedule.update({key: value for key, value in payload.items() if key != "id"})
        else:
            raise web.HTTPMethodNotAllowed(method, ("PATCH", "DELETE"))
        return schedule

    def _assign_schedule(self, kind, schedule, assignments):
        if not isinstance(assignments, list):
            raise ValueError("Expected a list of schedule assignments")
        types = {
            "Heating": ("Room",),
            "OnOff": ("HotWater", "SmartPlug", "PTC"),
            "Level": ("Light",) if schedule.get("Type") == "Lighting" else ("Shutter",),
        }
        for device_type in types[kind]:
            for record in self.domain.get(device_type, []):
                if record["id"] in assignments or (
                    kind == "OnOff" and record.get("DeviceId") in assignments
                ):
                    record["ScheduleId"] = schedule["id"]
                elif record.get("ScheduleId") == schedule["id"]:
                    record["ScheduleId"] = 0
