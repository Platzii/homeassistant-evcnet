"""Sensor platform for EVC-net."""
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import EvcNetConfigEntry, EvcNetCoordinator
from .entity import EvcNetEntity

_LOGGER = logging.getLogger(__name__)


@dataclass
class EvcNetSensorEntityDescription(SensorEntityDescription):
    """Describes EVC-net sensor entity."""

    value_fn: Callable[[dict[str, Any]], Any] | None = None


def get_nested_value(data: dict, *keys: str, default: Any = None) -> Any:
    """Safely get a nested value from a dictionary."""
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        elif isinstance(current, list) and len(current) > 0:
            # Handle array responses like {"0": [[{...}]]}
            # Check if key is numeric (as string or int)
            try:
                idx = int(key)
                if idx < len(current):
                    current = current[idx]
                else:
                    return default
            except (ValueError, TypeError):
                # If it's not a numeric key, try to access the first element
                current = current[0] if len(current) > 0 else default
                if isinstance(current, dict):
                    current = current.get(key, default)
        else:
            return default
    return current if current is not None else default


def extract_log_entries(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize log data to a flat list of entries."""
    log_data = data.get("log", [])

    # Some responses use a dict with numeric keys
    if isinstance(log_data, dict):
        log_data = log_data.get("0", [])

    if isinstance(log_data, list):
        # The API typically returns [[{...}, {...}]]
        if log_data and isinstance(log_data[0], list):
            log_entries = log_data[0]
        else:
            log_entries = log_data

        # Sanitize whitespace-heavy HTML fragments to single-line strings for editors
        sanitized: list[dict[str, Any]] = []
        for entry in log_entries:
            if not isinstance(entry, dict):
                continue

            new_entry = dict(entry)

            icon = new_entry.get("CARD_TYPE_ICON")
            if isinstance(icon, str):
                # Collapse newlines/tabs/spaces to a single space to keep JSON inline
                new_entry["CARD_TYPE_ICON"] = " ".join(icon.split())

            event_data = new_entry.get("EVENT_DATA")
            if isinstance(event_data, str):
                # Also normalize event data string spacing
                new_entry["EVENT_DATA"] = " ".join(event_data.split())

            sanitized.append(new_entry)

        return sanitized

    return []


def latest_log_entry(data: dict[str, Any]) -> dict[str, Any] | None:
    """Return the most recent log entry if available."""
    entries = extract_log_entries(data)
    if entries:
        return entries[0]
    return None


def summarize_log_rows(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return simplified rows with parsed icon metadata for frontend use."""
    rows: list[dict[str, Any]] = []
    for entry in entries:
        icon_title = parse_card_icon_title(entry.get("CARD_TYPE_ICON"))
        mdi_icon = map_icon_title_to_mdi(icon_title)
        info_text = entry.get("EVENT_DATA") or ""
        rows.append(
            {
                "date": entry.get("LOG_DATE"),
                "notification": entry.get("NOTIFICATION"),
                "power_kw": entry.get("MOM_POWER_KW"),
                "energy_kwh": entry.get("TRANS_ENERGY_DELIVERED_KWH"),
                "transaction_time": entry.get("TRANSACTION_TIME_H_M"),
                "card_id": entry.get("CARDID"),
                "client": entry.get("CUSTOMER_NAME"),
                "details": info_text,
                "icon_title": icon_title,
                "mdi_icon": mdi_icon,
            }
        )
    return rows


def parse_card_icon_title(icon_html: str | None) -> str | None:
    """Extract the title attribute (e.g., 'RFID') from the icon HTML."""
    if not icon_html or not isinstance(icon_html, str):
        return None
    # Simple extraction without regex to keep dependencies minimal
    icon_html = icon_html.replace('\"', '"')
    marker = "title='"
    alt_marker = 'title="'
    if marker in icon_html:
        start = icon_html.find(marker) + len(marker)
        end = icon_html.find("'", start)
        return icon_html[start:end] if end > start else None
    if alt_marker in icon_html:
        start = icon_html.find(alt_marker) + len(alt_marker)
        end = icon_html.find('"', start)
        return icon_html[start:end] if end > start else None
    return None


def map_icon_title_to_mdi(title: str | None) -> str | None:
    """Map known icon titles to MDI icons usable in HA UI."""
    if not title:
        return None
    title_upper = title.strip().upper()
    mapping = {
        "RFID": "mdi:nfc",  # Most common value seen in CARD_TYPE_ICON title
    }
    return mapping.get(title_upper)


def parse_locale_number(value: Any, default: float = 0.0) -> float:
    """Parse a number from a string, handling locale-specific formatting.

    Handles both comma and point as decimal separators (e.g., '1,888' or '1.888').
    Assumes that '.' or ',' is always a decimal separator, not a thousands separator.
    """
    if value is None:
        return default

    # If already a number, return it
    if isinstance(value, (int, float)):
        return float(value)

    # If not a string, try to convert
    if not isinstance(value, str):
        try:
            return float(value)
        except (ValueError, TypeError):
            return default

    # Remove whitespace
    value = value.strip()
    if not value:
        return default

    try:
        # Try direct conversion first (handles standard format with point as decimal)
        return float(value)
    except ValueError:
        pass

    # Handle locale-specific formatting
    # Both comma and point are treated as decimal separators
    if ',' in value:
        # Comma is decimal separator (e.g., '1,888' -> 1.888)
        value = value.replace(',', '.')

    try:
        return float(value)
    except ValueError as err:
        _LOGGER.warning("Error parsing number '%s': %s", value, err)
        return default


def convert_time_to_decimal_hours(time_str: str) -> float:
    """Convert [Dd]HH:MM to decimal hours (e.g. 2:30 -> 2.5, 1d03:09 -> 27.15)."""
    if not time_str or not isinstance(time_str, str):
        return 0.0

    match = re.fullmatch(r"\s*(?:(\d+)d)?(\d+):(\d+)\s*", time_str)
    if not match:
        _LOGGER.warning("Invalid time format: %s", time_str)
        return 0.0
    days, hours, minutes = (int(g or 0) for g in match.groups())
    return days * 24 + hours + minutes / 60.0


def convert_energy_to_kwh(value: float, unit: str) -> float:
    """Convert energy value from various units to kWh.

    Supports: Wh, kWh, MWh, GWh (case-insensitive).
    Returns the value in kWh.
    """
    unit_upper = unit.strip().upper()

    # Conversion factors to kWh
    conversion_factors = {
        "WH": 0.001,      # 1 Wh = 0.001 kWh
        "KWH": 1.0,       # 1 kWh = 1 kWh
        "MWH": 1000.0,    # 1 MWh = 1000 kWh
        "GWH": 1000000.0, # 1 GWh = 1000000 kWh
    }

    factor = conversion_factors.get(unit_upper, 1.0)
    if unit_upper not in conversion_factors:
        _LOGGER.warning("Unknown energy unit '%s', assuming kWh", unit)

    try:
        return float(value) * factor
    except (ValueError, TypeError) as err:
        _LOGGER.warning("Error converting energy value '%s' with unit '%s': %s", value, unit, err)
        return 0.0


def format_log_as_markdown(entries: list[dict[str, Any]], max_rows: int = 50) -> str:
    """Create a plain Markdown table similar to the portal view (no HTML tags)."""
    rows: list[str] = []
    header = "| Date | Notification | Power (kW) | Energy (kWh) | Time | Card | Client | Details |\n|---|---|---:|---:|---|---|---|---|"
    rows.append(header)
    for entry in entries[:max_rows]:
        date = entry.get("LOG_DATE") or ""
        note = entry.get("NOTIFICATION") or ""
        power = entry.get("MOM_POWER_KW")
        energy = entry.get("TRANS_ENERGY_DELIVERED_KWH")
        time = entry.get("TRANSACTION_TIME_H_M") or ""
        card_id = entry.get("CARDID") or ""
        client = entry.get("CUSTOMER_NAME") or ""
        details = entry.get("EVENT_DATA") or ""

        power_str = f"{power:.3f}" if isinstance(power, (int, float)) else (str(power) if power is not None else "")
        energy_str = f"{energy:.3f}" if isinstance(energy, (int, float)) else (str(energy) if energy is not None else "")

        row = f"| {date} | {note} | {power_str} | {energy_str} | {time} | {card_id} | {client} | {details} |"
        rows.append(row)

    return "\n".join(rows)


def get_channel_status_info(spot_data: dict[str, Any], channel: int) -> dict[str, Any] | None:
    """Return the status dict for the given channel (1-based) from spot_data, or None.

    status[0] is the list of channels (index 0 = channel 1, index 1 = channel 2).
    """
    status = spot_data.get("status", [])
    if not (
        isinstance(status, list)
        and len(status) > 0
        and isinstance(status[0], list)
        and len(status[0]) > 0
    ):
        return None
    channel_index = channel - 1
    channels_list = status[0]
    if channel_index < 0 or channel_index >= len(channels_list):
        return None
    return channels_list[channel_index]


def get_total_energy_usage_kwh(data: dict) -> float:
    """Extract total energy usage and convert to kWh, handling dynamic units."""
    number = get_nested_value(data, "total_energy_usage", 0, "number", default=0)
    unit = get_nested_value(data, "total_energy_usage", 0, "unit", default="kWh")

    # Parse the number if it's a string
    if isinstance(number, str):
        number = parse_locale_number(number, default=0.0)
    elif not isinstance(number, (int, float)):
        number = 0.0

    # Convert to kWh
    return convert_energy_to_kwh(number, unit)


SENSOR_TYPES: tuple[EvcNetSensorEntityDescription, ...] = (
    EvcNetSensorEntityDescription(
        key="status",
        name="Status",
        icon="mdi:ev-station",
        value_fn=lambda data: (
            get_nested_value(data, "status", 0, 0, "NOTIFICATION", default="Unknown")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="status_code",
        name="Status Code",
        icon="mdi:information",
        value_fn=lambda data: (
            get_nested_value(data, "status", 0, 0, "STATUS", default="Unknown")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="current_power",
        name="Current Power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt",
        value_fn=lambda data: (
            get_nested_value(data, "status", 0, 0, "MOM_POWER_KW", default=0)
        ),
    ),
    EvcNetSensorEntityDescription(
        key="energy_usage",
        name="Total Energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:flash",
        value_fn=get_total_energy_usage_kwh,
    ),
    EvcNetSensorEntityDescription(
        key="session_energy",
        name="Session Energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:battery-charging",
        value_fn=lambda data: (
            get_nested_value(data, "status", 0, 0, "TRANS_ENERGY_DELIVERED_KWH", default=0)
        ),
    ),
    EvcNetSensorEntityDescription(
        key="session_time",
        name="Session Time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        icon="mdi:timer",
        value_fn=lambda data: convert_time_to_decimal_hours(
            get_nested_value(data, "status", 0, 0, "TRANSACTION_TIME_H_M", default="")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="software_version",
        name="Software Version",
        icon="mdi:information",
        value_fn=lambda data: (
            get_nested_value(data, "info", "SOFTWARE_VERSION", default="Unknown")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="last_log_notification",
        name="Last Log Notification",
        icon="mdi:history",
        value_fn=lambda data: (
            (entry := latest_log_entry(data)) and entry.get("NOTIFICATION")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="last_log_time",
        name="Last Log Time",
        icon="mdi:clock-outline",
        value_fn=lambda data: (
            (entry := latest_log_entry(data)) and entry.get("LOG_DATE")
        ),
    ),
    EvcNetSensorEntityDescription(
        key="log_summary",
        name="Log Summary",
        icon="mdi:table",
        value_fn=lambda data: (
            len(extract_log_entries(data))
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EvcNetConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up EVC-net sensors."""
    coordinator = entry.runtime_data

    entities = []
    for spot_id in coordinator.data:
        # Get detected number of channels for this spot
        detected_channels = coordinator.spot_channels.get(str(spot_id), 1)
        # Use the larger of max_channels setting and detected channels
        effective_max = max(coordinator.max_channels, detected_channels)

        # If only one channel, use legacy sensors (original naming)
        if effective_max == 1:
            for description in SENSOR_TYPES:
                entities.append(EvcNetSensor(coordinator, description, spot_id))
        else:
            # Multiple channels: create channel-specific sensors for ALL channels (1..effective_max)
            for ch in range(1, effective_max + 1):
                for description in SENSOR_TYPES:
                    entities.append(
                        EvcNetChannelSensor(
                            coordinator,
                            description,
                            spot_id,
                            channel=ch,
                        )
                    )

    async_add_entities(entities)


LAST_LOG_FIELDS = {
    "log_date": "LOG_DATE",
    "log_notification": "NOTIFICATION",
    "log_event_type": "EVENT_TYPE",
    "log_event_source": "EVENT_SOURCE",
    "log_status": "STATUS",
    "log_power_kw": "MOM_POWER_KW",
    "log_energy_kwh": "TRANS_ENERGY_DELIVERED_KWH",
    "log_transaction_time": "TRANSACTION_TIME_H_M",
    "log_customer_name": "CUSTOMER_NAME",
    "log_card_id": "CARDID",
}


class _EvcNetSensorBase(EvcNetEntity, SensorEntity):
    """Common parts of the spot-level and channel-level sensors."""

    # Exclude large log attributes from Recorder (available at runtime for UI only)
    _unrecorded_attributes = frozenset({"log_entries", "log_rows", "log_markdown"})

    entity_description: EvcNetSensorEntityDescription

    def _log_data(self) -> dict[str, Any]:
        """Data holding the log for this sensor."""
        raise NotImplementedError

    def _base_attributes(self) -> dict[str, Any]:
        info = self.spot_data.get("info", {})
        return {
            "spot_id": self._spot_id,
            "address": info.get("ADDRESS"),
            "reference": info.get("REFERENCE"),
            "cost_center": info.get("COST_CENTER_NUMBER"),
            "network_type": info.get("NETWORK_TYPE"),
        }

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return additional state attributes."""
        attributes = self._base_attributes()
        key = self.entity_description.key
        log_entries = extract_log_entries(self._log_data()) if key.startswith(("log_", "last_log")) else []
        if log_entries and key == "log_summary":
            # Only entity with the full log (for a markdown card); not stored in Recorder
            attributes.update(
                {
                    "log_entries": log_entries,
                    "log_rows": summarize_log_rows(log_entries),
                    "log_markdown": format_log_as_markdown(log_entries),
                }
            )
        elif log_entries:
            latest = log_entries[0]
            attributes.update({name: latest.get(field) for name, field in LAST_LOG_FIELDS.items()})
        return {k: v for k, v in attributes.items() if v is not None}


class EvcNetSensor(_EvcNetSensorBase):
    """Sensor of a single-channel charging spot (original naming)."""

    def __init__(
        self,
        coordinator: EvcNetCoordinator,
        description: EvcNetSensorEntityDescription,
        spot_id: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, spot_id)
        self.entity_description = description
        self._attr_unique_id = f"{spot_id}_{description.key}"
        self._attr_name = f"{self._spot_name} {description.name}"

    def _log_data(self) -> dict[str, Any]:
        return self.spot_data

    def _base_attributes(self) -> dict[str, Any]:
        info = self.spot_data.get("info", {})
        return {
            **super()._base_attributes(),
            "channels": info.get("CHANNEL"),
            "transaction_time": info.get("TRANSACTION_TIME_H_M") or None,
            "customer_id": info.get("CUSTOMERS_IDX") or None,
            "customer_name": info.get("CUSTOMER_NAME") or None,
        }

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        spot_data = self.spot_data

        if self.entity_description.value_fn:
            try:
                value = self.entity_description.value_fn(spot_data)
                # Filter out empty strings
                if value == "":
                    return None

                # Parse locale-aware numbers for numeric sensors
                # Sensors with device_class and state_class expect numeric values
                if (self.entity_description.device_class is not None and
                    self.entity_description.state_class is not None and
                    isinstance(value, str)):
                    # This is a numeric sensor with a string value, parse it
                    parsed_value = parse_locale_number(value, default=0.0)
                    return parsed_value

                return value
            except (KeyError, TypeError, AttributeError) as err:
                _LOGGER.debug(
                    "Error getting value for %s: %s", self.entity_description.key, err
                )
                return None

        return None



class EvcNetChannelSensor(_EvcNetSensorBase):
    """Sensor for one channel of a multi-channel charging spot."""

    def __init__(
        self,
        coordinator: EvcNetCoordinator,
        description: EvcNetSensorEntityDescription,
        spot_id: str,
        channel: int,
    ) -> None:
        super().__init__(coordinator, spot_id)
        self.entity_description = description
        self._channel = int(channel)
        self._attr_unique_id = f"{spot_id}_ch{self._channel}_{description.key}"
        self._attr_name = f"{self._spot_name} Ch {self._channel} {description.name}"

    def _log_data(self) -> dict[str, Any]:
        return self.spot_data.get("channels", {}).get(self._channel, {})

    def _base_attributes(self) -> dict[str, Any]:
        return {**super()._base_attributes(), "channel": self._channel}

    @property
    def native_value(self) -> Any:
        """Return the state of the channel-specific sensor.

        Live values (current_power, session_energy, session_time, status,
        status_code) come from the API status for this channel. Log-only
        sensors (last_log_*, log_summary) use channel log data.
        """
        spot_data = self.spot_data
        ch_data = spot_data.get("channels", {}).get(self._channel, {})
        status_info = get_channel_status_info(spot_data, self._channel)
        latest = latest_log_entry(ch_data)

        key = self.entity_description.key

        if key == "current_power":
            if not status_info:
                return 0
            val = status_info.get("MOM_POWER_KW") or 0
            return parse_locale_number(val, default=0.0) if isinstance(val, str) else val
        if key == "session_energy":
            if not status_info:
                return 0
            val = status_info.get("TRANS_ENERGY_DELIVERED_KWH") or 0
            return parse_locale_number(val, default=0.0) if isinstance(val, str) else val
        if key == "session_time":
            if not status_info:
                return 0.0
            return convert_time_to_decimal_hours(
                status_info.get("TRANSACTION_TIME_H_M") or ""
            )
        if key == "status":
            return (status_info and status_info.get("NOTIFICATION")) or None
        if key == "status_code":
            return (status_info and status_info.get("STATUS")) or None
        if key == "last_log_notification":
            return (latest and latest.get("NOTIFICATION")) or None
        if key == "last_log_time":
            return (latest and latest.get("LOG_DATE")) or None
        if key == "log_summary":
            return len(extract_log_entries(ch_data))
        if key == "energy_usage":
            return get_total_energy_usage_kwh(spot_data)
        if key == "software_version":
            return get_nested_value(spot_data, "info", "SOFTWARE_VERSION", default="Unknown")

        return None
