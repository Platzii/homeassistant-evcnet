"""The EVC-net integration."""
import asyncio
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service
from homeassistant.helpers.typing import ConfigType

from .api import ApiError, AuthenticationError
from .const import CONF_MAX_CHANNELS, DEFAULT_MAX_CHANNELS, DOMAIN
from .coordinator import EvcNetConfigEntry, EvcNetCoordinator
from .session import async_remove_session, create_client

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.SWITCH, Platform.BUTTON]

# This integration can only be set up from config entries, not from YAML
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


# Actions on a charging switch; names and fields are defined in services.yaml.
SWITCH_ACTIONS = ("refresh_status", "soft_reset", "hard_reset", "unlock_connector", "block", "unblock")


def _target_switches(hass: HomeAssistant, entity_ids: set[str]) -> list[Any]:
    """Return the charging switch entities of loaded entries matching entity_ids."""
    switches = [
        switch
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
        for switch in entry.runtime_data.entities.values()
        if switch.entity_id in entity_ids
    ]
    if not switches:
        raise ServiceValidationError("Select one or more EVC-net charging switches as target")
    return switches


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions (services) once for all config entries."""

    async def handle(call: ServiceCall) -> None:
        switches = _target_switches(hass, await service.async_extract_entity_ids(call))
        for switch in switches:
            if call.service == "start_charging":
                await switch.async_turn_on(card_id=call.data.get("card_id"))
            elif call.service == "stop_charging":
                await switch.async_turn_off()
            else:
                await switch.async_action(call.service)

    for name in ("start_charging", "stop_charging", *SWITCH_ACTIONS):
        hass.services.async_register(DOMAIN, name, handle)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EvcNetConfigEntry) -> bool:
    """Set up EVC-net from a config entry."""
    client, store, save = create_client(hass, entry.data)
    entry.async_on_unload(client.session.close)
    client.save_cookies = save
    client.auth_expired = lambda: entry.async_start_reauth(hass)
    try:
        saved = await store.async_load()
        if saved:
            client.restore_cookies(saved.get("cookies", []))
        if not client.is_authenticated:
            raise AuthenticationError("No saved session; authenticate through Home Assistant")
    except AuthenticationError as err:
        raise ConfigEntryAuthFailed("EVC-net authentication required") from err
    except (aiohttp.ClientError, asyncio.TimeoutError, ApiError) as err:
        raise ConfigEntryNotReady("Cannot connect to EVC-net") from err

    # Read max channels from options; default to DEFAULT_MAX_CHANNELS
    max_channels = int(entry.options.get(CONF_MAX_CHANNELS, DEFAULT_MAX_CHANNELS))
    coordinator = EvcNetCoordinator(hass, client, max_channels=max_channels, config_entry=entry)

    # Fetch initial data
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: EvcNetConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: EvcNetConfigEntry) -> None:
    """Delete the stored session when the entry is removed."""
    await async_remove_session(hass, entry.data)
