"""Garage – Fahrzeuge mit TÜV, Service, Reifenwechsel, Versicherung und Erinnerungen."""
from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import voluptuous as vol
from aiohttp import web

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import CARD_URL, DOMAIN, FRONTEND_VERSION, LOADER_URL, PLATFORMS, SIGNAL_UPDATED, TEXTS_URL
from .manager import GarageManager

DATE = vol.Any(None, "", cv.string)
NUMBER = vol.Any(None, "", vol.Coerce(float))
COST = vol.Any(None, "", vol.All(vol.Coerce(float), vol.Range(min=0, max=1_000_000)))
NOTE = vol.All(cv.string, vol.Length(max=200))


def _file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()[:8]


class CardLoaderView(HomeAssistantView):
    """Winziges Skript mit fester Adresse, das immer die aktuelle Karte lädt.

    Home Assistant merkt sich im Browser die Startseite samt der darin eingetragenen Skript-Adressen.
    Stünde dort die Karte mit Versionsnummer, käme nach einem Update erst einmal wieder die alte.
    """

    url = LOADER_URL
    name = "api:garage:card"
    requires_auth = False  # Skripte lädt der Browser ohne Anmeldung (wie die Karte selbst)

    def __init__(self, card_url: str) -> None:
        self._body = f'import "{card_url}";\n'

    async def get(self, request: web.Request) -> web.Response:
        return web.Response(text=self._body, content_type="text/javascript", headers={"Cache-Control": "no-store"})


def _manager(hass: HomeAssistant) -> GarageManager:
    mgr = hass.data.get(DOMAIN)
    if mgr is None:
        raise ServiceValidationError("Garage ist nicht eingerichtet.")
    return mgr


def _opt_number(value):
    return None if value in (None, "") else float(value)


# ---------------------------- WebSocket-API für die Karte ----------------------------
@websocket_api.websocket_command({vol.Required("type"): "garage/version"})
@callback
def ws_version(hass, connection, msg):
    """Damit erkennt eine offene Seite nach einem Neustart, dass es eine neue Karte gibt."""
    connection.send_result(msg["id"], {"version": FRONTEND_VERSION})


@websocket_api.websocket_command({vol.Required("type"): "garage/subscribe"})
@callback
def ws_subscribe(hass, connection, msg):
    @callback
    def forward():
        mgr = hass.data.get(DOMAIN)
        if mgr is not None:
            connection.send_message(websocket_api.event_message(msg["id"], mgr.snapshot()))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATED, forward)
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/save_vehicle",
        vol.Optional("vehicle_id"): cv.string,
        vol.Required("vehicle"): dict,
    }
)
@callback
def ws_save_vehicle(hass, connection, msg):
    vehicle_id = _manager(hass).save_vehicle(msg["vehicle"], msg.get("vehicle_id"))
    if vehicle_id:
        connection.send_result(msg["id"], {"id": vehicle_id})
    else:
        connection.send_error(msg["id"], "invalid", "Fahrzeug konnte nicht gespeichert werden (Name fehlt?)")


@websocket_api.websocket_command(
    {vol.Required("type"): "garage/delete_vehicle", vol.Required("vehicle_id"): cv.string}
)
@callback
def ws_delete_vehicle(hass, connection, msg):
    if _manager(hass).delete_vehicle(msg["vehicle_id"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Vehicle not found")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/save_settings",
        vol.Required("settings"): dict,
    }
)
@callback
def ws_save_settings(hass, connection, msg):
    error = _manager(hass).save_settings(msg["settings"])
    if error is None:
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], error, f"Invalid setting: {error}")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/set_odometer",
        vol.Required("vehicle_id"): cv.string,
        vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
    }
)
@websocket_api.async_response
async def ws_set_odometer(hass, connection, msg):
    if await _manager(hass).async_set_odometer(msg["vehicle_id"], msg["km"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Vehicle not found")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/set_insurance_start",
        vol.Required("vehicle_id"): cv.string,
        vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
    }
)
@websocket_api.async_response
async def ws_set_insurance_start(hass, connection, msg):
    if await _manager(hass).async_set_insurance_start(msg["vehicle_id"], msg["km"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Vehicle not found or insurance not enabled")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/complete",
        vol.Required("vehicle_id"): cv.string,
        vol.Required("item_id"): cv.string,
        vol.Optional("date"): DATE,
        vol.Optional("km"): NUMBER,
        vol.Optional("next_date"): DATE,
        vol.Optional("next_km"): NUMBER,
        vol.Optional("cost"): COST,
        vol.Optional("note", default=""): NOTE,
    }
)
@websocket_api.async_response
async def ws_complete(hass, connection, msg):
    from .logic import parse_date, parse_month_end

    ok = await _manager(hass).async_complete(
        msg["vehicle_id"],
        msg["item_id"],
        parse_date(msg.get("date")),
        _opt_number(msg.get("km")),
        parse_month_end(msg.get("next_date"))
        if msg["item_id"] == "tuv" or msg["item_id"].startswith("tireage_")
        else parse_date(msg.get("next_date")),
        _opt_number(msg.get("next_km")),
        msg["note"],
        _opt_number(msg.get("cost")),
    )
    if ok:
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Vehicle or item not found")


FUEL_FIELDS = {
    vol.Optional("date"): DATE,
    vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
    vol.Required("liters"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=1000)),
    vol.Optional("price"): vol.Any(None, "", vol.All(vol.Coerce(float), vol.Range(min=0, max=100_000))),
    vol.Optional("full", default=True): cv.boolean,
    vol.Optional("missed", default=False): cv.boolean,
    vol.Optional("note", default=""): vol.All(cv.string, vol.Length(max=200)),
}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/save_fuel",
        vol.Required("vehicle_id"): cv.string,
        vol.Optional("entry_id"): cv.string,
        **FUEL_FIELDS,
    }
)
@websocket_api.async_response
async def ws_save_fuel(hass, connection, msg):
    data = {k: msg.get(k) for k in ("date", "km", "liters", "price", "full", "missed", "note")}
    entry = await _manager(hass).async_save_fuel(msg["vehicle_id"], data, msg.get("entry_id"))
    if entry:
        connection.send_result(msg["id"], entry)
    else:
        connection.send_error(msg["id"], "invalid", "Vehicle or fuel entry not found, or invalid values")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/parse_receipt",
        vol.Required("filename"): vol.All(cv.string, vol.Length(max=200)),
        vol.Required("data"): cv.string,  # PDF als Base64
    }
)
@websocket_api.async_response
async def ws_parse_receipt(hass, connection, msg):
    """Beleg lesen und die gefundenen Werte zurückgeben. Gespeichert wird nichts, die Karte füllt nur das Formular."""
    import base64

    from .receipt import ai_extract, read_receipt

    try:
        raw = base64.b64decode(msg["data"], validate=True)
        result = await hass.async_add_executor_job(read_receipt, raw, msg["filename"])
    except Exception:  # noqa: BLE001  (kein Beleg, defekte Datei, zu groß)
        connection.send_error(msg["id"], "invalid_receipt", "Not a readable receipt")
        return
    images = result.pop("images", [])
    entity = _manager(hass).receipt_ai_entity
    if images and entity:  # Bild-Beleg ohne Texterkennung: die KI des Nutzers fragen (nur wenn eingeschaltet)
        found = await ai_extract(hass, entity, images)
        if found:
            result.update({k: v for k, v in found.items() if k not in result or k in ("liters", "price")})
            result["source"] = "ai"
        else:
            result["ai_failed"] = True
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/delete_fuel",
        vol.Required("vehicle_id"): cv.string,
        vol.Required("entry_id"): cv.string,
    }
)
@callback
def ws_delete_fuel(hass, connection, msg):
    if _manager(hass).delete_fuel(msg["vehicle_id"], msg["entry_id"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Vehicle or fuel entry not found")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "garage/export_csv",
        vol.Required("vehicle_id"): cv.string,
        vol.Required("kind"): vol.In(["fuel", "history"]),
    }
)
@callback
def ws_export_csv(hass, connection, msg):
    """Tankbuch oder Verlauf eines Fahrzeugs als CSV-Text; die Karte lädt ihn als Datei herunter."""
    from .export import fuel_csv, history_csv

    mgr = _manager(hass)
    vehicle = mgr.vehicles.get(msg["vehicle_id"])
    if vehicle is None:
        connection.send_error(msg["id"], "not_found", "Vehicle not found")
        return
    german = hass.config.language.lower().startswith("de")
    if msg["kind"] == "fuel":
        text = fuel_csv(vehicle["fuel_log"], german)
    else:
        text = history_csv(mgr.vehicle_history(msg["vehicle_id"]), german)
    slug = "".join(c if c.isalnum() else "_" for c in str(vehicle["name"])).strip("_") or "vehicle"
    name = ("tankbuch" if german else "fuel-log") if msg["kind"] == "fuel" else ("verlauf" if german else "history")
    connection.send_result(msg["id"], {"filename": f"garage-{slug}-{name}.csv", "csv": text})


HISTORY_FIELDS = {
    vol.Optional("name"): vol.All(cv.string, vol.Length(max=60)),
    vol.Optional("date"): DATE,
    vol.Optional("km"): vol.Any(None, "", vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000))),
    vol.Optional("cost"): COST,
    vol.Optional("note"): vol.Any(None, NOTE),
}


@websocket_api.websocket_command({vol.Required("type"): "garage/history", vol.Required("vehicle_id"): cv.string})
@callback
def ws_history(hass, connection, msg):
    view = _manager(hass).history_view(msg["vehicle_id"])
    if view is None:
        connection.send_error(msg["id"], "not_found", "Vehicle not found")
    else:
        connection.send_result(msg["id"], view)


@websocket_api.websocket_command(
    {vol.Required("type"): "garage/add_history", vol.Required("vehicle_id"): cv.string, **HISTORY_FIELDS}
)
@callback
def ws_add_history(hass, connection, msg):
    entry_id = _manager(hass).add_history(msg["vehicle_id"], msg)
    if entry_id:
        connection.send_result(msg["id"], {"id": entry_id})
    else:
        connection.send_error(msg["id"], "invalid", "Entry needs a vehicle, a name and a date")


@websocket_api.websocket_command(
    {vol.Required("type"): "garage/update_history", vol.Required("entry_id"): cv.string, **HISTORY_FIELDS}
)
@callback
def ws_update_history(hass, connection, msg):
    data = {k: v for k, v in msg.items() if k not in ("type", "id", "entry_id")}
    if _manager(hass).update_history(msg["entry_id"], data):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "invalid", "Entry not found or invalid")


@websocket_api.websocket_command({vol.Required("type"): "garage/delete_history", vol.Required("entry_id"): cv.string})
@callback
def ws_delete_history(hass, connection, msg):
    if _manager(hass).delete_history(msg["entry_id"]):
        connection.send_result(msg["id"])
    else:
        connection.send_error(msg["id"], "not_found", "Entry not found")


# ---------------------------- Einrichtung ----------------------------
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte ausliefern, WebSocket-Befehle und Dienste registrieren (einmalig)."""
    card_file = Path(__file__).parent / "frontend" / "garage-card.js"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(CARD_URL, str(card_file), False),
            StaticPathConfig(TEXTS_URL, str(card_file.parent / "translations"), False),
        ]
    )
    # Die Karte wird automatisch in jedes Dashboard geladen. Eingetragen wird nur der Lader; er verweist auf die
    # Karte mit Datei-Hash, also nach jeder Änderung auf die neue Datei.
    digest = await hass.async_add_executor_job(_file_hash, card_file)
    hass.http.register_view(CardLoaderView(f"{CARD_URL}?v={FRONTEND_VERSION}-{digest}"))
    add_extra_js_url(hass, LOADER_URL)

    for command in (
        ws_version, ws_subscribe, ws_save_vehicle, ws_delete_vehicle, ws_save_settings, ws_set_odometer,
        ws_set_insurance_start, ws_complete, ws_history, ws_add_history, ws_update_history, ws_delete_history,
        ws_save_fuel, ws_delete_fuel, ws_parse_receipt, ws_export_csv,
    ):
        websocket_api.async_register_command(hass, command)

    def find(call: ServiceCall) -> dict:
        vehicle = _manager(hass).find_vehicle(call.data["vehicle"])
        if vehicle is None:
            raise ServiceValidationError(f"Fahrzeug „{call.data['vehicle']}“ nicht gefunden (Name, Kennzeichen oder ID).")
        return vehicle

    async def handle_set_odometer(call: ServiceCall) -> None:
        await _manager(hass).async_set_odometer(find(call)["id"], call.data["km"])

    async def handle_complete(call: ServiceCall) -> None:
        vehicle = find(call)
        item = call.data["item"].strip()
        wanted = item.casefold()
        aliases = {"tüv": "tuv", "tuv": "tuv", "service": "service", "reifen": "tires", "tires": "tires",
                   "versicherung": "ins_change", "insurance": "ins_change", "ins_change": "ins_change"}
        item_id = aliases.get(wanted)
        if item_id is None:
            item_id = next(
                (c["id"] for c in vehicle["custom"] if wanted in (c["id"].casefold(), c["name"].casefold())), None
            )
        if item_id is None:
            item_id = next(
                (f"tireage_{t['id']}" for t in vehicle["tire_sets"] if wanted in (t["id"].casefold(), t["name"].casefold())),
                None,
            )
        if item_id and item_id.startswith("tireage_") and call.data.get("next_date") is None:
            raise ServiceValidationError("Für neue Reifen wird das Herstelldatum als next_date gebraucht.")
        if item_id is None:
            raise ServiceValidationError(f"Fälligkeit „{item}“ nicht gefunden.")
        ok = await _manager(hass).async_complete(
            vehicle["id"],
            item_id,
            call.data.get("date"),
            call.data.get("km"),
            call.data.get("next_date"),
            call.data.get("next_km"),
            call.data.get("note", ""),
            call.data.get("cost"),
        )
        if not ok:
            raise ServiceValidationError("Konnte nicht als erledigt markiert werden.")

    hass.services.async_register(
        DOMAIN,
        "set_odometer",
        handle_set_odometer,
        schema=vol.Schema(
            {
                vol.Required("vehicle"): cv.string,
                vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
            }
        ),
    )
    async def handle_set_insurance_start(call: ServiceCall) -> None:
        vehicle = find(call)
        if not await _manager(hass).async_set_insurance_start(vehicle["id"], call.data["km"]):
            raise ServiceValidationError(f"Für „{vehicle['name']}“ ist keine Versicherung eingerichtet.")

    hass.services.async_register(
        DOMAIN,
        "set_insurance_start",
        handle_set_insurance_start,
        schema=vol.Schema(
            {
                vol.Required("vehicle"): cv.string,
                vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "complete_item",
        handle_complete,
        schema=vol.Schema(
            {
                vol.Required("vehicle"): cv.string,
                vol.Required("item"): cv.string,
                vol.Optional("date"): cv.date,
                vol.Optional("km"): vol.All(vol.Coerce(float), vol.Range(min=0)),
                vol.Optional("next_date"): cv.date,
                vol.Optional("next_km"): vol.All(vol.Coerce(float), vol.Range(min=0)),
                vol.Optional("cost"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1_000_000)),
                vol.Optional("note", default=""): NOTE,
            }
        ),
    )

    async def handle_add_fuel(call: ServiceCall) -> None:
        vehicle = find(call)
        data = {k: call.data.get(k) for k in ("date", "km", "liters", "price", "full", "missed", "note")}
        if data["date"] is not None:
            data["date"] = data["date"].isoformat()
        if not await _manager(hass).async_save_fuel(vehicle["id"], data):
            raise ServiceValidationError("Tankstopp konnte nicht eingetragen werden.")

    hass.services.async_register(
        DOMAIN,
        "add_fuel",
        handle_add_fuel,
        schema=vol.Schema(
            {
                vol.Required("vehicle"): cv.string,
                vol.Optional("date"): cv.date,
                vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10_000_000)),
                vol.Required("liters"): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=1000)),
                vol.Optional("price"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100_000)),
                vol.Optional("full", default=True): cv.boolean,
                vol.Optional("missed", default=False): cv.boolean,
                vol.Optional("note", default=""): vol.All(cv.string, vol.Length(max=200)),
            }
        ),
    )

    async def handle_import_receipt(call: ServiceCall) -> None:
        import base64

        from .inbox import async_import_bytes, async_import_file

        vehicle = find(call)
        if (call.data.get("file") is None) == (call.data.get("data") is None):
            raise ServiceValidationError("Gib entweder `file` (Pfad) oder `data` (Base64) an, nicht beides.")
        if call.data.get("data") is not None:
            try:
                raw = base64.b64decode("".join(call.data["data"].split()), validate=True)  # Zeilenumbrüche stören nicht
            except ValueError as err:  # binascii.Error ist ein ValueError
                raise ServiceValidationError("`data` ist kein gültiges Base64.") from err
            async with _manager(hass).inbox_lock:
                outcome = await async_import_bytes(
                    hass, _manager(hass), vehicle, raw, call.data.get("filename") or "receipt.pdf"
                )
            if outcome == "failed":
                raise ServiceValidationError("Der Beleg konnte nicht eingetragen werden (Details in der HA-Benachrichtigung).")
            return
        path = Path(call.data["file"])
        if not hass.config.is_allowed_path(str(path)):
            raise ServiceValidationError(
                f"Der Pfad {path} ist nicht erlaubt. Lege die Datei unter /config ab oder erlaube den Ordner mit allowlist_external_dirs."
            )
        if not await hass.async_add_executor_job(path.is_file):
            raise ServiceValidationError(f"Die Datei {path} gibt es nicht.")
        async with _manager(hass).inbox_lock:
            outcome = await async_import_file(hass, _manager(hass), vehicle, path, move=False)
        if outcome == "failed":
            raise ServiceValidationError("Der Beleg konnte nicht eingetragen werden (Details in der HA-Benachrichtigung).")

    async def handle_scan_receipts(call: ServiceCall) -> None:
        from .inbox import async_scan

        await async_scan(hass, _manager(hass))

    hass.services.async_register(
        DOMAIN,
        "import_receipt",
        handle_import_receipt,
        schema=vol.Schema(
            {
                vol.Required("vehicle"): cv.string,
                vol.Optional("file"): cv.string,
                vol.Optional("data"): cv.string,
                vol.Optional("filename"): vol.All(cv.string, vol.Length(max=200)),
            }
        ),
    )
    hass.services.async_register(DOMAIN, "scan_receipts", handle_scan_receipts, schema=vol.Schema({}))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mgr = GarageManager(hass, entry)
    await mgr.async_load()
    hass.data[DOMAIN] = mgr

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    mgr.retrack()
    entry.async_on_unload(mgr.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(async_track_time_interval(hass, mgr.async_maintenance, timedelta(minutes=15)))
    await mgr.async_maintenance()  # übernimmt auch die aktuellen Werte der Kilometer-Helfer

    from .inbox import async_scan

    async def scan(_now=None) -> None:
        await async_scan(hass, mgr)

    entry.async_on_unload(async_track_time_interval(hass, scan, timedelta(minutes=5)))
    hass.async_create_background_task(scan(), "garage_receipt_scan")  # Ordner gleich nach dem Start anlegen und prüfen
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Einstellungen werden live gelesen, ein Neuladen ist nicht nötig."""
    mgr = hass.data.get(DOMAIN)
    if mgr is not None:
        mgr.async_signal()
        await mgr.async_maintenance()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        mgr: GarageManager | None = hass.data.pop(DOMAIN, None)
        if mgr:
            await mgr.async_flush()
    return unloaded
