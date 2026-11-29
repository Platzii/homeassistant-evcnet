"""Switch platform for EVC-net."""
import asyncio
import logging
from collections.abc import Awaitable
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    ACTION_SETTLE_DELAY_SEC,
    CHARGESPOT_STATUS1_FLAGS,
    CHARGESPOT_STATUS2_FLAGS,
    CONF_CARD_ID,
    CONF_CUSTOMER_ID,
)
from .coordinator import EvcNetConfigEntry, EvcNetCoordinator
from .entity import EvcNetEntity
from .sensor import get_channel_status_info

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EvcNetConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one charging switch per channel."""
    coordinator = entry.runtime_data
    entities = []
    for spot_id in coordinator.data:
        channels = max(coordinator.max_channels, coordinator.spot_channels.get(str(spot_id), 1))
        for ch in range(1, channels + 1):
            switch = EvcNetChargingSwitch(coordinator, spot_id, entry, channel=ch)
            entities.append(switch)
            coordinator.entities[switch.unique_id] = switch
    async_add_entities(entities)


def _setting(entry: ConfigEntry, key: str) -> str | None:
    """Options override setup data once saved, so clearing a field in options clears it."""
    source = entry.options if entry.options else entry.data
    return source.get(key) or None


def _is_charging(status_value: Any) -> bool:
    """Decode the 64-bit hex status: charging = occupied without error conditions."""
    hex_status = str(status_value).zfill(16)
    status1 = int(hex_status[:8], 16)  # upper 32 bits
    status2 = int(hex_status[8:], 16)  # lower 32 bits
    if (
        status1 & CHARGESPOT_STATUS1_FLAGS["NO_COMMUNICATION"]
        or status1 & CHARGESPOT_STATUS1_FLAGS["FAULT"]
        or status2 & CHARGESPOT_STATUS2_FLAGS["BLOCKED"]
        or status2 & CHARGESPOT_STATUS2_FLAGS["FAULT"]
    ):
        return False
    return bool(status2 & CHARGESPOT_STATUS2_FLAGS["OCCUPIED"])


class EvcNetChargingSwitch(EvcNetEntity, SwitchEntity):
    """Charging on/off for one channel of a charging spot."""

    _attr_icon = "mdi:ev-station"

    def __init__(
        self,
        coordinator: EvcNetCoordinator,
        spot_id: str,
        entry: ConfigEntry,
        channel: int = 1,
    ) -> None:
        super().__init__(coordinator, spot_id)
        self._channel_number = max(1, int(channel))
        # Channel 1 keeps the original (pre multi-channel) unique ID and name: never change.
        if self._channel_number == 1:
            self._attr_unique_id = f"{spot_id}_charging"
            self._attr_name = f"{self._spot_name} Charging"
        else:
            self._attr_unique_id = f"{spot_id}_ch{self._channel_number}_charging"
            self._attr_name = f"{self._spot_name} Ch {self._channel_number} Charging"
        self._customer_id = _setting(entry, CONF_CUSTOMER_ID)
        self._card_id = _setting(entry, CONF_CARD_ID)
        self._detect_card_id()

    @property
    def _status_info(self) -> dict[str, Any]:
        return get_channel_status_info(self.spot_data, self._channel_number) or {}

    def _detect_card_id(self) -> None:
        """Use the card of the current/last session when none is configured."""
        if not self._card_id and (card := self._status_info.get("CARDID")):
            self._card_id = card
            _LOGGER.debug("Auto-detected card ID for spot %s", self._spot_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._detect_card_id()
        super()._handle_coordinator_update()

    @property
    def is_on(self) -> bool:
        """Return true if charging is active for this channel."""
        status_value = self._status_info.get("STATUS")
        return status_value is not None and _is_charging(status_value)

    def _channel(self) -> str:
        return str(self._channel_number)

    async def _run(self, description: str, call: Awaitable) -> None:
        """Run a portal action, refresh, and surface failures to the caller."""
        try:
            await call
            await asyncio.sleep(ACTION_SETTLE_DELAY_SEC)
        except Exception as err:
            raise HomeAssistantError(f"Failed to {description}: {err}") from err
        finally:
            await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start charging."""
        card_id = kwargs.get("card_id") or self._card_id
        if not card_id:
            raise ServiceValidationError(
                f"Cannot start charging on spot {self._spot_id}: no RFID card ID. "
                "Set it in the integration options, pass card_id to the action, "
                "or start a session with your card once to auto-detect it."
            )
        _LOGGER.info("Starting charging for spot %s on channel %s", self._spot_id, self._channel())
        await self._run(
            "start charging",
            self.coordinator.client.start_charging(
                self._spot_id, str(self._customer_id or ""), card_id, self._channel()
            ),
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop charging."""
        _LOGGER.info("Stopping charging for spot %s on channel %s", self._spot_id, self._channel())
        await self._run("stop charging", self.coordinator.client.stop_charging(self._spot_id, self._channel()))

    async def async_action(self, action: str) -> None:
        """Run a station action (service) on this switch's spot and channel."""
        client = self.coordinator.client
        if action == "refresh_status":
            call = client.get_status(self._spot_id)
        else:
            call = getattr(client, action)(self._spot_id, self._channel())
        _LOGGER.info("Performing %s on spot %s, channel %s", action, self._spot_id, self._channel())
        await self._run(action.replace("_", " "), call)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes for this channel."""
        status_info = self._status_info
        attributes = {
            "spot_id": self._spot_id,
            "status": status_info.get("STATUS"),
            "power_kw": status_info.get("MOM_POWER_KW"),
            "transaction_energy_kwh": status_info.get("TRANS_ENERGY_DELIVERED_KWH"),
            "transaction_time": status_info.get("TRANSACTION_TIME_H_M"),
            "customer_id": self._customer_id,
            "card_id": self._card_id,
            "channel": self._channel_number,
        }
        return {k: v for k, v in attributes.items() if v is not None}
