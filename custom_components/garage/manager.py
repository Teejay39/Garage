"""Garage: Fahrzeuge, Kilometerstand, Fälligkeiten, Erinnerungen."""
from __future__ import annotations

import asyncio
import copy
import logging
from datetime import date, datetime
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LANGUAGE,
    CONF_LEAD_DAYS,
    CONF_LEAD_KM,
    CONF_NOTIFY,
    CONF_OVERDUE_REPEAT,
    CONF_REMINDER_TIME,
    CONF_SUMMER_FROM,
    CONF_RECEIPT_AI,
    CONF_SHOW_FUEL,
    CONF_SORT_DUE,
    CONF_CARD_DESIGN,
    CONF_TIRE_MAX_AGE,
    CONF_WINTER_FROM,
    DEFAULT_CANCEL_MD,
    DEFAULT_LANGUAGE,
    DEFAULT_LEAD_DAYS,
    DEFAULT_LEAD_KM,
    DEFAULT_OVERDUE_REPEAT,
    DEFAULT_REMINDER_TIME,
    DEFAULT_SUMMER_FROM,
    DEFAULT_SHOW_FUEL,
    DEFAULT_SORT_DUE,
    DEFAULT_CARD_DESIGN,
    CARD_DESIGNS,
    DEFAULT_TIRE_MAX_AGE,
    DEFAULT_WINTER_FROM,
    DOMAIN,
    EVENT_REMINDER,
    FRONTEND_VERSION,
    SIGNAL_UPDATED,
    STORAGE_VERSION,
    TIRE_AGE_LEAD_DAYS,
    TIRE_LEAD_DAYS,
)
from .fuel import FUEL_MAX, clean_log, tank_liters, fuel_entry, fuel_view, fuel_warnings, sort_log
from .i18n import build_notification, item_label, resolve_language
from .logic import (
    add_months,
    avg_km_per_day,
    cost_summary,
    merge_cost_summaries,
    evaluate,
    insurance_change_due,
    insurance_mileage,
    log_km,
    month_end,
    parse_date,
    parse_cost,
    parse_md,
    parse_month_end,
    roll_insurance_year,
    tire_age,
    tires_due,
    valid_md,
)

_LOGGER = logging.getLogger(__name__)

MAX_VEHICLES = 20
MAX_CUSTOM = 20
MAX_TIRE_SETS = 10
HISTORY_PER_VEHICLE = 200  # Einträge pro Fahrzeug (die ältesten fallen weg)
SEVERITY = {"overdue": 0, "soon": 1, "ok": 2, "unset": 3}


# ---------------------------- Datenmodell ----------------------------
def _num(value: Any, low: int = 0, high: int = 10_000_000) -> int | None:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def _day(value: Any) -> str | None:
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else None


def _month_end_day(value: Any) -> str | None:
    parsed = parse_month_end(value)
    return parsed.isoformat() if parsed else None


def _bool(value: Any, default: bool) -> bool:
    return default if value is None else bool(value)


def _custom_item(raw: dict[str, Any]) -> dict[str, Any] | None:
    name = str(raw.get("name") or "").strip()[:60]
    if not name:
        return None
    return {
        "id": str(raw.get("id") or f"c{uuid4().hex[:6]}"),
        "name": name,
        "due_date": _day(raw.get("due_date")),
        "due_km": _num(raw.get("due_km")),
        "interval_months": _num(raw.get("interval_months"), 1, 240),
        "interval_km": _num(raw.get("interval_km"), 1, 1_000_000),
    }


def _tire_set(raw: dict[str, Any]) -> dict[str, Any] | None:
    season = raw.get("season") if raw.get("season") in ("winter", "summer", "allseason") else "summer"
    name = str(raw.get("name") or "").strip()[:60]
    size = str(raw.get("size") or "").strip()[:30]
    made = _month_end_day(raw.get("made"))
    if not (name or size or made):
        return None
    return {
        "id": str(raw.get("id") or f"t{uuid4().hex[:6]}"),
        "name": name or size or season,
        "season": season,
        "size": size,
        "made": made,
        "max_age": _num(raw.get("max_age"), 1, 15),
        "active": _bool(raw.get("active"), True),
    }


def history_entry(raw: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Historie-Eintrag prüfen. Alte Einträge ohne ID oder Kosten werden ergänzt."""
    base = dict(existing or {})

    def pick(key: str) -> Any:
        return raw[key] if key in raw else base.get(key)

    vehicle_id = str(base.get("vehicle") or raw.get("vehicle") or "")
    day = _day(pick("date"))
    if not vehicle_id or day is None:
        return None
    item = str(base.get("item") or raw.get("item") or "manual")
    name = str(pick("name") or "").strip()[:60]
    if not name:
        if item == "manual":
            return None
        name = item
    return {
        "id": str(base.get("id") or raw.get("id") or f"h{uuid4().hex[:8]}"),
        "at": str(base.get("at") or raw.get("at") or dt_util.now().isoformat()),
        "vehicle": vehicle_id,
        "item": item,
        "name": name,
        "km": _num(pick("km")),
        "date": day,
        "cost": parse_cost(pick("cost")),
        "note": str(pick("note") or "").strip()[:200],
    }


def new_vehicle() -> dict[str, Any]:
    return {
        "id": "",
        "name": "",
        "plate": "",
        "persons": [],
        "odometer_entity": "",
        "odometer": None,
        "est_year_km": None,
        "odo_log": [],
        "tuv": {"enabled": True, "due_date": None, "interval_months": 24},
        "service": {
            "enabled": True, "due_date": None, "due_km": None,
            "interval_months": 12, "interval_km": 15000,
        },
        "tires": {"enabled": False, "current": "summer", "summer_type": "summer", "year_round": False},
        "insurance": {
            "enabled": False, "limit_km": None, "start_date": None, "start_km": None,
            "cancel_md": DEFAULT_CANCEL_MD, "track_change": True, "change_ack": None,
            "start_pending": False,
        },
        "custom": [],
        "tire_sets": [],
        "fuel": {"enabled": False, "tank_liters": None},
        "fuel_log": [],
        "notified": {},
    }


def normalize(raw: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Eingabe (Karte, Speicher, Dienst) zu einem sauberen Fahrzeug machen."""
    base = copy.deepcopy(existing) if existing else new_vehicle()
    vehicle = new_vehicle()
    vehicle["id"] = str(base.get("id") or raw.get("id") or uuid4().hex[:8])

    def pick(key: str, default: Any = None) -> Any:
        return raw[key] if key in raw else base.get(key, default)

    def section(key: str) -> dict[str, Any]:
        merged = dict(base.get(key) or {})
        merged.update(raw.get(key) or {})
        return merged

    vehicle["name"] = str(pick("name", "")).strip()[:60]
    vehicle["plate"] = str(pick("plate", "") or "").strip()[:20]
    vehicle["persons"] = list(dict.fromkeys(str(p) for p in (pick("persons", []) or []) if isinstance(p, str)))
    vehicle["odometer_entity"] = str(pick("odometer_entity", "") or "").strip()
    vehicle["odometer"] = _num(pick("odometer"))
    vehicle["est_year_km"] = _num(pick("est_year_km"), 1, 1_000_000)
    vehicle["odo_log"] = [
        {"d": str(e["d"])[:10], "km": int(e["km"])}
        for e in (base.get("odo_log") or [])
        if isinstance(e, dict) and parse_date(e.get("d")) and e.get("km") is not None
    ]
    vehicle["notified"] = dict(base.get("notified") or {})
    vehicle["fuel"] = {
        "enabled": _bool(section("fuel").get("enabled"), False),
        "tank_liters": tank_liters(section("fuel").get("tank_liters")),
    }
    vehicle["fuel_log"] = clean_log(base.get("fuel_log"))

    tuv = section("tuv")
    vehicle["tuv"] = {
        "enabled": _bool(tuv.get("enabled"), True),
        "due_date": _month_end_day(tuv.get("due_date")),  # der TÜV hängt am Monat, nicht am Tag
        "interval_months": _num(tuv.get("interval_months"), 1, 120) or 24,
    }
    svc = section("service")
    vehicle["service"] = {
        "enabled": _bool(svc.get("enabled"), True),
        "due_date": _day(svc.get("due_date")),
        "due_km": _num(svc.get("due_km")),
        "interval_months": _num(svc.get("interval_months"), 1, 120),
        "interval_km": _num(svc.get("interval_km"), 1, 1_000_000),
    }
    tires = section("tires")
    vehicle["tires"] = {
        "enabled": _bool(tires.get("enabled"), False),
        "current": tires.get("current") if tires.get("current") in ("winter", "summer") else "summer",
        # Was im Sommer drauf ist: Sommer- oder Allwetterreifen (Winterreifen wechseln sich damit ab)
        "summer_type": "allseason" if tires.get("summer_type") == "allseason" else "summer",
        # Allwetterreifen das ganze Jahr: kein Wechsel, keine Erinnerung
        "year_round": _bool(tires.get("year_round"), False),
    }
    ins = section("insurance")
    vehicle["insurance"] = {
        "enabled": _bool(ins.get("enabled"), False),
        "limit_km": _num(ins.get("limit_km"), 1, 1_000_000),
        "start_date": _day(ins.get("start_date")),
        "start_km": _num(ins.get("start_km")),
        "cancel_md": str(ins["cancel_md"]).strip() if valid_md(ins.get("cancel_md")) else DEFAULT_CANCEL_MD,
        "track_change": _bool(ins.get("track_change"), True),
        "change_ack": _day(ins.get("change_ack")),
        "start_pending": _bool(ins.get("start_pending"), False),
    }
    old_ins = (existing or {}).get("insurance") or {}
    if existing and (
        vehicle["insurance"]["start_km"] != old_ins.get("start_km")
        or vehicle["insurance"]["start_date"] != old_ins.get("start_date")
    ):
        vehicle["insurance"]["start_pending"] = False  # wurde von Hand angepasst
    customs = raw.get("custom") if "custom" in raw else base.get("custom", [])
    vehicle["custom"] = [c for c in (_custom_item(x) for x in (customs or [])[:MAX_CUSTOM] if isinstance(x, dict)) if c]
    sets = raw.get("tire_sets") if "tire_sets" in raw else base.get("tire_sets", [])
    vehicle["tire_sets"] = [t for t in (_tire_set(x) for x in (sets or [])[:MAX_TIRE_SETS] if isinstance(x, dict)) if t]
    return vehicle


# ---------------------------- Manager ----------------------------
class GarageManager:
    """Hält alle Fahrzeuge und kümmert sich um Kilometerstand, Prognose und Erinnerungen."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store = Store(hass, STORAGE_VERSION, DOMAIN)
        self.vehicles: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []
        self._unsub_entities = None
        self._structure: tuple | None = None
        self.inbox_lock = asyncio.Lock()

    # ---------- Einstellungen ----------
    def _opt(self, key: str, default: Any) -> Any:
        return self.entry.options.get(key, default)

    @property
    def language(self) -> str:
        return resolve_language(self.hass, self._opt(CONF_LANGUAGE, DEFAULT_LANGUAGE))

    @property
    def lead_days(self) -> int:
        return int(self._opt(CONF_LEAD_DAYS, DEFAULT_LEAD_DAYS))

    @property
    def lead_km(self) -> int:
        return int(self._opt(CONF_LEAD_KM, DEFAULT_LEAD_KM))

    @property
    def overdue_repeat(self) -> int:
        return int(self._opt(CONF_OVERDUE_REPEAT, DEFAULT_OVERDUE_REPEAT))

    @property
    def reminder_time(self):
        raw = self._opt(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME)
        return dt_util.parse_time(raw) or dt_util.parse_time(DEFAULT_REMINDER_TIME)

    @property
    def tire_max_age(self) -> int:
        return int(self._opt(CONF_TIRE_MAX_AGE, DEFAULT_TIRE_MAX_AGE))

    @property
    def winter_md(self) -> tuple[int, int]:
        return parse_md(self._opt(CONF_WINTER_FROM, DEFAULT_WINTER_FROM), DEFAULT_WINTER_FROM)

    @property
    def summer_md(self) -> tuple[int, int]:
        return parse_md(self._opt(CONF_SUMMER_FROM, DEFAULT_SUMMER_FROM), DEFAULT_SUMMER_FROM)

    def settings_view(self) -> dict[str, Any]:
        """Alle Einstellungen für die Karte (mit Standardwerten)."""
        reminder = self.reminder_time
        design = self._opt(CONF_CARD_DESIGN, DEFAULT_CARD_DESIGN)
        if design not in CARD_DESIGNS:
            design = DEFAULT_CARD_DESIGN
        return {
            "language": self._opt(CONF_LANGUAGE, DEFAULT_LANGUAGE),
            "lead_days": self.lead_days,
            "lead_km": self.lead_km,
            "reminder_time": f"{reminder.hour:02d}:{reminder.minute:02d}",
            "overdue_repeat_days": self.overdue_repeat,
            "tire_max_age_years": self.tire_max_age,
            "sort_by_due": bool(self._opt(CONF_SORT_DUE, DEFAULT_SORT_DUE)),
            "card_design": design,
            "show_fuel": bool(self._opt(CONF_SHOW_FUEL, DEFAULT_SHOW_FUEL)),
            "receipt_ai": str(self._opt(CONF_RECEIPT_AI, "") or ""),
            "winter_from": f"{self.winter_md[0]:02d}-{self.winter_md[1]:02d}",
            "summer_from": f"{self.summer_md[0]:02d}-{self.summer_md[1]:02d}",
            "notify": dict(self._opt(CONF_NOTIFY, {})),
        }

    def save_settings(self, data: dict[str, Any]) -> str | None:
        """Prüft und speichert Einstellungen. Gibt None zurück oder einen Fehlercode."""
        options = dict(self.entry.options)

        if "language" in data:
            if data["language"] not in ("auto", "de", "en"):
                return "invalid_language"
            options[CONF_LANGUAGE] = data["language"]

        for key, option, low, high in (
            ("lead_days", CONF_LEAD_DAYS, 1, 365),
            ("lead_km", CONF_LEAD_KM, 0, 20000),
            ("overdue_repeat_days", CONF_OVERDUE_REPEAT, 0, 90),
            ("tire_max_age_years", CONF_TIRE_MAX_AGE, 1, 15),
        ):
            if key in data:
                try:
                    number = int(float(data[key]))
                except (TypeError, ValueError):
                    return f"invalid_{key}"
                if not low <= number <= high:
                    return f"invalid_{key}"
                options[option] = number

        if "sort_by_due" in data:
            if not isinstance(data["sort_by_due"], bool):
                return "invalid_sort_by_due"
            options[CONF_SORT_DUE] = data["sort_by_due"]

        if "card_design" in data:
            if data["card_design"] not in CARD_DESIGNS:
                return "invalid_card_design"
            options[CONF_CARD_DESIGN] = data["card_design"]

        if "show_fuel" in data:
            if not isinstance(data["show_fuel"], bool):
                return "invalid_show_fuel"
            options[CONF_SHOW_FUEL] = data["show_fuel"]

        if "receipt_ai" in data:
            entity = str(data["receipt_ai"] or "").strip()
            if entity and not entity.startswith("ai_task."):
                return "invalid_receipt_ai"
            options[CONF_RECEIPT_AI] = entity

        if "reminder_time" in data:
            parsed = dt_util.parse_time(str(data["reminder_time"]))
            if parsed is None:
                return "invalid_reminder_time"
            options[CONF_REMINDER_TIME] = f"{parsed.hour:02d}:{parsed.minute:02d}:00"

        for key, option in (("winter_from", CONF_WINTER_FROM), ("summer_from", CONF_SUMMER_FROM)):
            if key in data:
                if not valid_md(data[key]):
                    return f"invalid_{key}"
                month, day = str(data[key]).strip().split("-")
                options[option] = f"{int(month):02d}-{int(day):02d}"

        if "notify" in data:
            known_persons = {s.entity_id for s in self.hass.states.async_all("person")}
            notify: dict[str, str] = {}
            for person_id, service in (data["notify"] or {}).items():
                service = str(service or "").strip()
                if service and service != "none" and (person_id in known_persons or person_id in self._opt(CONF_NOTIFY, {})):
                    notify[person_id] = service if service.startswith("notify.") else f"notify.{service}"
            options[CONF_NOTIFY] = notify

        self.hass.config_entries.async_update_entry(self.entry, options=options)
        return None

    def person_name(self, person_id: str) -> str:
        state = self.hass.states.get(person_id)
        return state.name if state else person_id

    # ---------- Laden / Speichern ----------
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.vehicles = {}
        for raw in data.get("vehicles", []):
            if isinstance(raw, dict):
                vehicle = normalize(raw, raw)
                vehicle["notified"] = dict(raw.get("notified") or {})
                if vehicle["name"]:
                    self.vehicles[vehicle["id"]] = vehicle
        self.history = []
        for raw in data.get("history", []):
            entry = history_entry(raw, raw) if isinstance(raw, dict) else None
            if entry and entry["vehicle"] in self.vehicles:  # Historie gelöschter Fahrzeuge fällt weg
                self.history.append(entry)
        self._trim_history()
        self._structure = self._structure_sig()

    def _data_to_save(self) -> dict[str, Any]:
        return {"vehicles": list(self.vehicles.values()), "history": self.history}

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data_to_save, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)
        signature = self._structure_sig()
        if signature != self._structure:  # neue/umbenannte Fahrzeuge brauchen neue Entitäten
            self._structure = signature
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    @callback
    def async_signal(self) -> None:
        """Karte und Sensoren neu zeichnen lassen (z. B. nach geänderten Einstellungen)."""
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def async_flush(self) -> None:
        await self._store.async_save(self._data_to_save())

    def _structure_sig(self) -> tuple:
        return tuple(
            sorted(
                (v["id"], v["name"], v["plate"], bool(v["insurance"]["enabled"] and v["insurance"]["limit_km"]),
                 v["fuel"]["enabled"])
                for v in self.vehicles.values()
            )
        )

    # ---------- Kilometerstand ----------
    @staticmethod
    def entity_writable(vehicle: dict[str, Any]) -> bool:
        entity = vehicle["odometer_entity"]
        return not entity or entity.startswith("input_number.")

    def _apply_odometer(self, vehicle: dict[str, Any], km: float, today: date | None = None) -> bool:
        km = round(km)
        if km < 0 or vehicle["odometer"] == km:
            return False
        vehicle["odometer"] = km
        log_km(vehicle["odo_log"], today or dt_util.now().date(), km)
        return True

    async def async_set_odometer(self, vehicle_id: str, km: float) -> bool:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None or km is None or km < 0:
            return False
        if self._apply_odometer(vehicle, km):
            self._changed()
        entity = vehicle["odometer_entity"]
        if entity.startswith("input_number."):
            try:
                await self.hass.services.async_call(
                    "input_number", "set_value", {"entity_id": entity, "value": round(km)}, blocking=True
                )
            except Exception:  # noqa: BLE001
                _LOGGER.warning("Kilometerstand konnte nicht in %s geschrieben werden", entity, exc_info=True)
        return True

    @callback
    def _on_entity_change(self, event: Event) -> None:
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        try:
            km = float(new_state.state)
        except (TypeError, ValueError):
            return
        changed = False
        for vehicle in self.vehicles.values():
            if vehicle["odometer_entity"] == event.data["entity_id"]:
                changed |= self._apply_odometer(vehicle, km)
        if changed:
            self._changed()

    @callback
    def retrack(self) -> None:
        """Auf die Kilometer-Helfer der Fahrzeuge hören (z. B. input_number.kilometerstand_…)."""
        if self._unsub_entities:
            self._unsub_entities()
            self._unsub_entities = None
        entities = sorted({v["odometer_entity"] for v in self.vehicles.values() if v["odometer_entity"]})
        if entities:
            self._unsub_entities = async_track_state_change_event(self.hass, entities, self._on_entity_change)

    @callback
    def sync_entities(self) -> bool:
        """Aktuelle Werte der Kilometer-Helfer übernehmen (beim Start und nach Änderungen)."""
        changed = False
        for vehicle in self.vehicles.values():
            state = self.hass.states.get(vehicle["odometer_entity"]) if vehicle["odometer_entity"] else None
            if state is not None:
                try:
                    changed |= self._apply_odometer(vehicle, float(state.state))
                except ValueError:
                    pass
        return changed

    @callback
    def async_stop(self) -> None:
        if self._unsub_entities:
            self._unsub_entities()
            self._unsub_entities = None

    # ---------- Fahrzeuge ----------
    def find_vehicle(self, value: Any) -> dict[str, Any] | None:
        """Fahrzeug per ID, Name oder Kennzeichen finden."""
        text = str(value or "").strip().casefold()
        if not text:
            return None
        for vehicle in self.vehicles.values():
            if text in (vehicle["id"].casefold(), vehicle["name"].casefold(), vehicle["plate"].casefold()):
                return vehicle
        return None

    def save_vehicle(self, data: dict[str, Any], vehicle_id: str | None = None) -> str | None:
        existing = self.vehicles.get(vehicle_id) if vehicle_id else None
        if vehicle_id and existing is None:
            return None
        if existing is None and len(self.vehicles) >= MAX_VEHICLES:
            return None
        vehicle = normalize(data, existing)
        if not vehicle["name"]:
            return None
        if existing is not None:
            vehicle["id"] = existing["id"]
            vehicle["odo_log"] = existing["odo_log"]
            vehicle["fuel_log"] = existing["fuel_log"]
            vehicle["notified"] = existing["notified"]
        km = _num(data.get("odometer")) if "odometer" in data else None
        vehicle["odometer"] = existing["odometer"] if existing else None
        self.vehicles[vehicle["id"]] = vehicle
        if km is not None:
            self._apply_odometer(vehicle, km)
        self.sync_entities()
        self.retrack()
        self._changed()
        return vehicle["id"]

    def delete_vehicle(self, vehicle_id: str) -> bool:
        if self.vehicles.pop(vehicle_id, None) is None:
            return False
        self.history = [h for h in self.history if h["vehicle"] != vehicle_id]
        registry = dr.async_get(self.hass)
        device = registry.async_get_device(identifiers={(DOMAIN, f"{self.entry.entry_id}_{vehicle_id}")})
        if device:
            registry.async_remove_device(device.id)
        self.retrack()
        self._changed()
        return True

    # ---------- Auswertung ----------
    def vehicle_items(self, vehicle: dict[str, Any], today: date | None = None) -> list[dict[str, Any]]:
        today = today or dt_util.now().date()
        odo = vehicle["odometer"]
        avg = avg_km_per_day(vehicle["odo_log"], today, vehicle["est_year_km"])
        warn_days, warn_km = self.lead_days, self.lead_km
        items: list[dict[str, Any]] = []

        def add(item_id: str, kind: str, result: dict[str, Any], key: str, **extra: Any) -> None:
            items.append({"id": item_id, "kind": kind, "key": key, **result, **extra})

        tuv = vehicle["tuv"]
        if tuv["enabled"]:
            due = parse_date(tuv["due_date"])
            result = evaluate(due, None, odo, avg, today, warn_days, warn_km, tuv["interval_months"])
            add("tuv", "tuv", result, f"{tuv['due_date']}", due_date=tuv["due_date"], due_km=None)

        svc = vehicle["service"]
        if svc["enabled"]:
            due = parse_date(svc["due_date"])
            result = evaluate(due, svc["due_km"], odo, avg, today, warn_days, warn_km, svc["interval_months"], svc["interval_km"])
            add("service", "service", result, f"{svc['due_date']}|{svc['due_km']}", due_date=svc["due_date"], due_km=svc["due_km"])

        tires = vehicle["tires"]
        if tires["enabled"] and not tires["year_round"]:
            result = tires_due(tires["current"], today, self.winter_md, self.summer_md, min(warn_days, TIRE_LEAD_DAYS))
            result["summer_type"] = tires["summer_type"]
            add("tires", "tires", result, f"{result['due_date']}|{result['current']}|{tires['summer_type']}", due_km=None)

        if tires["year_round"]:
            mounted_season = "allseason"
        elif tires["current"] == "winter":
            mounted_season = "winter"
        else:
            mounted_season = tires["summer_type"]
        for tire_set in vehicle["tire_sets"]:
            if not tire_set["active"]:
                continue
            extra = {
                "name": tire_set["name"], "season": tire_set["season"], "size": tire_set["size"],
                "mounted": tires["enabled"] and tire_set["season"] == mounted_season,
            }
            made = parse_date(tire_set["made"])
            if made is None:
                result = {"status": "unset", "days_left": None, "km_left": None, "forecast_days": None,
                          "eta_days": None, "basis": None, "fraction": 1.0}
                add(f"tireage_{tire_set['id']}", "tire_age", result, "unset", made=None, **extra)
            else:
                max_age = tire_set["max_age"] or self.tire_max_age
                result = tire_age(made, max_age, today, TIRE_AGE_LEAD_DAYS)
                add(f"tireage_{tire_set['id']}", "tire_age", result, f"{tire_set['made']}|{max_age}", **extra)

        ins = vehicle["insurance"]
        if ins["enabled"]:
            if ins["track_change"]:
                due = insurance_change_due(ins, today)
                result = evaluate(due, None, odo, avg, today, warn_days, warn_km)
                add("ins_change", "ins_change", result, due.isoformat(), due_date=due.isoformat(), due_km=None)
            mileage = insurance_mileage(ins, odo, avg, today)
            if mileage is not None:
                add("ins_km", "ins_km", mileage, f"{mileage.get('start_date')}")
            if ins.get("start_pending") and ins.get("start_date"):
                add(
                    "ins_start", "ins_start",
                    {"status": "soon", "days_left": None, "km_left": None, "forecast_days": None,
                     "eta_days": 0, "basis": "km", "fraction": 0.0},
                    f"{ins['start_date']}", start_date=ins["start_date"], start_km=ins.get("start_km"),
                )

        for custom in vehicle["custom"]:
            due = parse_date(custom["due_date"])
            result = evaluate(due, custom["due_km"], odo, avg, today, warn_days, warn_km, custom["interval_months"], custom["interval_km"])
            add(custom["id"], "custom", result, f"{custom['due_date']}|{custom['due_km']}",
                name=custom["name"], due_date=custom["due_date"], due_km=custom["due_km"])
        return items

    def vehicle_view(self, vehicle: dict[str, Any], today: date | None = None) -> dict[str, Any]:
        today = today or dt_util.now().date()
        avg = avg_km_per_day(vehicle["odo_log"], today, vehicle["est_year_km"])
        items = self.vehicle_items(vehicle, today)
        attention = [i for i in items if i["status"] in ("overdue", "soon")]
        worst = min((i["status"] for i in items), key=lambda s: SEVERITY[s], default="ok")
        return {
            "id": vehicle["id"],
            "name": vehicle["name"],
            "plate": vehicle["plate"],
            "persons": vehicle["persons"],
            "odometer": vehicle["odometer"],
            "odometer_entity": vehicle["odometer_entity"],
            "odometer_writable": self.entity_writable(vehicle),
            "est_year_km": vehicle["est_year_km"],
            "avg_km_month": round(avg * 30.44) if avg else None,
            "costs": self.cost_parts(vehicle, today)[2],
            "items": items,
            "attention": len(attention),
            "worst": worst,
            "config": {
                k: vehicle[k] for k in ("tuv", "service", "tires", "insurance", "custom", "tire_sets")
            },
            "fuel": fuel_view(vehicle["fuel"]["enabled"], vehicle["fuel_log"], tank=vehicle["fuel"]["tank_liters"]),
        }

    def snapshot(self) -> dict[str, Any]:
        today = dt_util.now().date()
        return {
            "vehicles": [self.vehicle_view(v, today) for v in self.vehicles.values()],
            "language": self._opt(CONF_LANGUAGE, DEFAULT_LANGUAGE),
            "settings": self.settings_view(),
            "version": FRONTEND_VERSION,
            "currency": self.hass.config.currency,
        }

    def next_due(self, vehicle: dict[str, Any]) -> dict[str, Any] | None:
        """Wichtigste Fälligkeit: überfällige zuerst, dann die früheste."""
        items = [i for i in self.vehicle_items(vehicle) if i["status"] != "unset"]
        if not items:
            return None
        return min(items, key=lambda i: (SEVERITY[i["status"]], i.get("eta_days") if i.get("eta_days") is not None else 10**9))

    # ---------- Erledigt ----------
    async def async_complete(
        self,
        vehicle_id: str,
        item_id: str,
        done_date: date | None = None,
        km: float | None = None,
        next_date: date | None = None,
        next_km: float | None = None,
        note: str = "",
        cost: float | None = None,
    ) -> bool:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return False
        today = dt_util.now().date()
        done = done_date or today
        if km is not None and km >= 0:
            await self.async_set_odometer(vehicle_id, km)
        base_km = round(km) if km is not None else vehicle["odometer"]

        def renew(cfg: dict[str, Any], set_km: bool) -> None:
            months, interval_km = cfg.get("interval_months"), cfg.get("interval_km")
            # Ohne Vorgabe und ohne Intervall entfällt das Kriterium (z. B. Service nur nach Kilometern)
            if next_date is not None:
                cfg["due_date"] = next_date.isoformat()
            else:
                cfg["due_date"] = add_months(done, months).isoformat() if months else None
            if set_km:
                if next_km is not None:
                    cfg["due_km"] = round(next_km)
                elif interval_km and base_km is not None:
                    cfg["due_km"] = base_km + interval_km
                else:
                    cfg["due_km"] = None

        name = item_id
        if item_id == "tuv":
            renew(vehicle["tuv"], False)
            due = parse_date(vehicle["tuv"]["due_date"])
            if due:  # der TÜV gilt bis zum Ende des Monats
                vehicle["tuv"]["due_date"] = month_end(due).isoformat()
        elif item_id == "service":
            renew(vehicle["service"], True)
        elif item_id == "tires":
            current = vehicle["tires"]["current"]
            vehicle["tires"]["current"] = "winter" if current == "summer" else "summer"
        elif item_id.startswith("tireage_"):
            tire_set = next((t for t in vehicle["tire_sets"] if f"tireage_{t['id']}" == item_id), None)
            if tire_set is None or next_date is None:
                return False  # das Herstelldatum der neuen Reifen wird gebraucht
            tire_set["made"] = month_end(next_date).isoformat()
            tire_set["active"] = True
            name = tire_set["name"]
        elif item_id == "ins_change":
            vehicle["insurance"]["change_ack"] = insurance_change_due(vehicle["insurance"], today).isoformat()
        else:
            custom = next((c for c in vehicle["custom"] if c["id"] == item_id), None)
            if custom is None:
                return False
            name = custom["name"]
            renew(custom, True)
        vehicle["notified"].pop(item_id, None)
        self._append_history(
            {"vehicle": vehicle["id"], "item": item_id, "name": name, "km": base_km,
             "date": done.isoformat(), "cost": cost, "note": note}
        )
        self._changed()
        return True

    async def async_set_insurance_start(self, vehicle_id: str, km: float, note: str = "") -> bool:
        """Kilometerstand zum Beginn des Versicherungsjahres bestätigen (rechnet die Laufleistung neu)."""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None or not vehicle["insurance"]["enabled"]:
            return False
        ins = vehicle["insurance"]
        ins["start_km"] = round(km)
        ins["start_pending"] = False
        vehicle["notified"].pop("ins_start", None)
        vehicle["notified"].pop("ins_km", None)  # die Laufleistung wird neu bewertet
        self._append_history(
            {"vehicle": vehicle["id"], "item": "ins_start", "name": "ins_start", "km": round(km),
             "date": (ins.get("start_date") or dt_util.now().date().isoformat()), "note": note}
        )
        self._changed()
        return True

    # ---------- Historie und Kosten ----------
    def _trim_history(self) -> None:
        """Pro Fahrzeug nur die neuesten Einträge behalten."""
        counts: dict[str, int] = {}
        keep: list[dict[str, Any]] = []
        for entry in sorted(self.history, key=lambda h: (h["date"], h["at"]), reverse=True):
            counts[entry["vehicle"]] = counts.get(entry["vehicle"], 0) + 1
            if counts[entry["vehicle"]] <= HISTORY_PER_VEHICLE:
                keep.append(entry)
        keep.reverse()
        self.history = keep

    def _append_history(self, raw: dict[str, Any]) -> dict[str, Any] | None:
        entry = history_entry(raw)
        if entry is not None:
            self.history.append(entry)
            self._trim_history()
        return entry

    def vehicle_history(self, vehicle_id: str) -> list[dict[str, Any]]:
        """Einträge eines Fahrzeugs, neueste zuerst."""
        entries = [h for h in self.history if h["vehicle"] == vehicle_id]
        return sorted(entries, key=lambda h: (h["date"], h["at"]), reverse=True)

    def history_view(self, vehicle_id: str) -> dict[str, Any] | None:
        if vehicle_id not in self.vehicles:
            return None
        entries = self.vehicle_history(vehicle_id)
        maintenance, fuel, total = self.cost_parts(self.vehicles[vehicle_id], dt_util.now().date())
        return {
            "entries": entries,
            # Wartung allein
            "costs": maintenance,
            # Tanken und Gesamt nur, wenn das Tankbuch an ist
            "fuel_costs": fuel,
            "all_costs": total if fuel else None,
            "currency": self.hass.config.currency,
        }

    def cost_parts(self, vehicle: dict[str, Any], today: date) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any]]:
        """Kosten aus der Historie (Wartung), aus dem Tankbuch (nur wenn an) und beides zusammen."""
        maintenance = cost_summary(self.vehicle_history(vehicle["id"]), today)
        if not vehicle["fuel"]["enabled"]:
            return maintenance, None, maintenance
        fuel = cost_summary([{"date": e["date"], "cost": e["price"]} for e in vehicle["fuel_log"]], today)
        return maintenance, fuel, merge_cost_summaries(maintenance, fuel)

    def costs_this_year(self, vehicle_id: str) -> float:
        """Kosten im laufenden Jahr, mit Tanken, wenn das Tankbuch an ist."""
        return self.cost_parts(self.vehicles[vehicle_id], dt_util.now().date())[2]["year"]

    def add_history(self, vehicle_id: str, data: dict[str, Any]) -> str | None:
        """Freier Eintrag (z. B. Reparatur oder Reifenkauf ohne Fälligkeit)."""
        if vehicle_id not in self.vehicles:
            return None
        raw = {k: data.get(k) for k in ("name", "date", "km", "cost", "note")}
        entry = self._append_history({**raw, "vehicle": vehicle_id, "item": "manual"})
        if entry is None:
            return None
        self._changed()
        return entry["id"]

    def update_history(self, entry_id: str, data: dict[str, Any]) -> bool:
        index = next((i for i, h in enumerate(self.history) if h["id"] == entry_id), None)
        if index is None:
            return False
        raw = {k: data[k] for k in ("name", "date", "km", "cost", "note") if k in data}
        entry = history_entry(raw, self.history[index])
        if entry is None:
            return False
        self.history[index] = entry
        self._changed()
        return True

    def delete_history(self, entry_id: str) -> bool:
        before = len(self.history)
        self.history = [h for h in self.history if h["id"] != entry_id]
        if len(self.history) == before:
            return False
        self._changed()
        return True

    @property
    def receipt_ai_entity(self) -> str:
        return str(self._opt(CONF_RECEIPT_AI, "") or "")

    # ---------- Tankbuch ----------
    async def async_save_fuel(
        self, vehicle_id: str, data: dict[str, Any], entry_id: str | None = None
    ) -> dict[str, Any] | None:
        """Tankstopp anlegen oder ändern. Ein höherer Kilometerstand wird auch als aktueller Stand übernommen."""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return None
        log = vehicle["fuel_log"]
        if entry_id is not None and not any(e["id"] == entry_id for e in log):
            return None
        given = {k: v for k, v in data.items() if v not in (None, "")}
        entry = fuel_entry({"date": dt_util.now().date().isoformat(), **given}, entry_id)
        if entry is None:
            return None
        warnings = fuel_warnings(log, entry, vehicle["fuel"]["tank_liters"])
        log = [e for e in log if e["id"] != entry["id"]] + [entry]
        vehicle["fuel_log"] = sort_log(log)[-FUEL_MAX:]
        odometer = vehicle["odometer"]
        if odometer is None or entry["km"] > odometer:
            await self.async_set_odometer(vehicle_id, entry["km"])  # Nachträge mit kleinerem Stand ändern nichts
        self._changed()
        return {**entry, "warnings": warnings}

    def delete_fuel(self, vehicle_id: str, entry_id: str) -> bool:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None or not any(e["id"] == entry_id for e in vehicle["fuel_log"]):
            return False
        vehicle["fuel_log"] = [e for e in vehicle["fuel_log"] if e["id"] != entry_id]
        self._changed()
        return True

    def fuel_summary(self, vehicle: dict[str, Any]) -> dict[str, Any]:
        return fuel_view(vehicle["fuel"]["enabled"], vehicle["fuel_log"], recent=1, tank=vehicle["fuel"]["tank_liters"])

    # ---------- Benachrichtigungen ----------
    async def _async_notify(self, vehicle: dict[str, Any], item: dict[str, Any], kind: str) -> None:
        lang = self.language
        title, text = build_notification(lang, vehicle["name"], item, kind)
        self.hass.bus.async_fire(
            EVENT_REMINDER,
            {
                "vehicle_id": vehicle["id"], "vehicle": vehicle["name"], "item": item["id"],
                "kind": kind, "title": title, "message": text,
                "days_left": item.get("days_left"), "km_left": item.get("km_left"),
            },
        )
        targets: dict[str, str] = self._opt(CONF_NOTIFY, {})
        for person_id in vehicle["persons"]:
            service = (targets.get(person_id) or "").removeprefix("notify.")
            if not service:
                continue
            data: dict[str, Any] = {"tag": f"{DOMAIN}_{vehicle['id']}_{item['id']}"}
            if service.startswith("mobile_app_"):
                data.update(
                    {
                        "group": DOMAIN,
                        "channel": "Garage",
                        "color": "#E5233B" if kind == "overdue" else "#BA7517",
                        "notification_icon": "mdi:car-wrench",
                        "push": {"thread-id": DOMAIN},
                    }
                )
            try:
                await self.hass.services.async_call(
                    "notify", service, {"title": title, "message": text, "data": data}, blocking=True
                )
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Benachrichtigung an %s (%s) fehlgeschlagen", person_id, service)

    async def async_maintenance(self, _now: datetime | None = None) -> None:
        now = dt_util.now()
        today = now.date()
        changed = self.sync_entities()
        ready = now.time() >= self.reminder_time

        for vehicle in list(self.vehicles.values()):
            if roll_insurance_year(vehicle["insurance"], vehicle["odo_log"], vehicle["odometer"], today):
                changed = True
            for item in self.vehicle_items(vehicle, today):
                state: dict[str, Any] = vehicle["notified"].get(item["id"], {})
                status = item["status"]
                if status in ("ok", "unset"):
                    if state:  # Zyklus abgeschlossen: beim nächsten Mal wieder erinnern
                        vehicle["notified"].pop(item["id"], None)
                        changed = True
                    continue
                if not ready:
                    continue
                if status == "soon" and state.get("soon") != item["key"]:
                    await self._async_notify(vehicle, item, "soon")
                    state["soon"] = item["key"]
                    vehicle["notified"][item["id"]] = state
                    changed = True
                elif status == "overdue":
                    last = parse_date(state.get("overdue"))
                    repeat = self.overdue_repeat
                    if last is None or (repeat > 0 and (today - last).days >= repeat):
                        await self._async_notify(vehicle, item, "overdue")
                        state["overdue"] = today.isoformat()
                        vehicle["notified"][item["id"]] = state
                        changed = True
        if changed:
            self._changed()
        else:
            async_dispatcher_send(self.hass, SIGNAL_UPDATED)  # Tage/Prognosen in offenen Karten auffrischen

    def item_title(self, item: dict[str, Any]) -> str:
        return item_label(self.language, item)
