"""Button platform for EVC-net."""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import EvcNetApiClient
from .const import ACTION_SETTLE_DELAY_SEC
from .coordinator import EvcNetConfigEntry, EvcNetCoordinator
from .entity import EvcNetEntity

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class EvcNetButtonEntityDescription(ButtonEntityDescription):
    """Button calling one portal action: press_fn(client, spot_id, channel)."""

    press_fn: Callable[[EvcNetApiClient, str, str], Awaitable]


# key is part of the unique ID: never change it.
BUTTONS: tuple[EvcNetButtonEntityDescription, ...] = (
    EvcNetButtonEntityDescription(key="refresh_status", name="Refresh Status", icon="mdi:refresh",
                                  press_fn=lambda c, spot, ch: c.get_status(spot)),
    EvcNetButtonEntityDescription(key="soft_reset", name="Soft Reset", icon="mdi:restart",
                                  press_fn=lambda c, spot, ch: c.soft_reset(spot, ch)),
    EvcNetButtonEntityDescription(key="hard_reset", name="Hard Reset", icon="mdi:restart-alert",
                                  press_fn=lambda c, spot, ch: c.hard_reset(spot, ch)),
    EvcNetButtonEntityDescription(key="unlock_connector", name="Unlock Connector", icon="mdi:lock-open-variant",
                                  press_fn=lambda c, spot, ch: c.unlock_connector(spot, ch)),
    EvcNetButtonEntityDescription(key="block", name="Block", icon="mdi:cancel",
                                  press_fn=lambda c, spot, ch: c.block(spot, ch)),
    EvcNetButtonEntityDescription(key="unblock", name="Unblock", icon="mdi:check-circle",
                                  press_fn=lambda c, spot, ch: c.unblock(spot, ch)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EvcNetConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EVC-net buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        EvcNetButton(coordinator, spot_id, description)
        for spot_id in coordinator.data
        for description in BUTTONS
    )


class EvcNetButton(EvcNetEntity, ButtonEntity):
    """Button for a charging spot action (acts on the spot's default channel)."""

    entity_description: EvcNetButtonEntityDescription

    def __init__(
        self, coordinator: EvcNetCoordinator, spot_id: str, description: EvcNetButtonEntityDescription
    ) -> None:
        super().__init__(coordinator, spot_id)
        self.entity_description = description
        self._attr_unique_id = f"{spot_id}_{description.key}"
        self._attr_name = f"{self._spot_name} {description.name}"

    async def async_press(self) -> None:
        """Run the action, wait for it to settle and refresh."""
        key = self.entity_description.key
        channel = str(self.spot_data.get("info", {}).get("CHANNEL", "1"))
        _LOGGER.info("Executing %s on spot %s, channel %s", key, self._spot_id, channel)
        try:
            await self.entity_description.press_fn(self.coordinator.client, self._spot_id, channel)
            await asyncio.sleep(ACTION_SETTLE_DELAY_SEC)
        except Exception as err:
            raise HomeAssistantError(f"Failed to execute {key}: {err}") from err
        finally:
            await self.coordinator.async_request_refresh()
