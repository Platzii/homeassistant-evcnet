"""Config, email OTP, reauthentication and options flows for EVC-net."""
import asyncio
import logging
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback

from .api import (
    ApiError,
    AuthenticationError,
    EvcNetApiClient,
    InvalidOtp,
    PortalMoved,
    TwoFactorRequired,
)
from .const import (
    CONF_BASE_URL,
    CONF_CARD_ID,
    CONF_CUSTOMER_ID,
    CONF_IMAP_PASSWORD,
    CONF_IMAP_USERNAME,
    CONF_MAX_CHANNELS,
    DEFAULT_BASE_URL,
    DEFAULT_MAX_CHANNELS,
    DOMAIN,
)
from .session import create_client

_LOGGER = logging.getLogger(__name__)


def validate_url(url: str) -> bool:
    """Accept an http(s) origin without credentials, path, query or fragment."""
    try:
        parsed = urlparse(url)
        return (parsed.scheme in ("http", "https") and bool(parsed.hostname)
                and not parsed.username and not parsed.password
                and parsed.path in ("", "/") and not parsed.query and not parsed.fragment)
    except ValueError:
        return False


class EvcNetConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Keep the challenge cookies and CSRF token in memory until OTP succeeds."""
    VERSION = 1

    def __init__(self) -> None:
        self._user_input: dict[str, Any] = {}
        self._client: EvcNetApiClient | None = None
        self._save = None
        self._entry: ConfigEntry | None = None
        self._mode = "user"

    def _close_client(self):
        if self._client:
            self.hass.async_create_task(self._client.session.close())
            self._client = None

    @callback
    def async_remove(self):
        self._close_client()
        super().async_remove()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EvcNetOptionsFlowHandler()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._credentials("user", user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._entry = self._get_reconfigure_entry()
        return await self._credentials("reconfigure", user_input)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._entry = self._get_reauth_entry()
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._credentials("reauth_confirm", user_input)

    async def _credentials(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        self._mode = step
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        current = dict(self._entry.data) if self._entry else {}
        # A moved portal detected at runtime (coordinator) is offered as the new base URL.
        suggested_url = (
            self.hass.data.get(DOMAIN, {}).get("moved", {}).get(self._entry.entry_id) if self._entry else None
        )
        if user_input is not None:
            data = {**current, **user_input}
            if self._entry and not user_input.get(CONF_PASSWORD):
                data[CONF_PASSWORD] = current[CONF_PASSWORD]
            # Optional Google mailbox that supplies the emailed code. A blank password keeps the
            # saved one; a blank address turns the feature off. Entry updates are merged, so
            # keys of an existing entry are blanked instead of removed.
            imap_user = data.get(CONF_IMAP_USERNAME) or ""
            imap_password = user_input.get(CONF_IMAP_PASSWORD) or (
                current.get(CONF_IMAP_PASSWORD, "") if imap_user else "")
            for key, value in ((CONF_IMAP_USERNAME, imap_user), (CONF_IMAP_PASSWORD, imap_password)):
                if value or key in current:
                    data[key] = value
                else:
                    data.pop(key, None)
            if not validate_url(data[CONF_BASE_URL]):
                errors["base"] = "invalid_url"
            else:
                data[CONF_BASE_URL] = data[CONF_BASE_URL].rstrip("/")
                self._user_input = data
                unique_id = f"{data[CONF_USERNAME]}_{data[CONF_BASE_URL]}"
                if not self._entry:
                    await self.async_set_unique_id(unique_id)
                    self._abort_if_unique_id_configured()
                elif unique_id != self._entry.unique_id and any(
                    entry.unique_id == unique_id for entry in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                self._close_client()
                self._client, _, self._save = create_client(self.hass, data)
                try:
                    await self._client.authenticate()
                except TwoFactorRequired:
                    return await self.async_step_otp()
                except PortalMoved as err:
                    # Never followed automatically: show the new URL and let the user confirm it.
                    errors["base"] = "portal_moved"
                    placeholders["new_url"] = suggested_url = err.new_base_url
                except AuthenticationError as err:
                    _LOGGER.warning("EVC-net authentication rejected [%s]; response metadata: %s",
                                    type(err).__name__, self._client.last_response)
                    errors["base"] = "invalid_auth"
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    errors["base"] = "cannot_connect"
                except ApiError as err:
                    _LOGGER.warning("EVC-net login failed [%s]: %s; response metadata: %s",
                                    err.code, err, self._client.last_response)
                    errors["base"] = err.code
                else:
                    return await self._finish_auth()
        # Reauth keeps the account (username) fixed; a blank password reuses the saved one.
        schema = {}
        base_url = suggested_url or current.get(CONF_BASE_URL, DEFAULT_BASE_URL)
        schema[vol.Required(CONF_BASE_URL, default=base_url)] = str
        if step != "reauth_confirm":
            schema[vol.Required(CONF_USERNAME, default=current.get(CONF_USERNAME, ""))] = str
        if self._entry:
            schema[vol.Optional(CONF_PASSWORD, default="")] = str
        else:
            schema[vol.Required(CONF_PASSWORD)] = str
        schema[vol.Optional(CONF_IMAP_USERNAME, default=current.get(CONF_IMAP_USERNAME, ""))] = str
        schema[vol.Optional(CONF_IMAP_PASSWORD, default="")] = str
        return self.async_show_form(
            step_id=step, data_schema=vol.Schema(schema), errors=errors, description_placeholders=placeholders
        )

    async def async_step_otp(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if self._client is None:
            return self.async_abort(reason="challenge_expired")
        if user_input is not None:
            try:
                await self._client.verify_otp(user_input["otp"])
            except InvalidOtp:
                errors["base"] = "invalid_otp"
            except AuthenticationError:
                # Let the user explicitly restart login, avoiding repeated email requests.
                return self.async_abort(reason="challenge_expired")
            except (aiohttp.ClientError, asyncio.TimeoutError):
                errors["base"] = "cannot_connect"
            except ApiError as err:
                _LOGGER.warning("EVC-net OTP failed [%s]: %s; response metadata: %s",
                                err.code, err, self._client.last_response)
                errors["base"] = err.code
            else:
                return await self._finish_auth()
        return self.async_show_form(
            step_id="otp", data_schema=vol.Schema({vol.Required("otp"): str}), errors=errors)

    async def _finish_auth(self) -> ConfigFlowResult:
        # Neither the OTP nor the CSRF token is persisted.
        await self._save(self._client.export_cookies())
        self._close_client()
        if self._entry:
            self.hass.data.get(DOMAIN, {}).get("moved", {}).pop(self._entry.entry_id, None)
            data = self._user_input
            return self.async_update_reload_and_abort(
                self._entry, data_updates=data,
                unique_id=f"{data[CONF_USERNAME]}_{data[CONF_BASE_URL]}",
                reason="reauth_successful" if self._mode == "reauth_confirm" else "reconfigure_successful",
                reload_even_if_entry_is_unchanged=True,
            )
        return await self.async_step_card_config()

    async def async_step_card_config(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            data = {**self._user_input, **user_input}
            for key in (CONF_CARD_ID, CONF_CUSTOMER_ID):
                if not data.get(key):
                    data.pop(key, None)
            return self.async_create_entry(
                title=f"EVC-net ({data[CONF_USERNAME]})", data=data)
        return self.async_show_form(step_id="card_config", data_schema=vol.Schema({
            vol.Optional(CONF_CARD_ID): str, vol.Optional(CONF_CUSTOMER_ID): str}))


class EvcNetOptionsFlowHandler(OptionsFlowWithReload):
    """Handle options flow for EVC-net."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            # Update the config entry with new options
            return self.async_create_entry(title="", data=user_input)

        # Create options schema with current values
        current_options = dict(self.config_entry.options)
        # Show the values in effect: saved options, else the values from the initial setup.
        current = current_options or self.config_entry.data
        options_schema = vol.Schema(
            {
                vol.Optional(
                    CONF_CARD_ID,
                    description={"suggested_value": current.get(CONF_CARD_ID, "")},
                ): str,
                vol.Optional(
                    CONF_CUSTOMER_ID,
                    description={"suggested_value": current.get(CONF_CUSTOMER_ID, "")},
                ): str,
                vol.Optional(
                    CONF_MAX_CHANNELS,
                    default=current_options.get(CONF_MAX_CHANNELS, DEFAULT_MAX_CHANNELS),
                    description={"suggested_value": DEFAULT_MAX_CHANNELS}
                ): vol.Coerce(int),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=options_schema,
        )
