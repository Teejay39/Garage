"""Sensoren pro Fahrzeug: Kilometerstand, nächste Fälligkeit, Anzahl Fälligkeiten, Versicherungs-Kilometer, Verbrauch."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SIGNAL_UPDATED
from .manager import GarageManager


def device_info(entry: ConfigEntry, vehicle: dict[str, Any]) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}_{vehicle['id']}")},
        name=vehicle["name"],
        model=vehicle["plate"] or None,
        manufacturer="Garage",
    )


def _summary(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "item": i.get("name") or i["kind"] if i["kind"] == "custom" else i["kind"],
            "status": i["status"],
            "due_date": i.get("due_date"),
            "days_left": i.get("days_left"),
            "km_left": i.get("km_left"),
        }
        for i in items
        if i["kind"] != "ins_km"
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    mgr: GarageManager = hass.data[DOMAIN]
    entities: list[SensorEntity] = []
    for vehicle_id, vehicle in mgr.vehicles.items():
        entities += [
            OdometerSensor(mgr, entry, vehicle_id),
            NextDueSensor(mgr, entry, vehicle_id),
            AttentionSensor(mgr, entry, vehicle_id),
            CostsYearSensor(mgr, entry, vehicle_id),
        ]
        if vehicle["insurance"]["enabled"] and vehicle["insurance"]["limit_km"]:
            entities.append(InsuranceSensor(mgr, entry, vehicle_id))
        if vehicle["fuel"]["enabled"]:
            entities += [FuelConsumptionSensor(mgr, entry, vehicle_id), FuelCostSensor(mgr, entry, vehicle_id)]
    async_add_entities(entities)


class GarageSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    key = ""

    def __init__(self, mgr: GarageManager, entry: ConfigEntry, vehicle_id: str) -> None:
        self._mgr = mgr
        self._vehicle_id = vehicle_id
        self._attr_unique_id = f"{entry.entry_id}_{vehicle_id}_{self.key}"
        self._attr_translation_key = self.key
        self._attr_device_info = device_info(entry, mgr.vehicles[vehicle_id])

    @property
    def _vehicle(self) -> dict[str, Any] | None:
        return self._mgr.vehicles.get(self._vehicle_id)

    @property
    def available(self) -> bool:
        return self._vehicle is not None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self.async_write_ha_state)
        )


class OdometerSensor(GarageSensor):
    key = "odometer"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_state_class = SensorStateClass.TOTAL
    _attr_icon = "mdi:counter"

    @property
    def native_value(self) -> int | None:
        return self._vehicle["odometer"] if self._vehicle else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        vehicle = self._vehicle
        if not vehicle:
            return {}
        view = self._mgr.vehicle_view(vehicle)
        return {"km_per_month": view["avg_km_month"], "plate": vehicle["plate"] or None}


class NextDueSensor(GarageSensor):
    """Tage bis zur nächsten Fälligkeit (negativ = überfällig)."""

    key = "next_due"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:car-clock"

    @property
    def native_value(self) -> int | None:
        vehicle = self._vehicle
        item = self._mgr.next_due(vehicle) if vehicle else None
        return item.get("eta_days") if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        vehicle = self._vehicle
        if not vehicle:
            return {}
        item = self._mgr.next_due(vehicle)
        attrs: dict[str, Any] = {"items": _summary(self._mgr.vehicle_items(vehicle))}
        if item:
            attrs.update({"next_item": item.get("name") or item["kind"], "status": item["status"]})
        return attrs


class AttentionSensor(GarageSensor):
    """Anzahl der Fälligkeiten, die bald fällig oder überfällig sind."""

    key = "attention"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:car-wrench"

    def _items(self) -> list[dict[str, Any]]:
        vehicle = self._vehicle
        if not vehicle:
            return []
        return [i for i in self._mgr.vehicle_items(vehicle) if i["status"] in ("overdue", "soon")]

    @property
    def native_value(self) -> int:
        return len(self._items())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        items = self._items()
        return {
            "overdue": [i.get("name") or i["kind"] for i in items if i["status"] == "overdue"],
            "soon": [i.get("name") or i["kind"] for i in items if i["status"] == "soon"],
        }


class InsuranceSensor(GarageSensor):
    """Verbleibende Kilometer der Jahreslaufleistung laut Versicherung."""

    key = "insurance_remaining"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:road-variant"

    def _mileage(self) -> dict[str, Any] | None:
        vehicle = self._vehicle
        if not vehicle:
            return None
        return next((i for i in self._mgr.vehicle_items(vehicle) if i["kind"] == "ins_km"), None)

    @property
    def native_value(self) -> int | None:
        item = self._mileage()
        return item.get("remaining") if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self._mileage()
        if not item:
            return {}
        return {
            key: item.get(key)
            for key in ("status", "limit", "used", "projected", "exceed_date", "start_date", "end_date")
        }


class FuelConsumptionSensor(GarageSensor):
    """Durchschnittsverbrauch aus dem Tankbuch (Volltank-Methode)."""

    key = "fuel_consumption"
    _attr_native_unit_of_measurement = "L/100 km"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:gas-station"

    def _stats(self) -> dict[str, Any] | None:
        vehicle = self._vehicle
        return self._mgr.fuel_summary(vehicle) if vehicle else None

    @property
    def native_value(self) -> float | None:
        stats = self._stats()
        return stats["avg_l_100km"] if stats else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stats = self._stats()
        if not stats:
            return {}
        last = stats["recent"][0] if stats["recent"] else None
        return {
            "last_l_100km": stats["last_l_100km"],
            "km_tracked": stats["km_tracked"],
            "total_liters": stats["total_liters"],
            "fuel_stops": stats["count"],
            "tank_liters": stats["tank_liters"],
            "estimated_range_km": stats["range_km"],
            "last_fuel_date": last["date"] if last else None,
        }


class FuelCostSensor(GarageSensor):
    """Spritkosten pro 100 km aus dem Tankbuch (in der Währung von Home Assistant)."""

    key = "fuel_cost"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash"

    @property
    def native_unit_of_measurement(self) -> str:
        return f"{self.hass.config.currency}/100 km" if self.hass else "/100 km"

    def _stats(self) -> dict[str, Any] | None:
        vehicle = self._vehicle
        return self._mgr.fuel_summary(vehicle) if vehicle else None

    @property
    def native_value(self) -> float | None:
        stats = self._stats()
        return stats["cost_100km"] if stats else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stats = self._stats()
        if not stats:
            return {}
        return {"total_cost": stats["total_cost"], "last_price_per_liter": stats["last_price_l"]}
class CostsYearSensor(GarageSensor):
    """Summe der Kosten im laufenden Kalenderjahr: Historie plus Tankbuch (wenn an)."""

    key = "costs_year"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:cash-multiple"

    def __init__(self, mgr: GarageManager, entry: ConfigEntry, vehicle_id: str) -> None:
        super().__init__(mgr, entry, vehicle_id)
        self._attr_native_unit_of_measurement = mgr.hass.config.currency

    @property
    def native_value(self) -> float | None:
        return self._mgr.costs_this_year(self._vehicle_id) if self._vehicle else None

    @property
    def last_reset(self) -> datetime:
        now = dt_util.now()
        return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        view = self._mgr.history_view(self._vehicle_id)
        if not view:
            return {}
        costs = view["all_costs"] or view["costs"]
        attrs = {"total": costs["total"], "last_12_months": costs["last_12m"], "entries": costs["count"],
                 "maintenance_this_year": view["costs"]["year"]}
        if view["fuel_costs"]:
            attrs["fuel_this_year"] = view["fuel_costs"]["year"]
        return attrs
