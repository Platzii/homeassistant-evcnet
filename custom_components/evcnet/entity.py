"""Shared base entity for EVC-net."""
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EvcNetCoordinator


class EvcNetEntity(CoordinatorEntity[EvcNetCoordinator]):
    """Entity bound to one charging spot (device)."""

    def __init__(self, coordinator: EvcNetCoordinator, spot_id: str) -> None:
        super().__init__(coordinator)
        self._spot_id = spot_id
        info = self.spot_data.get("info", {})
        self._spot_name = (info.get("NAME") or "").strip() or f"Charge Spot {spot_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, spot_id)},
            name=self._spot_name,
            manufacturer="Last Mile Solutions",
            model="EVC-net Charging Station",
            sw_version=info.get("SOFTWARE_VERSION"),
        )

    @property
    def spot_data(self) -> dict[str, Any]:
        """Latest coordinator data for this spot."""
        return (self.coordinator.data or {}).get(self._spot_id, {})

    @property
    def available(self) -> bool:
        """Available while updates succeed and the spot is known."""
        return super().available and self._spot_id in (self.coordinator.data or {})
