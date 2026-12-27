"""Synthetic Wiser hub data shared by the developer demo profiles."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEMO_NAME = "Wiser HeatHub (DEMO)"
DEMO_HOSTNAME = "WiserDemo"
DEMO_MAC = "02:00:00:57:44:01"
DEMO_PRODUCT_TYPES = {
    "SmartValve": "iTRV",
    "Light": "DimmableLight",
    "TempHumidity": "TemperatureHumiditySensor",
    "BinarySensor": "WindowDoorSensor",
    "PTE": "PowerTagE",
    "PTC": "LoadControl",
}
DEMO_BATTERY_VOLTAGES = {"RoomStat": 25, "iTRV": 29, "ButtonPanel": 29}
DEMO_BATTERY_LEVEL_ONLY = {"WindowDoorSensor", "TemperatureHumiditySensor", "SmokeAlarmDevice"}
DEMO_PROFILES = {
    "relay": "Relay heating and stored hot water",
    "opentherm": "OpenTherm heating and hot water",
    "opentherm_fault": "OpenTherm boiler fault",
}
DEMO_DEFAULT_PROFILE = "relay"
DEMO_PROFILE_OPTION = "demo_profile"
DEMO_ENTRY_FLAG = "demo_hub"
DEMO_ENABLE_FILE = ".wiser-enable-demo"
DEMO_SERVER = "demo_server"
DEMO_CREATED_AREAS = "demo_created_areas"
DEMO_ZONE = ZoneInfo("Europe/London")

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SMART_WINDOWS = {901: ((360, 480), (720, 900), (1320, 1380)), 902: ((30, 330),)}


def _device(device_id, kind, label, room_id):
    rssi = -52 - device_id
    device = {
        "id": device_id,
        "ProductType": kind,
        "ModelIdentifier": "CCTFR6311G2" if kind == "Controller" else kind,
        "ActiveFirmwareVersion": "4.40.0" if kind == "Controller" else "1.0.0",
        "NodeId": 1000 + device_id if device_id else 0,
        "ParentNodeId": 1003 if device_id in {2, 6, 7} else 0,
        "SerialNumber": f"WISER-DEMO-{device_id:03d}",
        "Name": label,
        "RoomId": room_id,
        "DisplayedSignalStrength": "Good" if rssi >= -60 else "Medium",
        "ReceptionOfController": {"Rssi": rssi, "Lqi": 210 - device_id},
        "ReceptionOfDevice": {"Rssi": rssi - 2, "Lqi": 200 - device_id},
    }
    if kind in DEMO_BATTERY_VOLTAGES:
        device.update(BatteryVoltage=DEMO_BATTERY_VOLTAGES[kind], BatteryLevel="TwoThirds")
    elif kind in DEMO_BATTERY_LEVEL_ONLY:
        device["BatteryLevel"] = "TwoThirds"
    return device


def _schedule(schedule_id, name, key, values, **extra):
    return {
        "id": schedule_id,
        "Name": f"Demo {name}",
        **extra,
        **{day: _schedule_day(key, values) for day in DAYS},
    }


def _schedule_day(key, values):
    times = (0, 630, 2230)
    if key == "State":
        return [time if value == "On" else (-time if time else -2400)
                for time, value in zip(times, values, strict=True)]
    return {"Time": list(times), key: list(values)}


def demo_fixtures(profile):
    """Return fresh state for a relay or OpenTherm demo."""
    opentherm = profile != "relay"
    fault = profile == "opentherm_fault"
    devices = [_device(0, "Controller", "hub", 0)]
    domain = {
        "Device": devices,
        "System": {
            "HardwareGeneration": 2,
            # This firmware reports Gen 2 features over the loopback HTTP server.
            "ActiveSystemVersion": "4.40.0",
            "TimeZoneIdentifier": DEMO_ZONE.key,
            "TimeZoneOffset": 0,
            "UnixTime": 0,
            "AwayModeSetPointLimit": 160,
            "DegradedModeSetpointThreshold": 180,
            "OverrideType": "None",
            "ComfortModeEnabled": True,
            "EcoModeEnabled": False,
            "ValveProtectionEnabled": False,
            "AutomaticDaylightSaving": True,
            "OpenThermConnectionStatus": "Connected" if opentherm else "Disconnected",
            "BoilerSettings": {
                "ControlType": "HeatSourceType_OpenTherm" if opentherm else "HeatSourceType_RelayControlled",
            },
            "PCMVersion": "1.0.0",
            "PCMStatus": "Active",
            "PCMOnline": True,
        },
        "Room": [
            {"id": 1, "Name": "Demo Lounge", "ScheduleId": 1, "Mode": "Auto",
             "CalculatedTemperature": 195, "DisplayedSetPoint": 205,
             "CurrentSetPoint": 205, "PercentageDemand": 35, "ControlOutputState": "On",
             "RoomStatId": 1, "SmartValveIds": [2]},
            {"id": 2, "Name": "Demo Kitchen", "ScheduleId": 2, "Mode": "Auto",
             "CalculatedTemperature": 201, "DisplayedSetPoint": 190,
             "CurrentSetPoint": 190, "PercentageDemand": 0, "ControlOutputState": "Off",
             "SmartValveIds": [], "HeatingActuatorIds": [8]},
            {"id": 3, "Name": "Demo Workshop", "ScheduleId": 2, "Mode": "Auto",
             "CalculatedTemperature": 178, "DisplayedSetPoint": 190,
             "CurrentSetPoint": 190, "PercentageDemand": 25, "ControlOutputState": "On",
             "SmartValveIds": [15]},
        ],
        "HeatingChannel": [
            {"id": 1, "Name": "Demo Heating", "RoomIds": [1, 2, 3],
             "PercentageDemand": 35, "HeatingRelayState": "On"},
        ],
        "DeviceCapabilityMatrix": {"Heating": True, "SmartPlug": True, "EVSE": True},
        "FeatureCapability": {},
        "Weather": {"CurrentTemperature": 85},
        "Equipment": [],
        "Moment": [{"id": 1, "Name": "Demo Evening", "Actions": []}],
        "Automation": [{"id": 1, "Name": "Demo equipment notification",
                        "Enabled": True, "Triggers": [], "Actions": []}],
    }

    def add(kind, device_id, label, room_id=0, application_id=None, **fields):
        product_type = DEMO_PRODUCT_TYPES.get(kind, kind)
        device = _device(device_id, product_type, label, room_id)
        if kind == "Light":
            # The API joins device and channel names. A single-channel fixture
            # only needs the channel name.
            device.pop("Name")
        devices.append(device)
        domain.setdefault(kind, []).append({
            "id": device_id if application_id is None else application_id,
            "DeviceId": device_id,
            "RoomId": room_id,
            "Name": label,
            **fields,
        })

    add("RoomStat", 1, "thermostat", 1, MeasuredTemperature=195, MeasuredHumidity=48, SetPoint=205)
    add("SmartValve", 2, "radiator valve", 1, MeasuredTemperature=197, PercentageDemand=35,
        SetPoint=205, MountingOrientation="Horizontal")
    add("SmartPlug", 3, "Smart Plug", 2, application_id=30, EquipmentId=103, ScheduleId=3,
        Mode="Auto", OutputState="Off", ManualState="Off", ScheduledState="Off",
        ControlSource="Schedule", AwayModeAction="Off", InstantaneousDemand=0,
        CurrentSummationDelivered=120, IsLedIndicatorSupported=True, LedIndicator="On")
    add("Light", 4, "Ceiling Light", 1, IsDimmable=True, IsOn=True, OutputState="On",
        ControlSource="Schedule", CurrentLevel=65, CurrentPercentage=65, ManualLevel=65, ScheduledLevel=65,
        TargetLevel=65, ScheduleId=4)
    add("Shutter", 5, "Window Blind", 1, IsLiftPositionSupported=True, IsTiltSupported=True,
        CurrentLift=50, TargetLift=50, CurrentTilt=0, LiftMovement="Stopped",
        TiltMovement="Stopped", ScheduleId=5)
    add("TempHumidity", 6, "temperature and humidity sensor", 2,
        MeasuredTemperature=201, MeasuredHumidity=53)
    add("BinarySensor", 7, "Front Window", 1, Type="Window", Active=False,
        InteractsWithRoomClimate=True, EnableNotification=True)
    add("HeatingActuator", 8, "heating actuator", 2, Mode="Auto", OutputType="Relay",
        OutputState="Off", EquipmentId=108)
    add("PTE", 9, "Three-phase PowerTag", EquipmentId=109, RawTotalActivePower=460)
    add("PTC", 10, "PowerTag relay", EquipmentId=110, ManualState="Off", OutputState="Off",
        ScheduleId=3)
    add("SmokeAlarmDevice", 11, "Smoke Alarm", 2, SmokeAlarmState="Inactive")
    add("ButtonPanel", 12, "Button Panel", 1)
    add("UnderFloorHeating", 13, "Underfloor Controller")
    add("BoilerInterface", 14, "Boiler")
    add("SmartValve", 15, "workshop radiator valve", 3, MeasuredTemperature=178,
        PercentageDemand=25, SetPoint=190, MountingOrientation="Horizontal")
    if not opentherm:
        domain["HotWater"] = [{
            "id": 2, "ScheduleId": 6, "Mode": "Auto", "WaterHeatingState": "Off",
            "HotWaterDescription": "FromSchedule", "OverrideType": "None",
        }]

    def equipment(eq_id, application_id, kind, label, **fields):
        domain["Equipment"].append({
            "id": eq_id, "EquipmentName": label,
            "DeviceApplicationInstanceId": application_id,
            "DeviceApplicationInstanceType": kind,
            "Controllable": True,
            **fields,
        })

    equipment(103, 30, "SmartPlug", "Smart Plug", OverviewScheduleId=901,
              CurrentControlMode="Schedule", CanBeScheduled=True, SmartSupported=True,
              ActivePower=0, CurrentSummationDelivered=120,
              OverPowerNotification={"PeriodMins": 5, "Limit": 500, "Enabled": True})
    equipment(102, 30, "EVSE", "EV Charger", CloudManaged=True, OverviewScheduleId=902,
              SmartSupported=True, CanBeScheduled=True, CurrentControlMode="Smart",
              FunctionalControlMode="Dimmable", ControlState="selfManagement",
              LoadStateStatus="Normal", TotalActivePower=0, RMSVoltage=230, RMSCurrent=0,
              AvailableControlState=["selfManagement", "consumptionForceOff"])
    equipment(108, 8, "HeatingActuator", "heating actuator", ActivePower=0)
    equipment(109, 9, "PTE", "three-phase PowerTag", NumberOfPhases=3,
              TotalActivePower=460, ActivePower=180, ActivePowerPhB=150, ActivePowerPhC=130,
              RMSVoltage=232, RMSVoltagePhB=230, RMSVoltagePhC=231,
              RMSCurrent=0.78, RMSCurrentPhB=0.65, RMSCurrentPhC=0.56)
    equipment(110, 10, "PTC", "PowerTag relay", ActivePower=0, CanBeScheduled=True)

    schedules = {
        "Heating": [
            _schedule(1, "Lounge weekdays", "DegreesC", (170, 205, 175)),
            _schedule(2, "Kitchen weekdays", "DegreesC", (160, 195, 165)),
        ],
        "OnOff": [
            _schedule(3, "plug schedule", "State", ("Off", "On", "Off")),
            _schedule(6, "hot water schedule", "State", ("Off", "On", "Off")),
        ],
        "Level": [
            _schedule(4, "light schedule", "Level", (0, 65, 0), Type="Lighting"),
            _schedule(5, "shutter schedule", "Level", (0, 100, 0), Type="Shutters"),
        ],
        "Smart": {"Overview": []},
    }
    boiler = {
        "Enabled": opentherm,
        "dhwEnable": True,
        "dhwFlowSetpoint": 480,
        "operatingMode": "Heating",
        "preDefinedRemoteBoilerParameters": {
            "dhwSetpoint": 480, "dhwSetpointLowerBound": 350, "dhwSetpointUpperBound": 600,
            "dhwSetpointReadWrite": True, "dhwSetpointTransferEnable": True,
            "maxChSetpoint": 650, "maxChSetpointLowerBound": 300, "maxChSetpointUpperBound": 750,
            "maxChSetpointReadWrite": True, "maxChSetpointTransferEnable": True,
        },
        "operationalData": {
            "SlaveStatus": 1 if fault else 10, "Ch1FlowTemperature": 490,
            "Dhw1Temperature": 440, "ChReturnTemperature": 410,
            "ChPressureBar": 4 if fault else 15, "RelativeModulationLevel": 0 if fault else 310,
        },
        "extendedDiagnostics": {"successfulBurnerStarts": 74, "burnerHours": 12},
    }
    return domain, schedules, boiler


def demo_smart_plan(plan_id, now):
    """Produce stable planning windows for the next 24 simulated hours."""
    local = now.astimezone(DEMO_ZONE)
    minute = local.hour * 60 + local.minute
    windows = SMART_WINDOWS[plan_id]
    allowed = any(start <= minute < end for start, end in windows)
    expires = now + timedelta(hours=24)
    commands = []
    for day in range(3):
        midnight = (local + timedelta(days=day)).replace(hour=0, minute=0, second=0, microsecond=0)
        for start, end in windows:
            for boundary, state in ((start, "selfManagement"), (end, "consumptionForceOff")):
                timestamp = midnight + timedelta(minutes=boundary)
                if now < timestamp <= expires:
                    commands.append({"timestamp": timestamp.isoformat(), "state": state})
    return {"id": plan_id, "Rolling24hView": {
        "expirationDate": expires.isoformat(),
        "currentState": "selfManagement" if allowed else "consumptionForceOff",
        "commands": commands,
    }}


def demo_tariff(now):
    """Generate a current day and forecast with an off-peak overnight price."""
    local = now.astimezone(DEMO_ZONE)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    def intervals(day):
        start = (midnight + timedelta(days=day)).astimezone(timezone.utc)
        end = (midnight + timedelta(days=day + 1)).astimezone(timezone.utc)
        result = []
        while start < end:
            hour = start.astimezone(DEMO_ZONE).hour
            following = start + timedelta(hours=1)
            result.append({
                "id": int(start.timestamp()), "from": start.isoformat(), "to": following.isoformat(),
                "price": 0.08 if hour < 6 else (0.32 if 16 <= hour < 20 else 0.24),
            })
            start = following
        return result

    current = intervals(0)
    price = next(slot["price"] for slot in current
                 if datetime.fromisoformat(slot["from"]) <= now < datetime.fromisoformat(slot["to"]))
    return {"EnergyTariff": {"CurrentDay": current, "Forecast": intervals(1),
                             "CurrentPrice": price, "CurrentPrice100Multiplier": price * 100}}
