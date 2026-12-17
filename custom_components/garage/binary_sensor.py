"""Binärsensor pro Fahrzeug: „Etwas ist bald fällig oder überfällig“."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_UPDATED
from .manager import GarageManager
from .sensor import device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    mgr: GarageManager = hass.data[DOMAIN]
    async_add_entities(AttentionBinarySensor(mgr, entry, vehicle_id) for vehicle_id in mgr.vehicles)


class AttentionBinarySensor(BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "needs_attention"

    def __init__(self, mgr: GarageManager, entry: ConfigEntry, vehicle_id: str) -> None:
        self._mgr = mgr
        self._vehicle_id = vehicle_id
        self._attr_unique_id = f"{entry.entry_id}_{vehicle_id}_needs_attention"
        self._attr_device_info = device_info(entry, mgr.vehicles[vehicle_id])

    def _items(self) -> list[dict[str, Any]]:
        vehicle = self._mgr.vehicles.get(self._vehicle_id)
        if not vehicle:
            return []
        return [i for i in self._mgr.vehicle_items(vehicle) if i["status"] in ("overdue", "soon")]

    @property
    def available(self) -> bool:
        return self._vehicle_id in self._mgr.vehicles

    @property
    def is_on(self) -> bool:
        return bool(self._items())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        items = self._items()
        return {
            "overdue": [i.get("name") or i["kind"] for i in items if i["status"] == "overdue"],
            "soon": [i.get("name") or i["kind"] for i in items if i["status"] == "soon"],
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self.async_write_ha_state)
        )
