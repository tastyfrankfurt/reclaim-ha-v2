"""Base entity for the Reclaim heat pump."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ReclaimCoordinator


class ReclaimEntity(CoordinatorEntity[ReclaimCoordinator]):
    """An entity backed by one controller register."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ReclaimCoordinator, description: EntityDescription
    ) -> None:
        """Link the entity to the device."""
        super().__init__(coordinator)
        self.entity_description = description
        device = coordinator.device.decimal
        self._attr_unique_id = f"{device}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device)},
            manufacturer="Reclaim Energy",
            model="Heat pump hot water (v2 controller)",
            serial_number=device,
        )

    @property
    def register_value(self):
        """Current decoded value of this entity's register."""
        data = self.coordinator.data
        return None if data is None else data.get(self.entity_description.key)

    @property
    def available(self) -> bool:
        """Available while connected and the register has a known value."""
        return self.coordinator.connected and self.register_value is not None
