"""Guard tests: entity unique IDs, names and core entity behaviour must not change."""
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.evcnet import button, sensor, switch
from custom_components.evcnet.const import DOMAIN
from custom_components.evcnet.coordinator import EvcNetCoordinator

pytestmark = pytest.mark.asyncio

SENSOR_KEYS = [
    ("status", "Status"), ("status_code", "Status Code"), ("current_power", "Current Power"),
    ("energy_usage", "Total Energy"), ("session_energy", "Session Energy"),
    ("session_time", "Session Time"), ("software_version", "Software Version"),
    ("last_log_notification", "Last Log Notification"), ("last_log_time", "Last Log Time"),
    ("log_summary", "Log Summary"),
]
BUTTONS = [
    ("refresh_status", "Refresh Status"), ("soft_reset", "Soft Reset"), ("hard_reset", "Hard Reset"),
    ("unlock_connector", "Unlock Connector"), ("block", "Block"), ("unblock", "Unblock"),
]
LOG = [[{"LOG_DATE": "2026-11-20 10:00", "NOTIFICATION": "Charging", "CARDID": "CARD1",
         "MOM_POWER_KW": 7.4, "TRANS_ENERGY_DELIVERED_KWH": 3.2}]]


def _spot(name="Garage", channels=1):
    status = [[{"CHANNEL": str(ch), "STATUS": "0000000000010000", "NOTIFICATION": "Charging",
                "MOM_POWER_KW": "7,4", "TRANS_ENERGY_DELIVERED_KWH": 3.2,
                "TRANSACTION_TIME_H_M": "1d01:30", "CARDID": "CARD1"} for ch in range(1, channels + 1)]]
    return {
        "info": {"IDX": "42", "NAME": name, "CHANNEL": "1", "SOFTWARE_VERSION": "1.2.3"},
        "status": status,
        "total_energy_usage": [{"number": "1,5", "unit": "MWh"}],
        "log": LOG,
        "channels": {ch: {"log": LOG} for ch in range(1, channels + 1)},
    }


async def _entities(tmp_path, max_channels=1, name="Garage"):
    hass = HomeAssistant(str(tmp_path))
    coordinator = EvcNetCoordinator(hass, Mock(), max_channels=max_channels)
    coordinator.data = {"42": _spot(name, max_channels)}
    coordinator.spot_channels = {"42": max_channels}
    entry = Mock(entry_id="entry", data={}, options={}, runtime_data=coordinator)
    hass.data[DOMAIN] = {"entry": coordinator}
    found = []
    for platform in (sensor, switch, button):
        await platform.async_setup_entry(hass, entry, found.extend)
    for entity in found:
        entity.hass = hass
    return coordinator, found


async def test_single_channel_ids_and_names(tmp_path):
    _, entities = await _entities(tmp_path)
    expected = (
        [(f"42_{k}", f"Garage {n}") for k, n in SENSOR_KEYS]
        + [("42_charging", "Garage Charging")]
        + [(f"42_{k}", f"Garage {n}") for k, n in BUTTONS]
    )
    assert [(e.unique_id, e.name) for e in entities] == expected


async def test_multi_channel_ids_and_names(tmp_path):
    _, entities = await _entities(tmp_path, max_channels=2)
    expected = (
        [(f"42_ch{ch}_{k}", f"Garage Ch {ch} {n}") for ch in (1, 2) for k, n in SENSOR_KEYS]
        + [("42_charging", "Garage Charging"), ("42_ch2_charging", "Garage Ch 2 Charging")]
        + [(f"42_{k}", f"Garage {n}") for k, n in BUTTONS]
    )
    assert [(e.unique_id, e.name) for e in entities] == expected


async def test_missing_name_falls_back_to_spot_id(tmp_path):
    _, entities = await _entities(tmp_path, name="")
    assert {e.name.split(" Charging")[0] for e in entities if e.unique_id == "42_charging"} == {"Charge Spot 42"}
    assert all(e.device_info["name"] == "Charge Spot 42" for e in entities)


async def test_single_channel_values(tmp_path):
    _, entities = await _entities(tmp_path)
    values = {e.unique_id: e.native_value for e in entities if hasattr(e, "native_value")}
    assert values["42_status"] == "Charging"
    assert values["42_current_power"] == pytest.approx(7.4)
    assert values["42_energy_usage"] == pytest.approx(1500.0)
    assert values["42_session_time"] == pytest.approx(25.5)
    assert values["42_log_summary"] == 1
    assert values["42_last_log_time"] == "2026-11-20 10:00"


async def test_log_summary_attributes_single_and_multi_channel(tmp_path):
    for channels, uid in ((1, "42_log_summary"), (2, "42_ch2_log_summary")):
        _, entities = await _entities(tmp_path, max_channels=channels)
        log_sensor = next(e for e in entities if e.unique_id == uid)
        attrs = log_sensor.extra_state_attributes
        assert attrs["log_markdown"].splitlines()[2].startswith("| 2026-11-20 10:00 | Charging | 7.400 |")
        assert attrs["log_rows"][0]["card_id"] == "CARD1"


async def test_switch_state_from_status_flags(tmp_path):
    coordinator, entities = await _entities(tmp_path)
    sw = next(e for e in entities if e.unique_id == "42_charging")
    assert sw.is_on  # OCCUPIED flag
    coordinator.data["42"]["status"][0][0]["STATUS"] = "0000000000000000"
    assert not sw.is_on  # available
    coordinator.data["42"]["status"][0][0]["STATUS"] = "0000000000030000"
    assert not sw.is_on  # occupied but blocked
    coordinator.data["42"]["status"][0][0]["STATUS"] = "3000000000010000"
    assert not sw.is_on  # no communication


async def test_button_press_calls_api_with_channel(tmp_path):
    coordinator, entities = await _entities(tmp_path)
    coordinator.client = Mock(soft_reset=AsyncMock(), get_status=AsyncMock())
    coordinator.async_request_refresh = AsyncMock()
    button.ACTION_SETTLE_DELAY_SEC = 0
    by_id = {e.unique_id: e for e in entities}
    await by_id["42_soft_reset"].async_press()
    coordinator.client.soft_reset.assert_awaited_once_with("42", "1")
    await by_id["42_refresh_status"].async_press()
    coordinator.client.get_status.assert_awaited_once_with("42")


async def test_failures_are_raised_not_swallowed(tmp_path):
    from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

    coordinator, entities = await _entities(tmp_path)
    switch.ACTION_SETTLE_DELAY_SEC = button.ACTION_SETTLE_DELAY_SEC = 0
    coordinator.async_request_refresh = AsyncMock()
    coordinator.client = Mock(stop_charging=AsyncMock(side_effect=RuntimeError("portal down")),
                              hard_reset=AsyncMock(side_effect=RuntimeError("portal down")),
                              start_charging=AsyncMock())
    by_id = {e.unique_id: e for e in entities}
    with pytest.raises(HomeAssistantError, match="portal down"):
        await by_id["42_charging"].async_turn_off()
    with pytest.raises(HomeAssistantError, match="portal down"):
        await by_id["42_hard_reset"].async_press()
    assert coordinator.async_request_refresh.await_count == 2  # still refreshed
    sw = by_id["42_charging"]
    sw._card_id = None
    coordinator.data["42"]["status"][0][0]["CARDID"] = None
    with pytest.raises(ServiceValidationError):
        await sw.async_turn_on()
    coordinator.client.start_charging.assert_not_awaited()


@pytest.mark.parametrize("data,options,expected", [
    ({"card_id": "SETUP"}, {}, "SETUP"),                       # options never saved
    ({"card_id": "SETUP"}, {"card_id": "OPT"}, "OPT"),         # options win
    ({"card_id": "SETUP"}, {"max_channels": 1}, None),         # cleared in options
])
async def test_card_id_setting_precedence(data, options, expected):
    assert switch._setting(Mock(data=data, options=options), "card_id") == expected


async def test_actions_dispatch_to_switch_channel(tmp_path):
    import importlib.util

    from homeassistant.exceptions import ServiceValidationError

    spec = importlib.util.spec_from_file_location(
        "custom_components.evcnet.setup_actions", switch.__file__.replace("switch.py", "__init__.py"),
        submodule_search_locations=None)
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)

    coordinator, entities = await _entities(tmp_path, max_channels=2)
    switch.ACTION_SETTLE_DELAY_SEC = 0
    coordinator.async_request_refresh = AsyncMock()
    coordinator.client = Mock(soft_reset=AsyncMock(), get_status=AsyncMock())
    ch2 = next(e for e in entities if e.unique_id == "42_ch2_charging")
    ch2.entity_id = "switch.garage_ch_2_charging"
    hass = Mock()
    from homeassistant.config_entries import ConfigEntryState

    hass.config_entries.async_entries.return_value = [
        Mock(runtime_data=coordinator, state=ConfigEntryState.LOADED),
        Mock(runtime_data=None, state=ConfigEntryState.SETUP_ERROR),
    ]

    assert setup._target_switches(hass, {"switch.garage_ch_2_charging"}) == [ch2]
    with pytest.raises(ServiceValidationError):
        setup._target_switches(hass, {"switch.other"})
    await ch2.async_action("soft_reset")
    coordinator.client.soft_reset.assert_awaited_once_with("42", "2")
    await ch2.async_action("refresh_status")
    coordinator.client.get_status.assert_awaited_once_with("42")
